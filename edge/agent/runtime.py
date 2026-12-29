"""Camera, AI, supervised ESP32 sorting and backend coordination."""

from __future__ import annotations

import asyncio
import logging
import os
import queue
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional
from uuid import uuid4

import cv2
import httpx
import numpy as np

from edge.controller import CommandRejected, Esp32Controller
from edge.bin_layout import bin_index_for_category
from edge.vision.ip_webcam import AndroidIpWebcam

from .config import ConfigStore, validate_camera_url

LOGGER = logging.getLogger(__name__)
DEFAULT_MODEL_PATH = (
    Path(__file__).resolve().parents[1]
    / "vision"
    / "models"
    / "e_waste_classifier.keras"
)
DEFAULT_BACKEND_URL = "http://127.0.0.1:8000"
CAMERA_STALE_SECONDS = 3.0
PREDICTION_STALE_SECONDS = 20.0


def _load_classifier(path: Path) -> tuple[Any, dict[str, Any]]:
    # Import lazily so the dashboard can still run in simulation when the
    # optional TensorFlow runtime or trained model file is not installed.
    from edge.vision.classifier import load_trained_model

    return load_trained_model(path)


def _predict_with_classifier(
    model: Any,
    frame: np.ndarray,
    *,
    image_size: tuple[int, int],
    confidence_threshold: float,
) -> Any:
    from edge.vision.classifier import predict_image

    return predict_image(
        model,
        frame,
        image_size=image_size,
        confidence_threshold=confidence_threshold,
    )


def _is_simulation_default() -> bool:
    value = os.environ.get("EDGE_AGENT_SIMULATION", "true").strip().lower()
    return value not in {"0", "false", "no", "off"}


@dataclass(frozen=True)
class CameraCaptureResult:
    width: int
    height: int


class CameraTestError(RuntimeError):
    """Raised when a camera URL does not produce a frame in time."""


class EdgeAgent:
    """Own long-lived connections and expose thread-safe dashboard snapshots."""

    def __init__(
        self,
        *,
        config_store: ConfigStore | None = None,
        model_path: Path | str = DEFAULT_MODEL_PATH,
        backend_url: str | None = None,
        camera_factory: Callable[..., Any] = AndroidIpWebcam,
        model_loader: Callable[[Path], tuple[Any, dict[str, Any]]] = _load_classifier,
        predictor: Callable[..., Any] = _predict_with_classifier,
        controller_factory: Callable[..., Any] = Esp32Controller,
        backend_sender: Callable[[str, dict[str, Any]], Any] | None = None,
        prediction_interval: float = 1.0,
        controller_poll_interval: float = 1.5,
        simulation_mode: bool | None = None,
        esp32_port: str | None = None,
    ) -> None:
        if prediction_interval <= 0 or controller_poll_interval <= 0:
            raise ValueError("Background polling intervals must be positive")

        self.config_store = config_store or ConfigStore()
        self.model_path = Path(model_path)
        self.backend_url = (
            backend_url or os.environ.get("EWASTE_BACKEND_URL", DEFAULT_BACKEND_URL)
        ).rstrip("/")
        self.camera_factory = camera_factory
        self.model_loader = model_loader
        self.predictor = predictor
        self.controller_factory = controller_factory
        self.backend_sender = backend_sender or _post_sorting_event
        self.prediction_interval = prediction_interval
        self.controller_poll_interval = controller_poll_interval
        self.initial_simulation_mode = (
            _is_simulation_default() if simulation_mode is None else simulation_mode
        )
        self.initial_esp32_port = esp32_port or os.environ.get("EDGE_AGENT_ESP32_PORT")

        self._condition = threading.Condition(threading.RLock())
        self._started = False
        self._stop_event = threading.Event()
        self._camera: Any | None = None
        self._camera_thread: threading.Thread | None = None
        self._camera_stop: threading.Event | None = None
        self._camera_generation = 0
        self._camera_configured = False
        self._camera_error: str | None = None
        self._frame: np.ndarray | None = None
        self._frame_sequence = 0
        self._frame_received_at: float | None = None
        self._prediction: Any | None = None
        self._prediction_at: float | None = None
        self._prediction_sequence: int | None = None
        self._ai_status = "NOT STARTED"
        self._ai_error: str | None = None
        self._model: Any | None = None
        self._model_metadata: dict[str, Any] = {}
        self._ai_thread: threading.Thread | None = None
        self._controller: Any | None = None
        self._controller_mode = "disconnected"
        self._controller_port: str | None = None
        self._controller_connected = False
        self._controller_status: dict[str, Any] | None = None
        self._controller_error: str | None = None
        self._controller_monitor: threading.Thread | None = None
        self._sort_lock = threading.Lock()
        self._sort_needs_clear = False
        self._sensor_events: queue.Queue[dict[str, Any]] = queue.Queue()

    def start(self) -> None:
        """Load AI once, then start the ESP32 monitor."""
        with self._condition:
            if self._started:
                return
            self._started = True
            self._stop_event.clear()

        try:
            self._model, metadata = self.model_loader(self.model_path)
            self._validate_model_metadata(metadata)
            self._model_metadata = metadata
            self._ai_status = "READY; WAITING FOR CAMERA"
        except Exception as exc:
            # A missing local model must not prevent camera setup or simulation.
            LOGGER.warning("AI model is unavailable: %s", exc)
            self._model = None
            self._model_metadata = {}
            self._ai_status = "UNAVAILABLE"
            self._ai_error = str(exc)

        if self._model is not None:
            self._ai_thread = threading.Thread(
                target=self._prediction_loop,
                name="edge-agent-ai",
                daemon=True,
            )
            self._ai_thread.start()

        self._controller_monitor = threading.Thread(
            target=self._controller_monitor_loop,
            name="edge-agent-esp32-monitor",
            daemon=True,
        )
        self._controller_monitor.start()
        try:
            self.configure_controller(
                mode="simulation" if self.initial_simulation_mode else "hardware",
                port=self.initial_esp32_port,
                connection_timeout=3.0,
            )
        except Exception as exc:
            LOGGER.warning("ESP32 controller did not start: %s", exc)

    def stop(self) -> None:
        """Stop all workers and close the active camera/controller sessions."""
        self._stop_event.set()
        self.disconnect_camera()
        self.disconnect_controller()
        with self._condition:
            self._condition.notify_all()
        for thread in (self._ai_thread, self._controller_monitor):
            if thread is not None and thread is not threading.current_thread():
                thread.join(timeout=2.0)
        with self._condition:
            self._started = False

    @staticmethod
    def _validate_model_metadata(metadata: dict[str, Any]) -> None:
        image_size = metadata.get("image_size")
        threshold = metadata.get("confidence_threshold")
        if (
            not isinstance(image_size, (list, tuple))
            or len(image_size) != 2
            or any(type(size) is not int or size < 16 for size in image_size)
        ):
            raise ValueError("Model metadata has an invalid image_size")
        if type(threshold) not in (int, float) or not 0.0 <= threshold <= 1.0:
            raise ValueError("Model metadata has an invalid confidence_threshold")

    def test_camera_connection(
        self, camera_url: str, *, timeout: float = 8.0
    ) -> CameraCaptureResult:
        """Try a URL without changing the active stream or saved configuration."""
        validated_url = validate_camera_url(camera_url)
        if not 1.0 <= timeout <= 30.0:
            raise ValueError("Camera test timeout must be between 1 and 30 seconds")
        camera = self.camera_factory(
            validated_url,
            connect_timeout=min(3.0, timeout),
            read_timeout=min(3.0, timeout),
            reconnect_initial_delay=0.1,
            reconnect_max_delay=0.5,
        )
        result_queue: queue.Queue[tuple[bool, Any]] = queue.Queue(maxsize=1)

        def capture_once() -> None:
            try:
                result_queue.put((True, camera.capture()))
            except Exception as exc:
                try:
                    result_queue.put((False, exc))
                except queue.Full:
                    pass

        capture_thread = threading.Thread(
            target=capture_once, name="edge-agent-camera-test", daemon=True
        )
        capture_thread.start()
        try:
            try:
                succeeded, result = result_queue.get(timeout=timeout)
            except queue.Empty as exc:
                raise CameraTestError(
                    f"No frame arrived within {timeout:g} seconds"
                ) from exc
            if not succeeded:
                raise CameraTestError(
                    f"Camera did not return a frame: {type(result).__name__}"
                ) from result
            if not isinstance(result, np.ndarray) or result.size == 0:
                raise CameraTestError("Camera returned an empty frame")
            height, width = result.shape[:2]
            return CameraCaptureResult(width=width, height=height)
        finally:
            camera.close()

    def connect_camera(self, camera_url: str) -> None:
        """Persist and start a new stream, replacing any prior URL/session."""
        saved = self.config_store.save_camera_url(camera_url)
        self.disconnect_camera()
        camera = self.camera_factory(
            saved.camera_url,
            connect_timeout=5.0,
            read_timeout=5.0,
        )
        stop_event = threading.Event()
        with self._condition:
            self._camera_generation += 1
            generation = self._camera_generation
            self._camera = camera
            self._camera_stop = stop_event
            self._camera_configured = True
            self._camera_error = None
            self._frame = None
            self._frame_received_at = None
            self._prediction = None
            self._prediction_at = None
            self._prediction_sequence = None
            self._ai_error = None
            self._ai_status = (
                "READY; WAITING FOR FRAME" if self._model is not None else "UNAVAILABLE"
            )
            thread = threading.Thread(
                target=self._camera_reader,
                args=(camera, stop_event, generation),
                name="edge-agent-camera-reader",
                daemon=True,
            )
            self._camera_thread = thread
            self._condition.notify_all()
        thread.start()

    def disconnect_camera(self) -> None:
        with self._condition:
            camera = self._camera
            camera_thread = self._camera_thread
            stop_event = self._camera_stop
            self._camera = None
            self._camera_thread = None
            self._camera_stop = None
            self._camera_configured = False
            self._camera_generation += 1
            self._camera_error = None
            self._frame = None
            self._frame_received_at = None
            self._prediction = None
            self._prediction_at = None
            self._prediction_sequence = None
            self._condition.notify_all()
        if stop_event is not None:
            stop_event.set()
        if camera is not None:
            camera.close()
        if camera_thread is not None and camera_thread is not threading.current_thread():
            camera_thread.join(timeout=1.5)

    def _camera_reader(
        self, camera: Any, stop_event: threading.Event, generation: int
    ) -> None:
        try:
            for frame in camera.frames():
                if stop_event.is_set():
                    break
                if not isinstance(frame, np.ndarray) or frame.size == 0:
                    continue
                with self._condition:
                    if generation != self._camera_generation or stop_event.is_set():
                        break
                    self._frame = frame.copy()
                    self._frame_sequence += 1
                    self._frame_received_at = time.monotonic()
                    self._camera_error = None
                    self._condition.notify_all()
        except Exception as exc:
            LOGGER.exception("Camera reader failed")
            with self._condition:
                if generation == self._camera_generation:
                    self._camera_error = f"{type(exc).__name__}: {exc}"
                    self._condition.notify_all()

    def _prediction_loop(self) -> None:
        last_sequence = 0
        next_prediction_at = 0.0
        while not self._stop_event.is_set():
            with self._condition:
                self._condition.wait_for(
                    lambda: self._stop_event.is_set()
                    or (self._frame is not None and self._frame_sequence > last_sequence),
                    timeout=0.5,
                )
                if self._stop_event.is_set():
                    break
                delay = next_prediction_at - time.monotonic()
                frame = self._frame.copy() if self._frame is not None else None
                sequence = self._frame_sequence
                generation = self._camera_generation
                if frame is None or sequence <= last_sequence:
                    continue

            if delay > 0 and self._stop_event.wait(delay):
                break
            with self._condition:
                if self._frame is None or generation != self._camera_generation:
                    continue
                frame = self._frame.copy()
                sequence = self._frame_sequence
                self._ai_status = "PREDICTING"
                self._condition.notify_all()

            last_sequence = sequence
            try:
                prediction = self.predictor(
                    self._model,
                    frame,
                    image_size=tuple(self._model_metadata["image_size"]),
                    confidence_threshold=float(
                        self._model_metadata["confidence_threshold"]
                    ),
                )
                prediction.to_dict()
            except Exception as exc:
                LOGGER.exception("Classifier prediction failed")
                with self._condition:
                    if generation == self._camera_generation:
                        self._prediction = None
                        self._prediction_at = None
                        self._prediction_sequence = None
                        self._ai_error = f"{type(exc).__name__}: {exc}"
                        self._ai_status = "ERROR"
                        self._condition.notify_all()
            else:
                with self._condition:
                    if generation == self._camera_generation:
                        self._prediction = prediction
                        self._prediction_at = time.monotonic()
                        self._prediction_sequence = sequence
                        self._ai_error = None
                        self._ai_status = "READY"
                        self._condition.notify_all()
            next_prediction_at = time.monotonic() + self.prediction_interval

    def configure_controller(
        self,
        *,
        mode: str,
        port: str | None = None,
        connection_timeout: float = 3.0,
    ) -> None:
        """Select simulation or connect the ESP32 controller."""
        if mode not in {"simulation", "hardware"}:
            raise ValueError("mode must be 'simulation' or 'hardware'")
        normalized_port = (port or "").strip() or None
        if mode == "hardware" and normalized_port is None:
            raise ValueError("A serial port is required for hardware monitoring")
        self.disconnect_controller()

        if mode == "simulation":
            # Synthetic positions exist only in the in-process simulator.
            controller = self.controller_factory(mock=True, mock_bin_positions=tuple(range(6)))
        else:
            controller = self.controller_factory(
                port=normalized_port,
                connection_timeout=connection_timeout,
            )
        with self._condition:
            self._controller = controller
            self._controller_mode = mode
            self._controller_port = normalized_port if mode == "hardware" else None
            self._controller_connected = False
            self._controller_status = None
            self._controller_error = None
        controller.start()
        if mode == "simulation":
            controller.connect()
        else:
            try:
                controller.connect(timeout=connection_timeout)
            except Exception as exc:
                # The controller's existing connection manager keeps retrying.
                with self._condition:
                    self._controller_error = f"{type(exc).__name__}: {exc}"
        with self._condition:
            self._controller_connected = bool(controller.connected)
            self._condition.notify_all()

    def disconnect_controller(self) -> None:
        with self._condition:
            controller = self._controller
            self._controller = None
            self._controller_mode = "disconnected"
            self._controller_port = None
            self._controller_connected = False
            self._controller_status = None
            self._controller_error = None
            self._condition.notify_all()
        if controller is not None:
            controller.close()

    def _controller_monitor_loop(self) -> None:
        while not self._stop_event.is_set():
            with self._condition:
                controller = self._controller
                mode = self._controller_mode
            if controller is not None:
                is_connected = bool(controller.connected)
                status: dict[str, Any] | None = None
                error: str | None = None
                if is_connected:
                    try:
                        status = controller.status(timeout=1.5)
                    except Exception as exc:
                        error = f"{type(exc).__name__}: {exc}"
                with self._condition:
                    if controller is self._controller:
                        self._controller_connected = bool(controller.connected)
                        self._controller_status = status or self._controller_status
                        if status and not status.get("sensors", {}).get("ir2", True):
                            self._sort_needs_clear = False
                        self._controller_error = error
                        self._condition.notify_all()
                while True:
                    event = controller.get_event(timeout=0)
                    if event is None:
                        break
                    if event.get("type") == "event" and event.get("event") == "sensor":
                        self._sensor_events.put(event)
            else:
                with self._condition:
                    self._controller_connected = False
            self._stop_event.wait(self.controller_poll_interval)

    def get_sensor_events(self, *, limit: int = 50) -> list[dict[str, Any]]:
        events: list[dict[str, Any]] = []
        for _ in range(limit):
            try:
                events.append(self._sensor_events.get_nowait())
            except queue.Empty:
                break
        return events

    def get_status(self) -> dict[str, Any]:
        now = time.monotonic()
        with self._condition:
            config = self.config_store.load()
            camera_age = (
                max(0.0, now - self._frame_received_at)
                if self._frame_received_at is not None
                else None
            )
            if not self._camera_configured:
                camera_status = "DISCONNECTED"
            elif self._camera_error is not None:
                camera_status = "ERROR / RECONNECTING"
            elif camera_age is None:
                camera_status = "CONNECTING"
            elif camera_age > CAMERA_STALE_SECONDS:
                camera_status = "RECONNECTING / STALE"
            else:
                camera_status = "CONNECTED"

            prediction_age = (
                max(0.0, now - self._prediction_at)
                if self._prediction_at is not None
                else None
            )
            prediction_data = (
                self._prediction.to_dict() if self._prediction is not None else None
            )
            controller_status = (
                dict(self._controller_status)
                if self._controller_status is not None
                else None
            )
            sensors = (
                dict(controller_status.get("sensors", {}))
                if controller_status is not None
                else {}
            )
            controller_connected = self._controller_connected
            controller_mode = self._controller_mode
            controller_error = self._controller_error
            camera_error = self._camera_error
            model_available = self._model is not None
            ai_status = self._ai_status
            ai_error = self._ai_error
            model_metadata = dict(self._model_metadata)
            controller_port = self._controller_port

        if controller_mode == "simulation":
            esp32_status = "SIMULATION (NO HARDWARE)"
            machine_status = "SIMULATED / SAFE"
        elif controller_connected:
            esp32_status = "CONNECTED (STATUS ONLY)"
            machine_status = "CONNECTED / MOTION DISABLED"
        else:
            esp32_status = "DISCONNECTED"
            machine_status = "DISCONNECTED / MOTION DISABLED"

        return {
            "machine": {
                "status": machine_status,
                "mode": controller_mode,
                "motion_enabled": False,
            },
            "camera": {
                "status": camera_status,
                "connected": camera_status == "CONNECTED",
                "url": config.camera_url,
                "error": camera_error,
                "frame_age_seconds": camera_age,
            },
            "ai": {
                "status": ai_status,
                "available": model_available,
                "model_path": str(self.model_path),
                "error": ai_error,
                "confidence_threshold": model_metadata.get("confidence_threshold"),
                "prediction": prediction_data,
                "prediction_age_seconds": prediction_age,
                "prediction_needs_review": bool(
                    prediction_data and prediction_data.get("needs_review")
                ),
            },
            "esp32": {
                "status": esp32_status,
                "mode": controller_mode,
                "connected": controller_connected,
                "port": controller_port,
                "error": controller_error,
                "sensors": sensors,
                "controller_status": controller_status,
            },
            "backend": {"url": self.backend_url},
        }

    def wait_for_frame(
        self, after_sequence: int, timeout: float = 1.0
    ) -> tuple[np.ndarray | None, int]:
        with self._condition:
            self._condition.wait_for(
                lambda: self._frame_sequence > after_sequence
                or not self._camera_configured,
                timeout=timeout,
            )
            if self._frame is None:
                return None, self._frame_sequence
            return self._frame.copy(), self._frame_sequence

    def latest_prediction(self) -> tuple[Any | None, float | None]:
        with self._condition:
            return self._prediction, self._prediction_at

    async def sort_reviewed(self, category: str, manual_reviewed: bool) -> dict[str, Any]:
        """Run one explicitly reviewed item, waiting for the firmware result."""
        if not manual_reviewed:
            raise ValueError("Visual review is required before sorting")
        index = bin_index_for_category(category)
        if not self._sort_lock.acquire(blocking=False):
            raise ValueError("A sort is already running")
        try:
            with self._condition:
                controller = self._controller
                if (self._prediction is None or self._prediction_at is None or
                    time.monotonic() - self._prediction_at > PREDICTION_STALE_SECONDS or
                    not self._camera_configured or self._frame_received_at is None or
                    time.monotonic() - self._frame_received_at > CAMERA_STALE_SECONDS):
                    raise ValueError("A fresh camera prediction is required")
                if self._sort_needs_clear:
                    raise ValueError("Wait for IR2 to clear before sorting another item")
            if controller is None or not controller.connected:
                raise ValueError("Connect the ESP32 first")
            status = await asyncio.to_thread(controller.status)
            if not status.get("sensors", {}).get("ir2") or status.get("conveyor_running"):
                raise ValueError("Place the item at IR2 with the conveyor stopped")
            with self._condition:
                self._sort_needs_clear = True
            try:
                event = await asyncio.to_thread(controller.sort_run, index)
            except CommandRejected:
                # A rejected command did not start a sorting cycle.
                with self._condition:
                    self._sort_needs_clear = False
                raise
            return {"sorting_status": "completed", "category": category, "operation": event}
        finally:
            self._sort_lock.release()

    async def home_carousel(self, direction: int, max_steps: int) -> dict[str, Any]:
        if not self._sort_lock.acquire(blocking=False):
            raise ValueError("A sort is already running")
        try:
            with self._condition:
                controller = self._controller
            if controller is None or not controller.connected:
                raise ValueError("Connect the ESP32 first")
            return await asyncio.to_thread(controller.carousel_home_and_wait, direction, max_steps)
        finally:
            self._sort_lock.release()

    async def calibrate_carousel(self, action: str, bin: int | None, steps: int | None) -> dict[str, Any]:
        if not self._sort_lock.acquire(blocking=False):
            raise ValueError("A carousel operation is already running")
        try:
            with self._condition:
                controller = self._controller
            if controller is None or not controller.connected:
                raise ValueError("Connect the ESP32 first")
            if action == "jog":
                if steps is None or steps == 0:
                    raise ValueError("Enter a nonzero measured jog step count")
                return await asyncio.to_thread(controller.carousel_jog_and_wait, steps)
            if action == "select":
                if bin is None:
                    raise ValueError("Select a bin")
                return await asyncio.to_thread(controller.carousel_bin, bin)
            if action == "capture":
                if bin is None:
                    raise ValueError("Select a bin to capture")
                return await asyncio.to_thread(controller.send_command, "calibration.capture", bin=bin)
            return await asyncio.to_thread(controller.send_command, f"calibration.{action}")
        finally:
            self._sort_lock.release()

    async def stop_controller(self) -> dict[str, Any]:
        with self._condition:
            controller = self._controller
        if controller is None or not controller.connected:
            raise ValueError("Connect the ESP32 first")
        return await asyncio.to_thread(controller.emergency_stop)

    async def reset_controller(self) -> dict[str, Any]:
        with self._condition:
            controller = self._controller
        if controller is None or not controller.connected:
            raise ValueError("Connect the ESP32 first")
        return await asyncio.to_thread(controller.reset_emergency_stop)

    async def submit_record(
        self,
        *,
        category: str,
        sorting_status: str,
        manual_reviewed: bool,
        sorting_completed: bool,
    ) -> dict[str, Any]:
        """Send only an operator-submitted record; predictions never actuate."""
        with self._condition:
            prediction = self._prediction
            prediction_at = self._prediction_at
            frame_received_at = self._frame_received_at
            camera_configured = self._camera_configured
            prediction_scores = (
                self._prediction.to_dict().get("confidence_scores", {})
                if self._prediction is not None
                else {}
            )
        if prediction is None or prediction_at is None:
            raise ValueError("A fresh AI result is required before recording an item")
        if (
            not camera_configured
            or frame_received_at is None
            or time.monotonic() - frame_received_at > CAMERA_STALE_SECONDS
        ):
            raise ValueError("Camera frame is stale or disconnected; wait for a live frame")
        if time.monotonic() - prediction_at > PREDICTION_STALE_SECONDS:
            raise ValueError("AI result is stale; wait for a new frame and prediction")
        if prediction.needs_review and category != "Others" and not manual_reviewed:
            raise ValueError(
                "Review the uncertain result before selecting a trained category"
            )
        if sorting_status == "success":
            if category == "Others":
                raise ValueError("Others cannot be recorded as a successful sort")
            if not manual_reviewed or not sorting_completed:
                raise ValueError(
                    "Success requires manual review and confirmation of a completed manual sort"
                )
        elif sorting_completed:
            raise ValueError(
                "A completed item must be manually reviewed before success is recorded"
            )

        record = {
            "item_id": str(uuid4()),
            "category": category,
            "ai_confidence": float(
                prediction_scores.get(category, prediction.confidence)
            ),
            "sorting_status": sorting_status,
        }
        response = self.backend_sender(self.backend_url, record)
        if asyncio.iscoroutine(response):
            response = await response
        return {"submitted": True, "backend_response": response, "record": record}


async def _post_sorting_event(
    backend_url: str, record: dict[str, Any]
) -> dict[str, Any]:
    """Forward a human-submitted event to the existing FastAPI backend."""
    async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
        response = await client.post(
            f"{backend_url}/sorting-events",
            json=record,
        )
        response.raise_for_status()
        return response.json()

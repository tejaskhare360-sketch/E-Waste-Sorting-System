"""Experimental Android IP Webcam preview with supervised AI annotations."""

from __future__ import annotations

import argparse
import logging
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional, Sequence, Tuple

import cv2
import numpy as np

from .classifier import Prediction, load_trained_model, predict_image
from .ip_webcam import AndroidIpWebcam, save_timestamped_image

LOGGER = logging.getLogger(__name__)
DEFAULT_MODEL_PATH = (
    Path(__file__).resolve().parent / "models" / "e_waste_classifier.keras"
)
DEFAULT_CAPTURE_DIR = Path(__file__).resolve().parent / "captures"
DEFAULT_PREDICTION_INTERVAL = 1.0
CAMERA_STALE_AFTER_SECONDS = 3.0
WINDOW_NAME = "E-Waste AI Camera (Experimental)"


@dataclass(frozen=True)
class _Snapshot:
    frame: Optional[np.ndarray]
    frame_sequence: int
    frame_received_at: Optional[float]
    prediction: Optional[Prediction]
    prediction_at: Optional[float]
    ai_status: str
    camera_error: Optional[str]


class _RuntimeState:
    """Share the newest frame and statuses between camera, AI, and UI threads."""

    def __init__(self) -> None:
        self._condition = threading.Condition()
        self._frame: Optional[np.ndarray] = None
        self._frame_sequence = 0
        self._frame_received_at: Optional[float] = None
        self._prediction: Optional[Prediction] = None
        self._prediction_at: Optional[float] = None
        self._ai_status = "WAITING FOR CAMERA"
        self._camera_error: Optional[str] = None

    def publish_frame(self, frame: np.ndarray) -> None:
        with self._condition:
            self._frame = frame
            self._frame_sequence += 1
            self._frame_received_at = time.monotonic()
            self._camera_error = None
            self._condition.notify_all()

    def snapshot(self) -> _Snapshot:
        with self._condition:
            frame = self._frame.copy() if self._frame is not None else None
            return _Snapshot(
                frame=frame,
                frame_sequence=self._frame_sequence,
                frame_received_at=self._frame_received_at,
                prediction=self._prediction,
                prediction_at=self._prediction_at,
                ai_status=self._ai_status,
                camera_error=self._camera_error,
            )

    def latest_frame(self) -> Tuple[Optional[np.ndarray], int]:
        with self._condition:
            frame = self._frame.copy() if self._frame is not None else None
            return frame, self._frame_sequence

    def wait_for_new_frame(
        self, after_sequence: int, stop_event: threading.Event, timeout: float
    ) -> None:
        with self._condition:
            self._condition.wait_for(
                lambda: stop_event.is_set() or self._frame_sequence > after_sequence,
                timeout=timeout,
            )

    def set_ai_status(self, status: str) -> None:
        with self._condition:
            self._ai_status = status
            self._condition.notify_all()

    def set_prediction(self, prediction: Prediction) -> None:
        with self._condition:
            self._prediction = prediction
            self._prediction_at = time.monotonic()
            self._ai_status = "READY"
            self._condition.notify_all()

    def set_prediction_error(self, error: Exception) -> None:
        with self._condition:
            self._prediction = None
            self._prediction_at = None
            self._ai_status = f"ERROR: {type(error).__name__}: {error}"
            self._condition.notify_all()

    def set_camera_error(self, error: Exception) -> None:
        with self._condition:
            self._camera_error = f"{type(error).__name__}: {error}"
            self._condition.notify_all()

    def wake(self) -> None:
        with self._condition:
            self._condition.notify_all()


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Preview Android IP Webcam frames with experimental, supervised "
            "classifier annotations."
        )
    )
    parser.add_argument(
        "--url",
        default=os.environ.get("ANDROID_IP_WEBCAM_URL"),
        help="MJPEG URL (or set ANDROID_IP_WEBCAM_URL)",
    )
    parser.add_argument(
        "--model",
        type=Path,
        default=DEFAULT_MODEL_PATH,
        help=f"trained Keras model (default: {DEFAULT_MODEL_PATH})",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_CAPTURE_DIR,
        help="directory for timestamped C-key captures",
    )
    parser.add_argument(
        "--prediction-interval",
        type=float,
        default=DEFAULT_PREDICTION_INTERVAL,
        help="minimum seconds between predictions (default: 1.0)",
    )
    parser.add_argument(
        "--confidence-threshold",
        type=float,
        default=None,
        help="override the threshold in the model metadata",
    )
    parser.add_argument(
        "--connect-timeout",
        type=float,
        default=5.0,
        help="HTTP connection timeout in seconds (default: 5)",
    )
    parser.add_argument(
        "--read-timeout",
        type=float,
        default=10.0,
        help="maximum wait for stream data in seconds (default: 10)",
    )
    return parser


def _camera_reader(
    camera: AndroidIpWebcam,
    state: _RuntimeState,
    stop_event: threading.Event,
) -> None:
    """Publish camera frames; the existing client handles stream reconnection."""
    try:
        for frame in camera.frames():
            if stop_event.is_set():
                break
            state.publish_frame(frame)
    except Exception as exc:
        LOGGER.exception("Camera frame reader stopped unexpectedly")
        state.set_camera_error(exc)


def _prediction_worker(
    state: _RuntimeState,
    model: Any,
    image_size: Tuple[int, int],
    confidence_threshold: float,
    prediction_interval: float,
    stop_event: threading.Event,
) -> None:
    """Classify the latest frame at a limited rate using shared classifier logic."""
    last_sequence = 0
    next_prediction_at = 0.0

    while not stop_event.is_set():
        state.wait_for_new_frame(last_sequence, stop_event, timeout=0.5)
        if stop_event.is_set():
            break

        delay = next_prediction_at - time.monotonic()
        if delay > 0 and stop_event.wait(delay):
            break

        frame, sequence = state.latest_frame()
        if frame is None or sequence <= last_sequence:
            continue

        last_sequence = sequence
        state.set_ai_status("PREDICTING")
        try:
            prediction = predict_image(
                model,
                frame,
                image_size=image_size,
                confidence_threshold=confidence_threshold,
            )
        except Exception as exc:
            LOGGER.exception("Prediction failed; the worker will retry on a later frame")
            state.set_prediction_error(exc)
        else:
            state.set_prediction(prediction)

        # Start the interval after inference completes so slow inference cannot
        # cause queued frames or overlapping predictions.
        next_prediction_at = time.monotonic() + prediction_interval


def _camera_status(snapshot: _Snapshot) -> str:
    if snapshot.camera_error:
        return f"ERROR: {snapshot.camera_error}"
    if snapshot.frame is None or snapshot.frame_received_at is None:
        return "CONNECTING / WAITING FOR FRAME"
    age = max(0.0, time.monotonic() - snapshot.frame_received_at)
    if age > CAMERA_STALE_AFTER_SECONDS:
        return f"STALE / WAITING FOR FRAMES ({age:.1f}s)"
    return "CONNECTED"


def _draw_overlay(
    frame: np.ndarray,
    snapshot: _Snapshot,
    confidence_threshold: float,
) -> np.ndarray:
    """Draw model output and runtime states over a copy of the camera frame."""
    output = frame.copy()
    height, width = output.shape[:2]
    if height < 30 or width < 80:
        return output

    left = 10
    top = 10
    panel_width = min(width - 20, 760)
    line_height = max(19, min(24, int(height / 20)))
    lines = [
        "EXPERIMENTAL / SUPERVISED / NO AUTO SORTING",
        f"Camera: {_camera_status(snapshot)}",
        f"AI: {snapshot.ai_status[:54]}",
    ]
    prediction = snapshot.prediction
    if prediction is None:
        lines.extend(
            [
                "Category: --",
                "Candidate: --",
                "Confidence score: --",
                f"Threshold: {confidence_threshold:.1%}",
                "Decision: --",
                "Result age: --",
            ]
        )
    else:
        age = (
            max(0.0, time.monotonic() - snapshot.prediction_at)
            if snapshot.prediction_at is not None
            else 0.0
        )
        lines.extend(
            [
                f"Category: {prediction.category}",
                f"Candidate: {prediction.candidate_category}",
                f"Confidence score: {prediction.confidence:.1%}",
                f"Threshold: {confidence_threshold:.1%}",
                f"Decision: {'ACCEPTED' if prediction.accepted else 'NEEDS REVIEW'}",
                f"Result age: {age:.1f}s",
            ]
        )

    panel_height = min(height - 20, 2 * top + line_height * len(lines))
    overlay = output.copy()
    cv2.rectangle(
        overlay,
        (left, top),
        (left + panel_width, top + panel_height),
        (0, 0, 0),
        thickness=-1,
    )
    cv2.addWeighted(overlay, 0.68, output, 0.32, 0.0, dst=output)

    y = top + line_height
    for index, line in enumerate(lines):
        color = (80, 220, 120) if index == 7 and prediction and prediction.accepted else (245, 245, 245)
        if index == 7 and prediction and prediction.needs_review:
            color = (0, 190, 255)
        cv2.putText(
            output,
            line,
            (left + 9, y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            color,
            1,
            cv2.LINE_AA,
        )
        y += line_height
    return output


def _empty_preview_frame() -> np.ndarray:
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    cv2.putText(
        frame,
        "Waiting for Android IP Webcam stream...",
        (24, 320),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.65,
        (220, 220, 220),
        1,
        cv2.LINE_AA,
    )
    return frame


def _preview(
    state: _RuntimeState,
    output_dir: Path,
    confidence_threshold: float,
    stop_event: threading.Event,
) -> int:
    while not stop_event.is_set():
        snapshot = state.snapshot()
        frame = snapshot.frame if snapshot.frame is not None else _empty_preview_frame()
        display = _draw_overlay(frame, snapshot, confidence_threshold)
        cv2.imshow(WINDOW_NAME, display)
        key = cv2.waitKey(33) & 0xFF

        if key in (ord("q"), ord("Q"), 27):
            return 0
        if key in (ord("c"), ord("C")):
            if snapshot.frame is None:
                print("No camera frame is available to save yet.")
                continue
            try:
                saved_path = save_timestamped_image(snapshot.frame, output_dir)
            except (OSError, ValueError) as exc:
                LOGGER.error("Could not save camera frame: %s", exc)
            else:
                print(f"Saved {saved_path}")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if not args.url:
        parser.error(
            "provide --url or set ANDROID_IP_WEBCAM_URL "
            "(for example http://PHONE_IP:8080/video)"
        )
    if args.prediction_interval <= 0:
        parser.error("prediction-interval must be positive")
    if args.connect_timeout <= 0 or args.read_timeout <= 0:
        parser.error("connection timeouts must be positive")
    if args.confidence_threshold is not None and not 0.0 <= args.confidence_threshold <= 1.0:
        parser.error("confidence-threshold must be between 0 and 1")

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        # Load once before starting either worker. The same model instance is
        # passed to the periodic prediction thread for the application's life.
        model, metadata = load_trained_model(args.model)
    except Exception as exc:
        LOGGER.error("Could not load trained model %s: %s", args.model, exc)
        return 1

    confidence_threshold = (
        metadata["confidence_threshold"]
        if args.confidence_threshold is None
        else args.confidence_threshold
    )
    state = _RuntimeState()
    stop_event = threading.Event()
    try:
        camera = AndroidIpWebcam(
            args.url,
            connect_timeout=args.connect_timeout,
            read_timeout=args.read_timeout,
        )
    except ValueError as exc:
        LOGGER.error("Invalid camera configuration: %s", exc)
        return 2

    camera_thread = threading.Thread(
        target=_camera_reader,
        args=(camera, state, stop_event),
        name="android-ip-webcam-reader",
        daemon=True,
    )
    prediction_thread = threading.Thread(
        target=_prediction_worker,
        args=(
            state,
            model,
            tuple(metadata["image_size"]),
            confidence_threshold,
            args.prediction_interval,
            stop_event,
        ),
        name="ewaste-prediction-worker",
        daemon=True,
    )

    try:
        camera_thread.start()
        prediction_thread.start()
        return _preview(state, args.output_dir, confidence_threshold, stop_event)
    except KeyboardInterrupt:
        return 130
    except cv2.error as exc:
        LOGGER.error("OpenCV preview failed: %s", exc)
        return 1
    finally:
        stop_event.set()
        state.wake()
        camera.close()
        camera_thread.join(timeout=2.0)
        prediction_thread.join(timeout=5.0)
        try:
            cv2.destroyAllWindows()
        except cv2.error:
            pass


if __name__ == "__main__":
    raise SystemExit(main())

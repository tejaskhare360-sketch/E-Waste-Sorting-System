"""Loopback-only FastAPI dashboard for the E-Waste Edge Agent."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

import cv2
from edge.controller import CommandRejected
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse

from .config import ConfigStore
from .runtime import CameraTestError, EdgeAgent
from .schemas import (
    AgentStatus,
    CameraTestRequest,
    CameraTestResponse,
    CameraUrlRequest,
    ControllerConnectRequest,
    SortingRecordRequest,
    SortRequest,
    HomeRequest,
    CalibrationRequest,
)

LOGGER = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).resolve().parent / "static"
LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}


class LoopbackOnlyMiddleware:
    """Reject non-loopback hosts and cross-origin browser requests."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            headers = {key.lower(): value for key, value in scope.get("headers", [])}
            host_value = headers.get(b"host", b"").decode("latin-1")
            origin_value = headers.get(b"origin", b"").decode("latin-1")
            parsed_host = urlsplit(f"//{host_value}")
            host_name = (parsed_host.hostname or "").lower()
            allowed = host_name in LOOPBACK_HOSTS
            if origin_value:
                parsed_origin = urlsplit(origin_value)
                origin_host = (parsed_origin.hostname or "").lower()
                allowed = (
                    allowed
                    and origin_host in LOOPBACK_HOSTS
                    and parsed_origin.netloc.lower() == host_value.lower()
                    and parsed_origin.scheme in {"http", "https"}
                )
            if not allowed:
                body = b'{"detail":"This edge agent only accepts local requests."}'
                await send(
                    {
                        "type": "http.response.start",
                        "status": 403,
                        "headers": [
                            (b"content-type", b"application/json"),
                            (b"content-length", str(len(body)).encode("ascii")),
                        ],
                    }
                )
                await send({"type": "http.response.body", "body": body})
                return
        await self.app(scope, receive, send)


def create_app(agent: EdgeAgent | None = None) -> FastAPI:
    runtime = agent or EdgeAgent(config_store=ConfigStore())

    @asynccontextmanager
    async def lifespan(_application: FastAPI):
        runtime.start()
        try:
            yield
        finally:
            runtime.stop()

    application = FastAPI(
        title="E-Waste Edge Agent",
        version="1.0.0",
        description=(
            "Local supervised camera, classification and ESP32 sorting dashboard."
        ),
        lifespan=lifespan,
    )
    application.add_middleware(LoopbackOnlyMiddleware)
    application.state.agent = runtime

    @application.get("/", include_in_schema=False)
    def dashboard() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html", media_type="text/html")

    @application.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "scope": "loopback-only"}

    @application.get("/api/status", response_model=AgentStatus)
    def status() -> dict:
        return runtime.get_status()

    @application.get("/api/config")
    def get_config() -> dict[str, str]:
        try:
            return {"camera_url": runtime.config_store.load().camera_url}
        except ValueError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @application.post("/api/camera/test", response_model=CameraTestResponse)
    def test_camera(payload: CameraTestRequest) -> CameraTestResponse:
        try:
            result = runtime.test_camera_connection(
                payload.url, timeout=payload.timeout_seconds
            )
        except (CameraTestError, ValueError) as exc:
            return CameraTestResponse(connected=False, message=str(exc))
        return CameraTestResponse(
            connected=True,
            message="Camera returned a live frame.",
            width=result.width,
            height=result.height,
        )

    @application.post("/api/camera/connect")
    def connect_camera(payload: CameraUrlRequest) -> dict[str, str]:
        try:
            runtime.connect_camera(payload.url)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except OSError as exc:
            raise HTTPException(status_code=500, detail="Could not save camera URL") from exc
        except Exception as exc:
            LOGGER.exception("Could not start camera stream")
            raise HTTPException(status_code=503, detail="Could not start camera stream") from exc
        return {"status": "connecting", "message": "Camera URL saved; connecting."}

    @application.post("/api/camera/disconnect")
    def disconnect_camera() -> dict[str, str]:
        runtime.disconnect_camera()
        return {"status": "disconnected"}

    @application.post("/api/controller/connect")
    def connect_controller(payload: ControllerConnectRequest) -> dict:
        try:
            runtime.configure_controller(mode=payload.mode, port=payload.port)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except Exception as exc:
            LOGGER.exception("Could not configure ESP32 monitor")
            raise HTTPException(status_code=503, detail="Could not configure ESP32 monitor") from exc
        return runtime.get_status()["esp32"]

    @application.post("/api/controller/disconnect")
    def disconnect_controller() -> dict[str, bool | str]:
        runtime.disconnect_controller()
        return {"status": "disconnected", "motion_enabled": False}

    @application.get("/api/sensor-events")
    def sensor_events() -> dict[str, list[dict]]:
        return {"events": runtime.get_sensor_events()}

    @application.post("/api/sort")
    async def sort_item(payload: SortRequest) -> dict:
        try:
            return await runtime.sort_reviewed(payload.category.value, payload.manual_reviewed)
        except CommandRejected as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except Exception as exc:
            LOGGER.warning("Sorting failed: %s", type(exc).__name__)
            raise HTTPException(status_code=503, detail="Sort failed or outcome is unknown; inspect the machine before retrying.") from exc

    @application.post("/api/controller/home")
    async def home_controller(payload: HomeRequest) -> dict:
        try:
            return await runtime.home_carousel(payload.direction, payload.max_steps)
        except CommandRejected as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Homing failed or outcome is unknown.") from exc

    @application.post("/api/carousel/calibration")
    async def calibrate_carousel(payload: CalibrationRequest) -> dict:
        try:
            return await runtime.calibrate_carousel(payload.action, payload.bin, payload.steps)
        except (CommandRejected, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Carousel outcome is unknown; inspect before retrying.") from exc

    @application.post("/api/controller/estop")
    async def stop_controller() -> dict:
        try:
            return await runtime.stop_controller()
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Emergency stop could not be confirmed.") from exc

    @application.post("/api/controller/estop/reset")
    async def reset_controller() -> dict:
        try:
            return await runtime.reset_controller()
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Emergency stop reset was not confirmed.") from exc

    @application.post("/api/records", status_code=201)
    async def submit_record(payload: SortingRecordRequest) -> dict:
        try:
            return await runtime.submit_record(
                category=payload.category.value,
                sorting_status=payload.sorting_status.value,
                manual_reviewed=payload.manual_reviewed,
                sorting_completed=payload.sorting_completed,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except Exception as exc:
            LOGGER.warning("Backend record submission failed: %s", type(exc).__name__)
            raise HTTPException(
                status_code=502,
                detail="Could not submit the sorting record to the backend API.",
            ) from exc

    @application.get("/api/video")
    async def video(request: Request) -> StreamingResponse:
        async def stream_frames():
            sequence = 0
            while not await request.is_disconnected():
                frame, new_sequence = await asyncio.to_thread(
                    runtime.wait_for_frame, sequence, 1.0
                )
                if frame is None or new_sequence <= sequence:
                    await asyncio.sleep(0.15)
                    continue
                sequence = new_sequence
                encoded_ok, encoded = cv2.imencode(
                    ".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 82]
                )
                if not encoded_ok:
                    continue
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n"
                    b"Cache-Control: no-cache\r\n\r\n"
                    + encoded.tobytes()
                    + b"\r\n"
                )

        return StreamingResponse(
            stream_frames(),
            media_type="multipart/x-mixed-replace; boundary=frame",
            headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
        )

    return application


app = create_app()


def main() -> None:
    import uvicorn

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    # The service intentionally binds to loopback only. Do not change this to
    # 0.0.0.0 without adding authentication and a reviewed access-control plan.
    uvicorn.run(app, host="127.0.0.1", port=8765)


if __name__ == "__main__":
    main()

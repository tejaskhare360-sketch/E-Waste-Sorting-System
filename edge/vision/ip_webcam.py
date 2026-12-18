"""MJPEG client for the Android IP Webcam app."""

from __future__ import annotations

import logging
import threading
from datetime import datetime
from pathlib import Path
from typing import Iterator, Optional, Union

import cv2
import numpy as np
import requests

LOGGER = logging.getLogger(__name__)
_JPEG_START = b"\xff\xd8"
_JPEG_END = b"\xff\xd9"
_MAX_JPEG_BYTES = 16 * 1024 * 1024
PathLike = Union[str, Path]


class AndroidIpWebcam:
    """Read decoded frames from an Android IP Webcam MJPEG URL.

    ``frames()`` reconnects automatically after HTTP errors, socket failures,
    or an unexpectedly closed stream. Call ``close()`` to stop the iterator.
    """

    def __init__(
        self,
        stream_url: str,
        *,
        connect_timeout: float = 5.0,
        read_timeout: float = 10.0,
        reconnect_initial_delay: float = 0.5,
        reconnect_max_delay: float = 15.0,
    ) -> None:
        if not stream_url.startswith(("http://", "https://")):
            raise ValueError("stream_url must start with http:// or https://")
        if connect_timeout <= 0 or read_timeout <= 0:
            raise ValueError("connection timeouts must be positive")
        if reconnect_initial_delay <= 0:
            raise ValueError("reconnect_initial_delay must be positive")
        if reconnect_max_delay < reconnect_initial_delay:
            raise ValueError(
                "reconnect_max_delay must be at least reconnect_initial_delay"
            )

        self.stream_url = stream_url
        self.connect_timeout = connect_timeout
        self.read_timeout = read_timeout
        self.reconnect_initial_delay = reconnect_initial_delay
        self.reconnect_max_delay = reconnect_max_delay
        self._session = requests.Session()
        self._stop_event = threading.Event()
        self._response_lock = threading.Lock()
        self._active_response: Optional[requests.Response] = None

    def frames(self) -> Iterator[np.ndarray]:
        """Yield BGR OpenCV frames, reconnecting until ``close()`` is called."""
        retry_delay = self.reconnect_initial_delay

        while not self._stop_event.is_set():
            response: Optional[requests.Response] = None
            received_frame = False
            try:
                response = self._session.get(
                    self.stream_url,
                    stream=True,
                    timeout=(self.connect_timeout, self.read_timeout),
                )
                response.raise_for_status()
                self._set_active_response(response)

                buffer = bytearray()
                for chunk in response.iter_content(chunk_size=4 * 1024):
                    if self._stop_event.is_set():
                        return
                    if not chunk:
                        continue

                    buffer.extend(chunk)
                    while True:
                        jpeg = self._take_jpeg(buffer)
                        if jpeg is None:
                            break
                        try:
                            frame = cv2.imdecode(
                                np.frombuffer(jpeg, dtype=np.uint8),
                                cv2.IMREAD_COLOR,
                            )
                        except cv2.error as exc:
                            LOGGER.debug("Discarding an invalid JPEG frame: %s", exc)
                            continue
                        if frame is None or frame.size == 0:
                            LOGGER.debug("Discarding an invalid JPEG frame")
                            continue

                        received_frame = True
                        retry_delay = self.reconnect_initial_delay
                        yield frame

                if not self._stop_event.is_set():
                    LOGGER.warning("MJPEG stream ended; reconnecting")
            except requests.RequestException as exc:
                if not self._stop_event.is_set():
                    LOGGER.warning("MJPEG connection failed: %s", exc)
            finally:
                if response is not None:
                    self._clear_active_response(response)
                    response.close()

            if self._stop_event.is_set():
                break

            LOGGER.info("Retrying MJPEG connection in %.1f seconds", retry_delay)
            if self._stop_event.wait(retry_delay):
                break
            if not received_frame:
                retry_delay = min(retry_delay * 2, self.reconnect_max_delay)

    def capture(self) -> np.ndarray:
        """Return the next available frame, waiting through reconnects if needed."""
        frame_iterator = self.frames()
        try:
            return next(frame_iterator)
        finally:
            frame_iterator.close()

    def close(self) -> None:
        """Stop reconnecting and close the current HTTP stream, if any."""
        self._stop_event.set()
        with self._response_lock:
            response = self._active_response
        if response is not None:
            response.close()
        self._session.close()

    def __enter__(self) -> "AndroidIpWebcam":
        return self

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> None:
        self.close()

    @staticmethod
    def _take_jpeg(buffer: bytearray) -> Optional[bytes]:
        """Remove and return one JPEG image from a multipart byte stream."""
        start = buffer.find(_JPEG_START)
        if start < 0:
            # Keep one byte in case the next chunk starts with the SOI marker.
            if len(buffer) > 1:
                del buffer[:-1]
            return None
        if start > 0:
            del buffer[:start]

        end = buffer.find(_JPEG_END, len(_JPEG_START))
        if end < 0:
            if len(buffer) > _MAX_JPEG_BYTES:
                LOGGER.warning("Discarding oversized or malformed JPEG frame")
                next_start = buffer.find(_JPEG_START, len(_JPEG_START))
                if next_start >= 0:
                    del buffer[:next_start]
                else:
                    buffer.clear()
            return None

        frame_end = end + len(_JPEG_END)
        jpeg = bytes(buffer[:frame_end])
        del buffer[:frame_end]
        return jpeg

    def _set_active_response(self, response: requests.Response) -> None:
        with self._response_lock:
            self._active_response = response

    def _clear_active_response(self, response: requests.Response) -> None:
        with self._response_lock:
            if self._active_response is response:
                self._active_response = None


def save_timestamped_image(frame: np.ndarray, output_dir: PathLike) -> Path:
    """Save a BGR frame as a timestamped JPEG and return its path."""
    if frame is None or frame.size == 0:
        raise ValueError("Cannot save an empty frame")

    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S_%f%z")
    image_path = directory / f"capture_{timestamp}.jpg"
    if not cv2.imwrite(str(image_path), frame):
        raise OSError(f"OpenCV could not write image: {image_path}")
    return image_path

"""USB serial JSON client for the ESP32 firmware."""

from __future__ import annotations

import json
import logging
import queue
import threading
from typing import Any, Dict, Mapping, Optional

from .mock_transport import MockTransport
from edge.bin_layout import BIN_CATEGORIES

LOGGER = logging.getLogger(__name__)

_COMMAND_PARAMETERS = {
    "system.status": set(),
    "system.estop": set(),
    "system.estop.reset": set(),
    "conveyor.start": set(),
    "conveyor.stop": set(),
    "carousel.move": {"steps"},
    "carousel.bin": {"bin"},
    "sort.run": {"bin"},
    "calibration.begin": set(),
    "calibration.capture": {"bin"},
    "calibration.save": set(),
    "calibration.cancel": set(),
    "carousel.home": {"direction", "max_steps"},
    "carousel.stop": set(),
    "servo.set": {"servo", "angle"},
}
_SENSORS = ("ir1", "ir2", "limit")


class ControllerError(RuntimeError):
    """Base exception for controller and serial communication failures."""


class ConnectionUnavailable(ControllerError):
    """The ESP32 USB serial connection is not currently available."""


class CommandTimeout(ControllerError):
    """The ESP32 did not acknowledge a command before its timeout."""


class CommandRejected(ControllerError):
    """The ESP32 returned a JSON error for a validly encoded command."""

    def __init__(self, response: Mapping[str, Any]) -> None:
        self.response = dict(response)
        code = self.response.get("code", "command_rejected")
        message = self.response.get("message", "ESP32 rejected the command")
        super().__init__(f"{code}: {message}")


def validate_command(command: str, parameters: Mapping[str, Any]) -> Dict[str, Any]:
    """Validate a command against the firmware protocol and return its payload."""
    if command not in _COMMAND_PARAMETERS:
        raise ValueError(f"Unsupported ESP32 command: {command}")

    expected = _COMMAND_PARAMETERS[command]
    provided = set(parameters)
    if provided != expected:
        missing = sorted(expected - provided)
        extra = sorted(provided - expected)
        details = []
        if missing:
            details.append("missing " + ", ".join(missing))
        if extra:
            details.append("unexpected " + ", ".join(extra))
        raise ValueError(f"Invalid parameters for {command}: {'; '.join(details)}")

    checked = dict(parameters)
    if command in ("carousel.bin", "sort.run", "calibration.capture"):
        index = checked["bin"]
        if type(index) is not int or not 0 <= index < len(BIN_CATEGORIES):
            raise ValueError("bin must be an integer in the range 0..5")
    elif command == "carousel.move":
        steps = checked["steps"]
        if type(steps) is not int or steps == 0 or abs(steps) > 100000:
            raise ValueError("steps must be a nonzero integer in the range -100000..100000")
    elif command == "carousel.home":
        direction = checked["direction"]
        max_steps = checked["max_steps"]
        if type(direction) is not int or direction not in (-1, 1):
            raise ValueError("direction must be -1 or 1")
        if type(max_steps) is not int or not 1 <= max_steps <= 100000:
            raise ValueError("max_steps must be an integer in the range 1..100000")
    elif command == "servo.set":
        servo = checked["servo"]
        angle = checked["angle"]
        if type(servo) is not int or servo not in (1, 2):
            raise ValueError("servo must be 1 or 2")
        if type(angle) is not int or not 0 <= angle <= 180:
            raise ValueError("angle must be an integer in the range 0..180")

    return {"cmd": command, **checked}


class Esp32Controller:
    """Control the firmware over USB serial or use its in-process mock mode.

    Commands are never automatically resent after a disconnect because the
    firmware may already have acted on a command whose acknowledgement was lost.
    New commands wait for the automatic reconnection to finish.
    """

    def __init__(
        self,
        port: Optional[str] = None,
        *,
        baudrate: int = 115200,
        mock: bool = False,
        mock_bin_positions: tuple[int, ...] | None = None,
        connection_timeout: float = 10.0,
        command_timeout: float = 3.0,
        startup_delay: float = 0.75,
        reconnect_initial_delay: float = 0.5,
        reconnect_max_delay: float = 10.0,
    ) -> None:
        if not mock and not port:
            raise ValueError("port is required unless mock=True")
        if baudrate <= 0:
            raise ValueError("baudrate must be positive")
        if connection_timeout <= 0 or command_timeout <= 0:
            raise ValueError("connection and command timeouts must be positive")
        if startup_delay < 0:
            raise ValueError("startup_delay cannot be negative")
        if reconnect_initial_delay <= 0:
            raise ValueError("reconnect_initial_delay must be positive")
        if reconnect_max_delay < reconnect_initial_delay:
            raise ValueError(
                "reconnect_max_delay must be at least reconnect_initial_delay"
            )

        self.port = port
        self.baudrate = baudrate
        self.mock = mock
        self.connection_timeout = connection_timeout
        self.command_timeout = command_timeout
        self.startup_delay = startup_delay
        self.reconnect_initial_delay = reconnect_initial_delay
        self.reconnect_max_delay = reconnect_max_delay

        self._condition = threading.Condition()
        self._write_lock = threading.Lock()
        self._events: queue.Queue[Dict[str, Any]] = queue.Queue()
        self._pending: Dict[int, queue.Queue[Any]] = {}
        self._operation_waiters: Dict[int, tuple[str, queue.Queue[Any]]] = {}
        self._status_waiter: Optional[queue.Queue[Any]] = None
        self._sensor_state: Dict[str, Optional[bool]] = {
            "ir1": None,
            "ir2": None,
            "limit": None,
        }
        self._next_id = 1
        self._stop_event = threading.Event()
        self._serial = None
        self._serial_module = None
        self._reader_thread: Optional[threading.Thread] = None
        self._started = False
        self._closed = False
        self._connected = False
        self._mock_transport = (
            MockTransport(self._dispatch, bin_positions=mock_bin_positions) if mock else None
        )

    def start(self) -> None:
        """Start connection management. Repeated calls are safe."""
        with self._condition:
            if self._closed:
                raise ControllerError("Controller client is closed")
            if self._started:
                return
            self._started = True

        if self.mock:
            assert self._mock_transport is not None
            self._mock_transport.start()
            with self._condition:
                self._connected = True
                self._condition.notify_all()
            self._events.put({"type": "connection", "state": "connected", "mock": True})
            return

        try:
            import serial
        except ImportError as exc:
            with self._condition:
                self._started = False
            raise ControllerError(
                "pyserial is required; install edge/controller/requirements.txt"
            ) from exc

        self._serial_module = serial
        self._reader_thread = threading.Thread(
            target=self._reader_loop,
            name="esp32-serial-reader",
            daemon=True,
        )
        self._reader_thread.start()

    def connect(self, timeout: Optional[float] = None) -> None:
        """Start the client and wait until USB serial is connected."""
        self.start()
        if self.mock:
            return
        wait_time = self.connection_timeout if timeout is None else timeout
        if wait_time <= 0:
            raise ValueError("timeout must be positive")
        with self._condition:
            connected = self._condition.wait_for(
                lambda: self._connected or self._closed,
                timeout=wait_time,
            ) and self._connected
        if not connected:
            raise ConnectionUnavailable(
                f"Could not connect to ESP32 on {self.port!r} within {wait_time:g}s"
            )

    @property
    def connected(self) -> bool:
        with self._condition:
            return self._connected

    @property
    def sensors(self) -> Dict[str, Optional[bool]]:
        """Latest sensor values, or ``None`` before a reading is received."""
        with self._condition:
            return dict(self._sensor_state)

    def send_command(
        self, command: str, *, timeout: Optional[float] = None, **parameters: Any
    ) -> Dict[str, Any]:
        payload = validate_command(command, parameters)
        wait_time = self.command_timeout if timeout is None else timeout
        if wait_time <= 0:
            raise ValueError("timeout must be positive")
        return self._request(payload, wait_time)

    def status(self, *, timeout: Optional[float] = None) -> Dict[str, Any]:
        return self.send_command("system.status", timeout=timeout)

    def conveyor_start(self, *, timeout: Optional[float] = None) -> Dict[str, Any]:
        return self.send_command("conveyor.start", timeout=timeout)

    def conveyor_stop(self, *, timeout: Optional[float] = None) -> Dict[str, Any]:
        return self.send_command("conveyor.stop", timeout=timeout)

    def carousel_move(
        self, steps: int, *, timeout: Optional[float] = None
    ) -> Dict[str, Any]:
        return self.send_command("carousel.move", timeout=timeout, steps=steps)

    def carousel_jog_and_wait(self, steps: int) -> Dict[str, Any]:
        payload = validate_command("carousel.move", {"steps": steps})
        return self._request(payload, self.command_timeout, operation_timeout=240.0)

    def carousel_bin(self, index: int, *, timeout: Optional[float] = None) -> Dict[str, Any]:
        """Select a bin and return its completed operation event before proceeding."""
        return self.carousel_bin_and_wait(index, timeout=240.0 if timeout is None else timeout)

    def carousel_bin_and_wait(self, index: int, *, timeout: float = 240.0) -> Dict[str, Any]:
        """Select a bin and wait for its matching successful operation event.

        The timeout covers movement after acknowledgement. A timeout or
        disconnect leaves the physical outcome unknown and must not be retried
        automatically.
        """
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        payload = validate_command("carousel.bin", {"bin": index})
        return self._request(payload, self.command_timeout, operation_timeout=timeout)

    def sort_run(self, index: int, *, timeout: float = 250.0) -> Dict[str, Any]:
        """Run a calibrated firmware sorting cycle and await its completion."""
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        return self._request(validate_command("sort.run", {"bin": index}),
                             self.command_timeout, operation_timeout=timeout)

    def carousel_home(
        self,
        direction: int,
        max_steps: int,
        *,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        return self.send_command(
            "carousel.home",
            timeout=timeout,
            direction=direction,
            max_steps=max_steps,
        )

    def carousel_home_and_wait(self, direction: int, max_steps: int) -> Dict[str, Any]:
        payload = validate_command("carousel.home", {"direction": direction, "max_steps": max_steps})
        return self._request(payload, self.command_timeout, operation_timeout=240.0)

    def carousel_stop(self, *, timeout: Optional[float] = None) -> Dict[str, Any]:
        return self.send_command("carousel.stop", timeout=timeout)

    def servo_set(
        self,
        servo: int,
        angle: int,
        *,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        return self.send_command(
            "servo.set", timeout=timeout, servo=servo, angle=angle
        )

    def emergency_stop(self, *, timeout: Optional[float] = None) -> Dict[str, Any]:
        return self.send_command("system.estop", timeout=timeout)

    def reset_emergency_stop(
        self, *, timeout: Optional[float] = None
    ) -> Dict[str, Any]:
        return self.send_command("system.estop.reset", timeout=timeout)

    def get_event(self, timeout: Optional[float] = None) -> Optional[Dict[str, Any]]:
        """Return the next sensor, operation, state, or connection event."""
        try:
            return self._events.get(timeout=timeout)
        except queue.Empty:
            return None

    def set_mock_sensor(self, sensor: str, active: bool) -> None:
        """Inject a sensor transition while running in mock mode."""
        if not self.mock or self._mock_transport is None:
            raise ControllerError("set_mock_sensor is only available in mock mode")
        if sensor not in _SENSORS:
            raise ValueError(f"sensor must be one of: {', '.join(_SENSORS)}")
        if type(active) is not bool:
            raise ValueError("active must be a bool")
        self.start()
        self._mock_transport.set_sensor(sensor, active)

    def close(self) -> None:
        """Stop connection management and fail outstanding requests."""
        with self._condition:
            if self._closed:
                return
            self._closed = True
            self._connected = False
            serial_port = self._serial
            self._condition.notify_all()
        self._stop_event.set()

        if self._mock_transport is not None:
            self._mock_transport.close()
        if serial_port is not None:
            try:
                serial_port.close()
            except Exception:
                LOGGER.debug("Ignoring serial close error", exc_info=True)
        self._fail_pending(ConnectionUnavailable("Controller client closed"))

        if self._reader_thread is not None:
            self._reader_thread.join(timeout=1.0)

    def __enter__(self) -> "Esp32Controller":
        self.start()
        return self

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> None:
        self.close()

    def _request(
        self, payload: Dict[str, Any], timeout: float, *,
        operation_timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        self.start()
        if not self.mock:
            self.connect(self.connection_timeout)

        request_id = self._allocate_id()
        payload["id"] = request_id
        waiter: queue.Queue[Any] = queue.Queue(maxsize=1)
        operation_waiter: queue.Queue[Any] = queue.Queue(maxsize=1)
        is_status = payload["cmd"] == "system.status"

        with self._condition:
            if self._closed:
                raise ConnectionUnavailable("Controller client is closed")
            if is_status:
                if self._status_waiter is not None:
                    raise ControllerError("A status request is already in progress")
                self._status_waiter = waiter
            else:
                self._pending[request_id] = waiter
            serial_port = self._serial
            if not self.mock and serial_port is None:
                self._remove_waiter(request_id, waiter, is_status)
                raise ConnectionUnavailable("ESP32 disconnected before command send")
            if operation_timeout is not None:
                self._operation_waiters[request_id] = (payload["cmd"], operation_waiter)

        try:
            if self.mock:
                assert self._mock_transport is not None
                self._mock_transport.send(payload)
            else:
                encoded = (json.dumps(payload, separators=(",", ":")) + "\n").encode(
                    "utf-8"
                )
                try:
                    with self._write_lock:
                        serial_port.write(encoded)
                        serial_port.flush()
                except Exception as exc:
                    self._mark_disconnected(serial_port, exc)
                    raise ConnectionUnavailable(
                        f"Failed writing to ESP32 on {self.port!r}: {exc}"
                    ) from exc

            try:
                response = waiter.get(timeout=timeout)
            except queue.Empty as exc:
                raise CommandTimeout(
                    f"Timed out waiting for {payload['cmd']} response"
                ) from exc
            if isinstance(response, BaseException):
                raise response
            if response.get("type") == "error":
                raise CommandRejected(response)
            if operation_timeout is not None:
                try:
                    event = operation_waiter.get(timeout=operation_timeout)
                except queue.Empty as exc:
                    raise CommandTimeout(
                        f"Timed out waiting for {payload['cmd']} completion; position unknown"
                    ) from exc
                if isinstance(event, BaseException):
                    raise event
                if event.get("result") != "completed" or not event.get("position_known"):
                    raise ControllerError(f"Carousel operation did not complete: {event}")
                return event
        finally:
            self._remove_waiter(request_id, waiter, is_status)
            with self._condition:
                self._operation_waiters.pop(request_id, None)

        if isinstance(response, BaseException):
            raise response
        if response.get("type") == "error":
            raise CommandRejected(response)
        return response

    def _reader_loop(self) -> None:
        serial_module = self._serial_module
        retry_delay = self.reconnect_initial_delay

        while not self._stop_event.is_set():
            try:
                serial_port = serial_module.Serial(
                    self.port,
                    self.baudrate,
                    timeout=0.2,
                    write_timeout=1.0,
                )
            except (serial_module.SerialException, OSError, ValueError) as exc:
                self._events.put(
                    {"type": "connection", "state": "retrying", "error": str(exc)}
                )
                if self._stop_event.wait(retry_delay):
                    break
                retry_delay = min(retry_delay * 2, self.reconnect_max_delay)
                continue

            if self._stop_event.wait(self.startup_delay):
                serial_port.close()
                break
            with self._condition:
                if self._closed:
                    serial_port.close()
                    break
                self._serial = serial_port
                self._connected = True
                self._condition.notify_all()
            self._events.put(
                {"type": "connection", "state": "connected", "port": self.port}
            )
            retry_delay = self.reconnect_initial_delay

            while not self._stop_event.is_set():
                try:
                    line = serial_port.readline()
                except (serial_module.SerialException, OSError) as exc:
                    self._mark_disconnected(serial_port, exc)
                    break
                if not line:
                    continue
                self._read_message(line)

            if self._stop_event.is_set():
                break
            if self._stop_event.wait(retry_delay):
                break
            retry_delay = min(retry_delay * 2, self.reconnect_max_delay)

    def _read_message(self, line: bytes) -> None:
        try:
            decoded = line.decode("utf-8").strip()
            if not decoded:
                return
            message = json.loads(decoded)
            if not isinstance(message, dict):
                raise ValueError("serial JSON value is not an object")
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            self._events.put(
                {
                    "type": "protocol_error",
                    "message": str(exc),
                    "raw": line.decode("utf-8", errors="replace").strip(),
                }
            )
            return
        self._dispatch(message)

    def _dispatch(self, message: Dict[str, Any]) -> None:
        self._update_sensor_cache(message)
        message_type = message.get("type")
        waiter = None

        with self._condition:
            message_id = message.get("id")
            if (message_type == "event" and message.get("event") == "operation"
                    and type(message_id) is int):
                operation = self._operation_waiters.get(message_id)
                if operation is not None and message.get("cmd") == operation[0]:
                    try:
                        operation[1].put_nowait(message)
                    except queue.Full:
                        pass
            if isinstance(message_id, int) and not isinstance(message_id, bool):
                waiter = self._pending.get(message_id)
            elif message_type == "status":
                waiter = self._status_waiter
                if waiter is not None:
                    self._status_waiter = None

        if waiter is not None and message_type in ("ack", "error", "status"):
            try:
                waiter.put_nowait(message)
                return
            except queue.Full:
                pass
        self._events.put(message)

    def _update_sensor_cache(self, message: Mapping[str, Any]) -> None:
        event = message.get("event")
        if event == "sensor":
            sensor = message.get("sensor")
            active = message.get("active")
            if sensor in self._sensor_state and type(active) is bool:
                with self._condition:
                    self._sensor_state[sensor] = active
        sensors = message.get("sensors")
        if isinstance(sensors, dict):
            with self._condition:
                for sensor in _SENSORS:
                    active = sensors.get(sensor)
                    if type(active) is bool:
                        self._sensor_state[sensor] = active

    def _mark_disconnected(self, serial_port: Any, error: BaseException) -> None:
        with self._condition:
            if self._serial is not serial_port:
                return
            self._serial = None
            was_connected = self._connected
            self._connected = False
            self._condition.notify_all()
        try:
            serial_port.close()
        except Exception:
            LOGGER.debug("Ignoring serial close error", exc_info=True)
        self._fail_pending(ConnectionUnavailable(f"Serial connection lost: {error}"))
        if was_connected:
            self._events.put(
                {"type": "connection", "state": "disconnected", "error": str(error)}
            )

    def _fail_pending(self, error: BaseException) -> None:
        with self._condition:
            waiters = list(self._pending.values())
            self._pending.clear()
            waiters.extend(waiter for _, waiter in self._operation_waiters.values())
            if self._status_waiter is not None:
                waiters.append(self._status_waiter)
                self._status_waiter = None
        for waiter in waiters:
            try:
                waiter.put_nowait(error)
            except queue.Full:
                pass

    def _remove_waiter(
        self, request_id: int, waiter: queue.Queue[Any], is_status: bool
    ) -> None:
        with self._condition:
            if is_status:
                if self._status_waiter is waiter:
                    self._status_waiter = None
            elif self._pending.get(request_id) is waiter:
                del self._pending[request_id]

    def _allocate_id(self) -> int:
        with self._condition:
            request_id = self._next_id
            self._next_id = 1 if request_id >= 0xFFFFFFFF else request_id + 1
            return request_id

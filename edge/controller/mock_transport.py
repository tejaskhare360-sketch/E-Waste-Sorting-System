"""In-process mock that mirrors the ESP32 JSON responses and events."""

from __future__ import annotations

from typing import Any, Callable, Dict, Optional

from edge.bin_layout import BIN_CATEGORIES


class MockTransport:
    def __init__(self, emit: Callable[[Dict[str, Any]], None], *,
                 bin_positions: tuple[int, ...] | None = None) -> None:
        if bin_positions is not None and (
            len(bin_positions) != len(BIN_CATEGORIES)
            or any(type(p) is not int or abs(p) > 100000 for p in bin_positions)
            or len(set(bin_positions)) != len(bin_positions)
        ):
            raise ValueError("mock bin positions must be six distinct offsets within ±100000")
        self._emit = emit
        self._bin_positions = bin_positions
        self._connected = False
        self._estop = False
        self._conveyor_running = False
        self._mode = "idle"
        self._sensors: Dict[str, bool] = {"ir1": False, "ir2": False, "limit": False}
        self._carousel_position = 0
        self._carousel_position_known = False
        self._capturing = False
        self._captured: Dict[int, int] = {}
        self._servo_angles: Dict[str, Optional[int]] = {"1": None, "2": None}

    def start(self) -> None:
        if self._connected:
            return
        self._connected = True
        self._emit({"type": "event", "event": "state", "state": "ready"})

    def send(self, payload: Dict[str, Any]) -> None:
        if not self._connected:
            raise RuntimeError("mock transport is closed")

        command = payload["cmd"]
        command_id = payload["id"]
        if command == "system.status":
            self._emit(self._status())
            return
        if command == "system.estop":
            self._estop = True
            self._mode = "estop"
            self._conveyor_running = False
            self._carousel_position_known = False
            self._emit({"type": "event", "event": "state", "state": "estop"})
            self._ack(command_id, command)
            return
        if command == "system.estop.reset":
            if not self._estop:
                self._error(command_id, command, "not_stopped", "Emergency stop is not active")
            elif self._sensors["ir1"] or self._sensors["ir2"]:
                self._error(
                    command_id,
                    command,
                    "sensors_active",
                    "Clear both IR sensors before resetting estop",
                )
            else:
                self._estop = False
                self._mode = "idle"
                self._ack(command_id, command)
                self._emit({"type": "event", "event": "state", "state": "ready"})
            return

        if command == "conveyor.stop":
            self._conveyor_running = False
            self._ack(command_id, command)
            return
        if self._estop:
            self._error(
                command_id,
                command,
                "estop_active",
                "Reset emergency stop before motion commands",
            )
            return

        if command == "conveyor.start":
            self._conveyor_running = True
            self._ack(command_id, command)
        elif command.startswith("calibration."):
            if command == "calibration.cancel":
                self._capturing = False
                self._captured.clear()
            elif not self._carousel_position_known:
                self._error(command_id, command, "position_unknown", "Home carousel before calibration")
                return
            elif command == "calibration.begin":
                self._capturing = True
                self._captured.clear()
                self._conveyor_running = False
            elif command == "calibration.capture":
                index = payload["bin"]
                if not self._capturing or any(k != index and v == self._carousel_position for k, v in self._captured.items()):
                    self._error(command_id, command, "capture_failed", "Capture a distinct position")
                    return
                self._captured[index] = self._carousel_position
            elif command == "calibration.save":
                if not self._capturing or len(self._captured) != len(BIN_CATEGORIES):
                    self._error(command_id, command, "save_failed", "Capture all six positions")
                    return
                self._bin_positions = tuple(self._captured[i] for i in range(len(BIN_CATEGORIES)))
                self._capturing = False
                self._captured.clear()
            self._ack(command_id, command)
        elif command == "carousel.move":
            self._ack(command_id, command)
            if self._carousel_position_known:
                self._carousel_position += payload["steps"]
            self._operation(command_id, command, "completed")
        elif command in ("carousel.bin", "sort.run"):
            if self._bin_positions is None:
                self._error(command_id, command, "bins_uncalibrated", "Bin positions require calibration")
            elif not self._carousel_position_known:
                self._error(command_id, command, "position_unknown", "Home carousel before selecting a bin")
            elif abs(self._bin_positions[payload["bin"]] - self._carousel_position) > 100000:
                self._error(command_id, command, "step_limit", "Bin move exceeds configured command limit")
            else:
                self._carousel_position = self._bin_positions[payload["bin"]]
                if command == "sort.run":
                    self._conveyor_running = False
                self._ack(command_id, command)
                self._operation(command_id, command, "completed")
        elif command == "carousel.home":
            self._capturing = False
            self._captured.clear()
            self._carousel_position = 0
            self._carousel_position_known = True
            self._ack(command_id, command)
            self._operation(command_id, command, "completed")
        elif command == "carousel.stop":
            self._capturing = False
            self._captured.clear()
            self._carousel_position_known = False
            self._ack(command_id, command)
        elif command == "servo.set":
            self._servo_angles[str(payload["servo"])] = payload["angle"]
            self._ack(command_id, command)

    def set_sensor(self, sensor: str, active: bool) -> None:
        if not self._connected:
            raise RuntimeError("mock transport is closed")
        if self._sensors[sensor] == active:
            return
        self._sensors[sensor] = active
        self._emit(
            {
                "type": "event",
                "event": "sensor",
                "sensor": sensor,
                "active": active,
            }
        )

    def close(self) -> None:
        self._connected = False

    def _status(self) -> Dict[str, Any]:
        return {
            "type": "status",
            "mode": self._mode,
            "estop": self._estop,
            "conveyor_running": self._conveyor_running,
            "sensors": dict(self._sensors),
            "carousel": {
                "busy": False,
                "homing": False,
                "position_known": self._carousel_position_known,
                "calibrated": self._bin_positions is not None,
                "calibrating": self._capturing,
                "captured_mask": sum(1 << i for i in self._captured),
                **(
                    {"position_steps": self._carousel_position}
                    if self._carousel_position_known
                    else {}
                ),
            },
            "servos": dict(self._servo_angles),
        }

    def _ack(self, command_id: int, command: str) -> None:
        self._emit({"type": "ack", "id": command_id, "cmd": command})

    def _error(
        self, command_id: int, command: str, code: str, message: str
    ) -> None:
        self._emit(
            {
                "type": "error",
                "id": command_id,
                "cmd": command,
                "code": code,
                "message": message,
            }
        )

    def _operation(self, command_id: int, command: str, result: str) -> None:
        event: Dict[str, Any] = {
            "type": "event",
            "event": "operation",
            "id": command_id,
            "cmd": command,
            "result": result,
            "position_known": self._carousel_position_known,
        }
        if self._carousel_position_known:
            event["position_steps"] = self._carousel_position
        self._emit(event)

# Python to ESP32 controller

`Esp32Controller` sends newline-delimited JSON over USB serial using the
115200-baud protocol implemented in [`firmware/esp32`](../../firmware/esp32/README.md).
It supports conveyor, carousel, servo, emergency-stop, status, and sensor-event
handling. The same API can run against an in-process mock without an ESP32.

`carousel_bin(index)` waits for the matching `operation` event with a completed
result and known position before returning. Use it before starting the next
sorting stage. Its optional `timeout` is the movement-completion timeout in
seconds, defaulting to 240. The returned object is the operation event. A timeout,
disconnect, or aborted operation leaves the physical outcome uncertain. Do not
automatically proceed or retry. The lower-level `send_command` still returns
acknowledgements and must not be used as proof of completed movement.

## Setup

Use Python 3.10 or newer. From the repository root, create or activate a virtual
environment and install the controller dependency:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r edge/controller/requirements.txt
```

Install and upload the firmware following [`firmware/esp32/README.md`](../../firmware/esp32/README.md).
Connect the ESP32 DevKit V1 to the computer over USB, then find its serial port:

```sh
python -m serial.tools.list_ports
```

Common port names include `/dev/ttyUSB0` or `/dev/ttyACM0` on Linux,
`/dev/cu.usbserial-*` on macOS, and `COM3` on Windows. Use the port reported by
your system. Close any serial monitor or other program that already has the
port open.

## Basic use

Run from the repository root. The client reconnects with exponential backoff
when the USB serial device disappears. A command waiting for an acknowledgement
fails clearly if the connection drops; it is not automatically resent, because
the ESP32 may already have acted on it.

```python
from edge.controller import Esp32Controller

with Esp32Controller(port="/dev/cu.usbserial-0001") as controller:
    controller.connect(timeout=15)

    print(controller.status())
    controller.conveyor_start()
    controller.carousel_home(direction=-1, max_steps=5000)
    controller.carousel_move(steps=1024)
    controller.servo_set(servo=1, angle=90)
    controller.conveyor_stop()

    while True:
        event = controller.get_event(timeout=1)
        if event and event.get("event") == "sensor":
            print("sensor update:", event)
```

The firmware validates the carousel and servo limits too. The Python client
validates commands before sending them: carousel moves are nonzero relative
half-steps in `-100000..100000`, home direction is `-1` or `1`, home maximum is
`1..100000` steps, and servo angles are `0..180` degrees. `carousel.home`
requires a direction and a maximum step count. Slot mapping and servo mechanical
limits remain application configuration.

`system.status` replies from this firmware do not include the request ID. The
client allows one status request at a time and correlates its next status reply.
All other replies use the JSON request ID. Sensor transitions, operation
completion, state changes, and connection changes are available through
`get_event()`; the latest debounced input values are also available in
`controller.sensors`.

## Mock mode

Mock mode uses the same command validation and API without opening a serial
port. Carousel commands complete immediately and sensor transitions can be
injected for application development:

```python
from edge.controller import Esp32Controller

with Esp32Controller(mock=True) as controller:
    print(controller.status())
    controller.conveyor_start()
    controller.set_mock_sensor("ir1", True)
    print(controller.get_event(timeout=1))
    controller.conveyor_stop()
```

Mock mode simulates protocol behavior only; it does not exercise or verify the
physical firmware or hardware.

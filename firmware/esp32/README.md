# ESP32 firmware

This is an Arduino-framework PlatformIO project for the ESP32 DevKit V1. Pin
assignments are copied from the provisional table in [`docs/HARDWARE.md`](../../docs/HARDWARE.md).
That document says the mapping must be checked against the actual wiring.

## Safe startup and motion

- Conveyor enable/direction outputs and stepper coils are driven low at startup.
- Servos are left detached until Python explicitly sends `servo.set`.
- The conveyor and carousel do not start or home automatically. The carousel
  position remains unknown until a home operation completes.
- Carousel stepping, sensor debounce, serial parsing, and LCD refresh use
  polling and elapsed-time checks; the main loop does not wait for a motor
  operation to finish.
- After a successful move or a homing move, the final stepper phase remains
  energized to hold the platform. Verify the motor and driver are rated for
  continuous holding current and monitor temperature during commissioning.
  `carousel.stop`, emergency stop, and homing timeout release the outputs.
  After releasing an energized carousel, home it again before selecting a bin.
- Homing backs away from an already-active switch, then approaches it again.
  The supplied step limit covers both legs. A stuck switch times out.
- `system.estop` latches a software stop, disables the conveyor and stepper,
  detaches the servos, lights the red LED, and enables the buzzer. Reset with
  `system.estop.reset` after both IR sensors report clear. Outputs remain
  stopped after reset.

`docs/HARDWARE.md` has no GPIO assignment for a physical emergency-stop
switch. This firmware therefore handles emergency stop over serial; that
software command is not a substitute for a hardwired emergency-stop circuit.

## Commissioning values

The hardware document specifies GPIO numbers but does not specify sensor or
limit-switch polarity, external input bias, LED/buzzer polarity, or LCD I²C
address. `include/Config.h` contains visible defaults (`LOW` active inputs,
active-high LEDs and buzzer, and LCD address `0x27`). Verify or change these values
for the assembled modules before operation. Inputs use `INPUT`; GPIO 34 and 35
have no internal pull resistors enabled by this firmware.

The conveyor's default forward direction is configurable in `Config.h`. A
home command requires Python to provide the direction and maximum step count.
Servo commands require an explicit angle from 0 to 180 degrees; their usable
mechanical range must be set by the host/operator for the installed linkage.
Carousel movement uses relative half-steps. The logical bin order is 0 PCBs,
1 Wires, 2 Cells and Batteries, 3 Plastic Scrap, 4 Scrap Metals, and 5 Others.
Others remains a review destination. The physical positions are not documented.
Measure each signed half-step offset from the home switch and set all six
`BIN_POSITION_STEPS` entries in `include/Config.h` before using `carousel.bin`.
The default uncalibrated entries reject bin moves. A known home position is
required. Offsets must be distinct and within ±100000 half-steps, and each move
must also fit the command limit. Verify the physical bin order during commissioning.

`firmware/esp32/bin_layout.json` defines the logical category order. After
editing it, run `python firmware/sync_bin_layout.py` from the repository root
to generate the firmware and Python indexes. Then run
`python firmware/sync_arduino.py` to refresh the Arduino sketch. Use each
script with `--check` to verify the generated files.

## Build and upload

From this directory, use the installed PlatformIO Core CLI to build the
`esp32dev` environment and generate the compilation database for VS Code.

```sh
pio run -e esp32dev
pio run -e esp32dev -t compiledb
```

If `pio` is not on your PATH, use `python -m platformio` with the Python
interpreter that has PlatformIO installed. For this repository's existing
macOS/Linux virtual environment, from `firmware/esp32` that is
`../../.venv/bin/python -m platformio`.

Open the **repository root** in VS Code with the Microsoft C/C++ extension.
The workspace settings use the generated `compile_commands.json` for Arduino,
ESP32 and library include paths. Regenerate it after changing dependencies,
`platformio.ini`, or moving the project. The database contains local paths and
is intentionally ignored by Git. Reload the VS Code window if IntelliSense
has not picked it up yet.

This project does not use CMake. Workspace settings turn off automatic CMake
configuration. If a CMake executable error persists, check VS Code's user and
workspace settings for an empty `cmake.cmakePath`, remove that override, and
verify CMake Tools is disabled for this workspace. No CMake installation is
needed for the firmware build.

The firmware uses ArduinoJson, ESP32Servo, and LiquidCrystal_I2C from the
dependencies in `platformio.ini`.

## Serial protocol

Serial uses 115200 baud and newline-delimited JSON. Send one JSON object per
line. Replies and asynchronous events are each one JSON object per line. The
optional `id` is copied into acknowledgements, errors, and operation events.

| Command | Example | Behavior |
|---|---|---|
| `system.status` | `{"id":1,"cmd":"system.status"}` | Returns the current mode, debounced inputs, outputs, carousel position, and last servo angles. An unknown servo angle is `null`. |
| `conveyor.start` | `{"id":2,"cmd":"conveyor.start"}` | Runs the conveyor in configured forward direction. |
| `conveyor.stop` | `{"id":3,"cmd":"conveyor.stop"}` | Stops the conveyor. |
| `carousel.home` | `{"id":4,"cmd":"carousel.home","direction":-1,"max_steps":5000}` | Seeks the limit switch for at most `max_steps`. Direction must be `-1` or `1`. |
| `carousel.move` | `{"id":5,"cmd":"carousel.move","steps":1024}` | Moves a relative number of half-steps. Negative steps reverse direction. |
| `carousel.bin` | `{"id":10,"cmd":"carousel.bin","bin":0}` | Selects a calibrated logical bin from 0 to 5 after homing. Rejects uncalibrated layouts and unknown positions. |
| `carousel.stop` | `{"id":9,"cmd":"carousel.stop"}` | Stops an active carousel operation. |
| `servo.set` | `{"id":6,"cmd":"servo.set","servo":1,"angle":90}` | Attaches the selected servo and sets its angle. |
| `system.estop` | `{"id":7,"cmd":"system.estop"}` | Latches the software emergency stop. |
| `system.estop.reset` | `{"id":8,"cmd":"system.estop.reset"}` | Clears the latch if both IR sensors are clear. Does not restart outputs. |

Example sensor event:

```json
{"type":"event","event":"sensor","sensor":"ir1","active":true}
```

Commands receive `{"type":"ack",...}` or `{"type":"error",...}`. Carousel
commands also produce a later `{"type":"event","event":"operation",...}`
with `result` set to `completed`, `failed`, or `aborted`.

## Carousel calibration

Use the Edge Agent carousel panel with the machine clear and a physical stop
available. Verify switch polarity, home direction, driver supply and safe travel
before moving. Home with a verified direction and maximum step count. Begin
calibration, then jog in small measured half-step increments to align each
physical bin with the opening. Capture its logical bin index at that position.
Repeat for all six bins and save. The ESP32 stores the validated offsets in NVS;
`system.status` reports `carousel.calibrated`, `calibrating`, `captured_mask`
and the current `position_steps` when known. Test each bin using the panel.
Cancel discards staging without replacing the saved layout. Emergency stop,
stop and rehoming discard staging. Rehome after power loss or a stop.

Servo angles remain separately unconfigured until measured. Sorting requires
those angles in `Config.h` and a stopped conveyor with IR2 active. No physical
calibration or movement is verified by the firmware build.

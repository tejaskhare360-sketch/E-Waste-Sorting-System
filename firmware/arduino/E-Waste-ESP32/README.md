# E-Waste ESP32 Arduino sketch

Open `E-Waste-ESP32.ino` from this directory in Arduino IDE 2.3.11. Keep the
other files in the same directory. This sketch is a copy of the PlatformIO
implementation in `firmware/esp32`. Edit the master, then run
`python firmware/sync_bin_layout.py` followed by
`python firmware/sync_arduino.py` from the repository root to refresh this
copy. Use each script with `--check` to verify the generated files.

The master defines six logical bins in `include/Config.h`. Physical offsets
are uncalibrated by default. See the [master firmware notes](../../esp32/README.md)
for the order, calibration requirements, and JSON protocol.

## Install the board and libraries

1. In **File > Preferences**, add
   `https://espressif.github.io/arduino-esp32/package_esp32_index.json` to
   **Additional boards manager URLs**.
2. Open **Tools > Board > Boards Manager**, install **esp32 by Espressif
   Systems** (the compile check used version 3.3.12), then select
   **Tools > Board > esp32 > ESP32 Dev Module**.
3. In **Sketch > Include Library > Manage Libraries**, install **ArduinoJson**
   6.21.6 (keep it on 6.x) and **ESP32Servo** 3.2.1.
4. Install **LiquidCrystal_I2C** 1.1.4 from
   [Marco Schwartz's library](https://github.com/marcoschwartz/LiquidCrystal_I2C).
   Download its repository ZIP, check that `library.properties` reports
   `version=1.1.4`, then use **Sketch > Include Library > Add .ZIP Library**.
   This is the library used by the PlatformIO project. Avoid installing another
   library with the same `LiquidCrystal_I2C.h` header alongside it.

## Verify and upload

1. With **ESP32 Dev Module** selected, use **Sketch > Verify/Compile** to build.
   The LCD library declares AVR architecture support, so Arduino may warn about
   its architecture on ESP32. It compiled in the check described below.
2. Before connecting hardware for an upload, verify the provisional wiring,
   input polarity, LCD address and motor direction against the actual assembly.
   See [hardware notes](../../../docs/HARDWARE.md) and `Config.h`. Ensure
   actuators cannot move unexpectedly during commissioning.
3. Connect the ESP32 using a data-capable USB cable. Select its actual serial
   port under **Tools > Port** (for example `COM3` on Windows). Leave the other
   board settings at their defaults unless the board requires otherwise.
4. When the hardware is ready, select **Sketch > Upload**. If the board requires
   manual bootloader entry, follow its BOOT-button procedure when the IDE starts
   connecting. Open **Tools > Serial Monitor** at **115200 baud** if needed.

## Verification scope

The sketch compiled with ESP32 core 3.3.12, ArduinoJson 6.21.6, ESP32Servo
3.2.1 and LiquidCrystal_I2C 1.1.4 using the ESP32 Dev Module target. No upload
or physical hardware testing was performed. GPIO assignments remain
provisional and hardware behavior still requires commissioning.

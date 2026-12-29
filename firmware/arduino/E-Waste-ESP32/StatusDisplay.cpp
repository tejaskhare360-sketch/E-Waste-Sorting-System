#include "StatusDisplay.h"

#include <Wire.h>
#include <stdio.h>
#include <string.h>

#include "Config.h"

namespace {
const char* modeName(MachineMode mode) {
  switch (mode) {
    case MachineMode::Idle:
      return "READY";
    case MachineMode::CarouselMove:
      return "CAROUSEL MOVE";
    case MachineMode::CarouselHome:
      return "HOMING";
    case MachineMode::Sorting:
      return "SORTING";
    case MachineMode::EmergencyStop:
      return "E-STOP";
  }
  return "UNKNOWN";
}
}  // namespace

StatusDisplay::StatusDisplay()
    : lcd_(Config::LCD_I2C_ADDRESS, 20, 4) {}

void StatusDisplay::begin() {
  Wire.begin(Config::LCD_SDA_PIN, Config::LCD_SCL_PIN);
  lcd_.init();
  lcd_.backlight();
  started_ = true;
  writeLine(0, "E-Waste Sorter");
  writeLine(1, "Starting safely");
  writeLine(2, "Outputs disabled");
  writeLine(3, "Waiting for host");
  lastRefreshMs_ = millis();
}

void StatusDisplay::update(uint32_t nowMs, MachineMode mode,
                           const SensorSnapshot& sensors,
                           bool conveyorRunning, bool carouselBusy,
                           int64_t carouselPosition,
                           bool carouselPositionKnown) {
  if (!started_ ||
      static_cast<uint32_t>(nowMs - lastRefreshMs_) < Config::LCD_REFRESH_MS) {
    return;
  }
  lastRefreshMs_ = nowMs;

  char line[32];
  writeLine(0, modeName(mode));
  snprintf(line, sizeof(line), "1:%s 2:%s L:%s",
           sensors.ir1Active ? "ON" : "OFF",
           sensors.ir2Active ? "ON" : "OFF",
           sensors.limitActive ? "ON" : "OFF");
  writeLine(1, line);

  snprintf(line, sizeof(line), "Belt:%s Car:%s",
           conveyorRunning ? "RUN" : "STOP",
           carouselBusy ? "BUSY" : "IDLE");
  writeLine(2, line);

  if (carouselPositionKnown) {
    snprintf(line, sizeof(line), "Carousel step:%lld",
             static_cast<long long>(carouselPosition));
  } else {
    snprintf(line, sizeof(line), "Carousel: UNHOMED");
  }
  writeLine(3, line);
}

void StatusDisplay::writeLine(uint8_t row, const char* text) {
  char padded[21];
  memset(padded, ' ', 20);
  padded[20] = '\0';
  if (text != nullptr) {
    strncpy(padded, text, 20);
  }
  lcd_.setCursor(0, row);
  lcd_.print(padded);
}

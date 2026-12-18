#pragma once

#include <Arduino.h>
#include <LiquidCrystal_I2C.h>

#include "MachineTypes.h"

class StatusDisplay {
 public:
  StatusDisplay();
  void begin();
  void update(uint32_t nowMs, MachineMode mode,
              const SensorSnapshot& sensors, bool conveyorRunning,
              bool carouselBusy, int64_t carouselPosition,
              bool carouselPositionKnown);

 private:
  void writeLine(uint8_t row, const char* text);

  LiquidCrystal_I2C lcd_;
  uint32_t lastRefreshMs_ = 0;
  bool started_ = false;
};

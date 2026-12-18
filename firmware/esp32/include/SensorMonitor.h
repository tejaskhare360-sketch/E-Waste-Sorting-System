#pragma once

#include <Arduino.h>

#include "MachineTypes.h"

class SensorMonitor {
 public:
  void begin();
  size_t update(uint32_t nowMs, SensorEvent* events, size_t eventCapacity);
  SensorSnapshot snapshot() const;

 private:
  struct DebouncedInput {
    uint8_t pin = 0;
    uint8_t activeLevel = LOW;
    bool candidate = false;
    bool stable = false;
    uint32_t candidateSinceMs = 0;
  };

  static void initializeInput(DebouncedInput& input, uint8_t pin,
                              uint8_t activeLevel, uint32_t nowMs);
  static bool readActive(const DebouncedInput& input);
  static bool updateInput(DebouncedInput& input, uint32_t nowMs);

  DebouncedInput ir1_;
  DebouncedInput ir2_;
  DebouncedInput limit_;
};

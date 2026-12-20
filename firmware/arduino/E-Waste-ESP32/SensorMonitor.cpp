#include "SensorMonitor.h"

#include "Config.h"

void SensorMonitor::initializeInput(DebouncedInput& input, uint8_t pin,
                                    uint8_t activeLevel, uint32_t nowMs) {
  input.pin = pin;
  input.activeLevel = activeLevel;
  pinMode(pin, INPUT);
  input.candidate = digitalRead(pin) == activeLevel;
  input.stable = input.candidate;
  input.candidateSinceMs = nowMs;
}

void SensorMonitor::begin() {
  const uint32_t now = millis();
  initializeInput(ir1_, Config::IR_SENSOR_1_PIN, Config::SENSOR_ACTIVE_LEVEL,
                  now);
  initializeInput(ir2_, Config::IR_SENSOR_2_PIN, Config::SENSOR_ACTIVE_LEVEL,
                  now);
  initializeInput(limit_, Config::LIMIT_SWITCH_PIN,
                  Config::LIMIT_ACTIVE_LEVEL, now);
}

bool SensorMonitor::readActive(const DebouncedInput& input) {
  return digitalRead(input.pin) == input.activeLevel;
}

bool SensorMonitor::updateInput(DebouncedInput& input, uint32_t nowMs) {
  const bool raw = readActive(input);
  if (raw != input.candidate) {
    input.candidate = raw;
    input.candidateSinceMs = nowMs;
  }

  if (input.stable != input.candidate &&
      static_cast<uint32_t>(nowMs - input.candidateSinceMs) >=
          Config::INPUT_DEBOUNCE_MS) {
    input.stable = input.candidate;
    return true;
  }
  return false;
}

size_t SensorMonitor::update(uint32_t nowMs, SensorEvent* events,
                             size_t eventCapacity) {
  size_t count = 0;
  if (updateInput(ir1_, nowMs) && count < eventCapacity) {
    events[count].name = "ir1";
    events[count].active = ir1_.stable;
    ++count;
  }
  if (updateInput(ir2_, nowMs) && count < eventCapacity) {
    events[count].name = "ir2";
    events[count].active = ir2_.stable;
    ++count;
  }
  if (updateInput(limit_, nowMs) && count < eventCapacity) {
    events[count].name = "limit";
    events[count].active = limit_.stable;
    ++count;
  }
  return count;
}

SensorSnapshot SensorMonitor::snapshot() const {
  SensorSnapshot state;
  state.ir1Active = ir1_.stable;
  state.ir2Active = ir2_.stable;
  state.limitActive = limit_.stable;
  return state;
}

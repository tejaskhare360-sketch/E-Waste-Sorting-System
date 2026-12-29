#pragma once

#include <Arduino.h>
#include <Preferences.h>
#include "Config.h"

// Captures measured half-step coordinates relative to a successful home.
class CarouselCalibration {
 public:
  void begin() {
    for (uint8_t i = 0; i < Config::BIN_COUNT; ++i) positions_[i] = Config::BIN_POSITION_STEPS[i];
    valid_ = valid(positions_);
    Preferences prefs;
    if (!prefs.begin("carousel-cal", true)) return;
    Record record{};
    if (prefs.getBytesLength("layout") == sizeof(record) &&
        prefs.getBytes("layout", &record, sizeof(record)) == sizeof(record) &&
        record.version == 1 && valid(record.positions)) {
      for (uint8_t i = 0; i < Config::BIN_COUNT; ++i) positions_[i] = record.positions[i];
      valid_ = true;
    }
    prefs.end();
  }

  bool calibrated() const { return valid_; }
  int32_t position(uint8_t bin) const { return positions_[bin]; }
  bool capturing() const { return capturing_; }
  uint8_t capturedMask() const { return mask_; }
  void start() { capturing_ = true; mask_ = 0; }
  void cancel() { capturing_ = false; mask_ = 0; }
  bool capture(uint8_t bin, int64_t position) {
    if (!capturing_ || bin >= Config::BIN_COUNT ||
        position < -Config::MAX_CAROUSEL_COMMAND_STEPS ||
        position > Config::MAX_CAROUSEL_COMMAND_STEPS) return false;
    for (uint8_t i = 0; i < Config::BIN_COUNT; ++i)
      if (i != bin && (mask_ & (1U << i)) && staged_[i] == position) return false;
    staged_[bin] = static_cast<int32_t>(position);
    mask_ |= 1U << bin;
    return true;
  }
  bool save() {
    if (!capturing_ || mask_ != (1U << Config::BIN_COUNT) - 1 || !valid(staged_)) return false;
    Record record{};
    record.version = 1;
    for (uint8_t i = 0; i < Config::BIN_COUNT; ++i) record.positions[i] = staged_[i];
    Preferences prefs;
    if (!prefs.begin("carousel-cal", false)) return false;
    bool saved = prefs.putBytes("layout", &record, sizeof(record)) == sizeof(record);
    prefs.end();
    if (!saved) return false;
    for (uint8_t i = 0; i < Config::BIN_COUNT; ++i) positions_[i] = staged_[i];
    valid_ = true;
    cancel();
    return true;
  }

 private:
  struct Record { uint32_t version; int32_t positions[Config::BIN_COUNT]; };
  static bool valid(const int32_t* values) {
    int32_t lowest = values[0], highest = values[0];
    for (uint8_t i = 0; i < Config::BIN_COUNT; ++i) {
      if (values[i] == Config::UNCALIBRATED_BIN_POSITION ||
          values[i] < -Config::MAX_CAROUSEL_COMMAND_STEPS ||
          values[i] > Config::MAX_CAROUSEL_COMMAND_STEPS) return false;
      for (uint8_t j = 0; j < i; ++j) if (values[i] == values[j]) return false;
      if (values[i] < lowest) lowest = values[i];
      if (values[i] > highest) highest = values[i];
    }
    return static_cast<int64_t>(highest) - lowest <= Config::MAX_CAROUSEL_COMMAND_STEPS;
  }
  int32_t positions_[Config::BIN_COUNT]{};
  int32_t staged_[Config::BIN_COUNT]{};
  uint8_t mask_ = 0;
  bool valid_ = false;
  bool capturing_ = false;
};

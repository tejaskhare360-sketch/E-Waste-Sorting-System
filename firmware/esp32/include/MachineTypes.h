#pragma once

#include <Arduino.h>

enum class MachineMode : uint8_t {
  Idle,
  CarouselMove,
  CarouselHome,
  Sorting,
  EmergencyStop,
};

struct SensorSnapshot {
  bool ir1Active = false;
  bool ir2Active = false;
  bool limitActive = false;
};

struct SensorEvent {
  const char* name = nullptr;
  bool active = false;
};

struct Command {
  char name[32] = {0};
  bool hasId = false;
  uint32_t id = 0;

  bool hasSteps = false;
  int32_t steps = 0;
  bool hasDirection = false;
  int8_t direction = 0;
  bool hasMaxSteps = false;
  uint32_t maxSteps = 0;
  bool hasBin = false;
  uint8_t bin = 0;
  bool hasServo = false;
  uint8_t servo = 0;
  bool hasAngle = false;
  int16_t angle = 0;
};

enum class CarouselResult : uint8_t {
  None,
  MoveComplete,
  HomeComplete,
  HomeTimeout,
};

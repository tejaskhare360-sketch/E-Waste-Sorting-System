#pragma once

#include <Arduino.h>

#include "ActuatorController.h"
#include "MachineTypes.h"
#include "SensorMonitor.h"
#include "SerialProtocol.h"
#include "StatusDisplay.h"

class MachineController {
 public:
  void begin();
  void update();

 private:
  void handleCommand(const Command& command);
  void sendStatus();
  void updateOutputsAndDisplay(uint32_t nowMs);
  void beginOperation(const Command& command);
  void finishOperation(CarouselResult result);
  void abortOperation(const char* reason);
  bool rejectIfStopped(const Command& command);

  SensorMonitor sensors_;
  ActuatorController actuators_;
  SerialProtocol protocol_;
  StatusDisplay display_;

  MachineMode mode_ = MachineMode::Idle;
  Command activeOperation_{};
};

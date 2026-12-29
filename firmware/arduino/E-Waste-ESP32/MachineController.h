#pragma once

#include <Arduino.h>

#include "ActuatorController.h"
#include "CarouselCalibration.h"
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
  void updateSort(uint32_t nowMs);
  bool sortActive_ = false;
  uint8_t sortStage_ = 0;
  uint32_t sortStageAt_ = 0;

  SensorMonitor sensors_;
  ActuatorController actuators_;
  CarouselCalibration calibration_;
  SerialProtocol protocol_;
  StatusDisplay display_;

  MachineMode mode_ = MachineMode::Idle;
  Command activeOperation_{};
};

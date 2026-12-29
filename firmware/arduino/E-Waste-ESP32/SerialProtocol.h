#pragma once

#include <Arduino.h>
#include <ArduinoJson.h>

#include "MachineTypes.h"

class SerialProtocol {
 public:
  void begin();
  bool readCommand(Command& command);

  void sendAck(const Command& command);
  void sendError(const Command& command, const char* code,
                 const char* message);
  void sendProtocolError(const char* code, const char* message);
  void sendSensorEvent(const SensorEvent& event);
  void sendStateEvent(const char* state);
  void sendOperationEvent(bool hasId, uint32_t id, const char* command,
                          const char* result, const char* reason,
                          int64_t position, bool positionKnown);
  void sendStatus(MachineMode mode, const SensorSnapshot& sensors,
                  bool conveyorRunning, bool carouselBusy,
                  bool carouselHoming, int64_t carouselPosition,
                  bool carouselPositionKnown, int16_t servo1Angle,
                  int16_t servo2Angle, bool calibrated, bool capturing,
                  uint8_t capturedMask);

 private:
  void writeDocument(JsonDocument& document);
  void resetLine();

  static constexpr size_t kLineCapacity = 256;
  char line_[kLineCapacity] = {0};
  size_t lineLength_ = 0;
  bool discardingLine_ = false;
};

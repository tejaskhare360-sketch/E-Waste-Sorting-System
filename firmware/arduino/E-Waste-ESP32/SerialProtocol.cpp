#include "SerialProtocol.h"

#include <string.h>

namespace {
const char* modeName(MachineMode mode) {
  switch (mode) {
    case MachineMode::Idle:
      return "idle";
    case MachineMode::CarouselMove:
      return "carousel_move";
    case MachineMode::CarouselHome:
      return "carousel_home";
    case MachineMode::Sorting:
      return "sorting";
    case MachineMode::EmergencyStop:
      return "estop";
  }
  return "unknown";
}
}  // namespace

void SerialProtocol::begin() {
  lineLength_ = 0;
  discardingLine_ = false;
}

bool SerialProtocol::readCommand(Command& command) {
  while (Serial.available() > 0) {
    const char character = static_cast<char>(Serial.read());
    if (character == '\r') continue;
    if (character != '\n') {
      if (discardingLine_) continue;
      if (lineLength_ + 1 >= kLineCapacity) {
        discardingLine_ = true;
        continue;
      }
      line_[lineLength_++] = character;
      continue;
    }

    if (discardingLine_) {
      resetLine();
      sendProtocolError("line_too_long", "JSON command exceeds 255 bytes");
      return false;
    }
    if (lineLength_ == 0) continue;
    line_[lineLength_] = '\0';

    StaticJsonDocument<256> document;
    const DeserializationError parseError = deserializeJson(document, line_);
    if (parseError) {
      resetLine();
      sendProtocolError("invalid_json", "Could not parse command JSON");
      return false;
    }
    if (!document.is<JsonObject>()) {
      resetLine();
      sendProtocolError("invalid_command", "Command must be a JSON object");
      return false;
    }

    command = Command{};
    JsonVariantConst commandName = document["cmd"];
    if (!commandName.is<const char*>()) {
      resetLine();
      sendProtocolError("missing_cmd", "Command requires a string cmd field");
      return false;
    }
    strncpy(command.name, commandName.as<const char*>(),
            sizeof(command.name) - 1);
    command.name[sizeof(command.name) - 1] = '\0';

    JsonVariantConst id = document["id"];
    if (!id.isNull()) {
      if (!id.is<uint32_t>()) {
        resetLine();
        sendProtocolError("invalid_id", "id must be an unsigned integer");
        return false;
      }
      command.hasId = true;
      command.id = id.as<uint32_t>();
    }

    JsonVariantConst steps = document["steps"];
    if (!steps.isNull()) {
      command.hasSteps = steps.is<int32_t>();
      if (command.hasSteps) command.steps = steps.as<int32_t>();
    }
    JsonVariantConst direction = document["direction"];
    if (!direction.isNull()) {
      command.hasDirection = direction.is<int8_t>();
      if (command.hasDirection) command.direction = direction.as<int8_t>();
    }
    JsonVariantConst maxSteps = document["max_steps"];
    if (!maxSteps.isNull()) {
      command.hasMaxSteps = maxSteps.is<uint32_t>();
      if (command.hasMaxSteps) command.maxSteps = maxSteps.as<uint32_t>();
    }
    JsonVariantConst bin = document["bin"];
    if (!bin.isNull()) {
      command.hasBin = bin.is<uint8_t>();
      if (command.hasBin) command.bin = bin.as<uint8_t>();
    }
    JsonVariantConst servo = document["servo"];
    if (!servo.isNull()) {
      command.hasServo = servo.is<uint8_t>();
      if (command.hasServo) command.servo = servo.as<uint8_t>();
    }
    JsonVariantConst angle = document["angle"];
    if (!angle.isNull()) {
      command.hasAngle = angle.is<int16_t>();
      if (command.hasAngle) command.angle = angle.as<int16_t>();
    }

    resetLine();
    return true;
  }
  return false;
}

void SerialProtocol::sendAck(const Command& command) {
  StaticJsonDocument<128> document;
  document["type"] = "ack";
  if (command.hasId) document["id"] = command.id;
  document["cmd"] = command.name;
  writeDocument(document);
}

void SerialProtocol::sendError(const Command& command, const char* code,
                               const char* message) {
  StaticJsonDocument<192> document;
  document["type"] = "error";
  if (command.hasId) document["id"] = command.id;
  document["cmd"] = command.name;
  document["code"] = code;
  document["message"] = message;
  writeDocument(document);
}

void SerialProtocol::sendProtocolError(const char* code, const char* message) {
  StaticJsonDocument<160> document;
  document["type"] = "error";
  document["code"] = code;
  document["message"] = message;
  writeDocument(document);
}

void SerialProtocol::sendSensorEvent(const SensorEvent& event) {
  StaticJsonDocument<128> document;
  document["type"] = "event";
  document["event"] = "sensor";
  document["sensor"] = event.name;
  document["active"] = event.active;
  writeDocument(document);
}

void SerialProtocol::sendStateEvent(const char* state) {
  StaticJsonDocument<96> document;
  document["type"] = "event";
  document["event"] = "state";
  document["state"] = state;
  writeDocument(document);
}

void SerialProtocol::sendOperationEvent(bool hasId, uint32_t id,
                                        const char* command,
                                        const char* result,
                                        const char* reason,
                                        int64_t position,
                                        bool positionKnown) {
  StaticJsonDocument<192> document;
  document["type"] = "event";
  document["event"] = "operation";
  if (hasId) document["id"] = id;
  document["cmd"] = command;
  document["result"] = result;
  if (reason != nullptr) document["reason"] = reason;
  document["position_known"] = positionKnown;
  if (positionKnown) document["position_steps"] = position;
  writeDocument(document);
}

void SerialProtocol::sendStatus(MachineMode mode,
                                const SensorSnapshot& sensors,
                                bool conveyorRunning, bool carouselBusy,
                                bool carouselHoming,
                                int64_t carouselPosition,
                                bool carouselPositionKnown,
                                int16_t servo1Angle, int16_t servo2Angle,
                                bool calibrated, bool capturing, uint8_t capturedMask) {
  StaticJsonDocument<512> document;
  document["type"] = "status";
  document["mode"] = modeName(mode);
  document["estop"] = mode == MachineMode::EmergencyStop;
  document["conveyor_running"] = conveyorRunning;
  JsonObject sensorState = document.createNestedObject("sensors");
  sensorState["ir1"] = sensors.ir1Active;
  sensorState["ir2"] = sensors.ir2Active;
  sensorState["limit"] = sensors.limitActive;
  JsonObject carousel = document.createNestedObject("carousel");
  carousel["busy"] = carouselBusy;
  carousel["homing"] = carouselHoming;
  carousel["position_known"] = carouselPositionKnown;
  carousel["calibrated"] = calibrated;
  carousel["calibrating"] = capturing;
  carousel["captured_mask"] = capturedMask;
  if (carouselPositionKnown) carousel["position_steps"] = carouselPosition;
  JsonObject servos = document.createNestedObject("servos");
  if (servo1Angle >= 0) servos["1"] = servo1Angle;
  else servos["1"] = nullptr;
  if (servo2Angle >= 0) servos["2"] = servo2Angle;
  else servos["2"] = nullptr;
  writeDocument(document);
}

void SerialProtocol::writeDocument(JsonDocument& document) {
  serializeJson(document, Serial);
  Serial.write('\n');
}

void SerialProtocol::resetLine() {
  lineLength_ = 0;
  discardingLine_ = false;
  line_[0] = '\0';
}

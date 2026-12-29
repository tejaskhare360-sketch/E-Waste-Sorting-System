#include "MachineController.h"

#include <string.h>

#include "Config.h"

namespace {
bool isCarouselOperation(MachineMode mode) {
  return mode == MachineMode::CarouselMove ||
         mode == MachineMode::CarouselHome || mode == MachineMode::Sorting;
}

bool servoLayoutCalibrated() {
  const int16_t angles[] = {Config::DIVERTER_REST, Config::DIVERTER_PUSH,
                            Config::GATE_CLOSED, Config::GATE_OPEN};
  for (int16_t angle : angles) if (angle < 0 || angle > 180) return false;
  return true;
}

}  // namespace

void MachineController::begin() {
  protocol_.begin();
  sensors_.begin();
  actuators_.begin();
  calibration_.begin();
  display_.begin();
  mode_ = MachineMode::Idle;
  actuators_.setIndicators(true, false);
  protocol_.sendStateEvent("ready");
}

void MachineController::update() {
  SensorEvent events[3];
  const size_t eventCount =
      sensors_.update(millis(), events, sizeof(events) / sizeof(events[0]));
  for (size_t index = 0; index < eventCount; ++index) {
    // Restore the conveyor's entry/camera behavior on debounced edges.
    // IR2 takes priority if both sensors become active together.
    if (mode_ != MachineMode::EmergencyStop && events[index].active) {
      if (!sortActive_ && !calibration_.capturing() && strcmp(events[index].name, "ir1") == 0 &&
          !sensors_.snapshot().ir2Active) {
        actuators_.startConveyor();
      } else if (strcmp(events[index].name, "ir2") == 0) {
        actuators_.stopConveyor();
      }
    }
    protocol_.sendSensorEvent(events[index]);
  }

  Command command;
  if (protocol_.readCommand(command)) {
    handleCommand(command);
  }

  const SensorSnapshot snapshot = sensors_.snapshot();
  const CarouselResult result =
      actuators_.updateCarousel(snapshot.limitActive, micros());
  if (result != CarouselResult::None) {
    finishOperation(result);
  }
  updateSort(millis());

  updateOutputsAndDisplay(millis());
}

void MachineController::handleCommand(const Command& command) {
  if (strcmp(command.name, "system.status") == 0) {
    sendStatus();
    return;
  }

  if (strcmp(command.name, "system.estop") == 0) {
    if (mode_ != MachineMode::EmergencyStop) {
      actuators_.emergencyStop();
      calibration_.cancel();
      abortOperation("estop");
      sortActive_ = false;
      sortStage_ = 0;
      mode_ = MachineMode::EmergencyStop;
      actuators_.setIndicators(false, true);
      protocol_.sendStateEvent("estop");
    }
    protocol_.sendAck(command);
    return;
  }

  if (strcmp(command.name, "system.estop.reset") == 0) {
    if (mode_ != MachineMode::EmergencyStop) {
      protocol_.sendError(command, "not_stopped", "Emergency stop is not active");
      return;
    }
    const SensorSnapshot snapshot = sensors_.snapshot();
    if (snapshot.ir1Active || snapshot.ir2Active) {
      protocol_.sendError(command, "sensors_active",
                          "Clear both IR sensors before resetting estop");
      return;
    }
    mode_ = MachineMode::Idle;
    actuators_.setIndicators(true, false);
    protocol_.sendAck(command);
    protocol_.sendStateEvent("ready");
    return;
  }

  // Stop commands remain accepted while the emergency-stop latch is active.
  if (strcmp(command.name, "conveyor.stop") == 0) {
    actuators_.stopConveyor();
    protocol_.sendAck(command);
    return;
  }

  if (rejectIfStopped(command)) return;

  if (strncmp(command.name, "calibration.", 12) == 0) {
    if (mode_ != MachineMode::Idle) {
      protocol_.sendError(command, "busy", "Wait for carousel motion to finish");
      return;
    }
    if (strcmp(command.name, "calibration.cancel") == 0) {
      calibration_.cancel();
    } else if (!actuators_.carouselPositionKnown()) {
      protocol_.sendError(command, "position_unknown", "Home carousel before calibration");
      return;
    } else if (strcmp(command.name, "calibration.begin") == 0) {
      actuators_.stopConveyor();
      calibration_.start();
    } else if (strcmp(command.name, "calibration.capture") == 0) {
      if (!command.hasBin || !calibration_.capture(command.bin, actuators_.carouselPosition())) {
        protocol_.sendError(command, "capture_failed", "Begin calibration and select a distinct in-range position");
        return;
      }
    } else if (strcmp(command.name, "calibration.save") == 0) {
      if (!calibration_.save()) {
        protocol_.sendError(command, "save_failed", "Capture six distinct positions and check storage");
        return;
      }
    } else {
      protocol_.sendError(command, "unknown_command", "Unknown calibration command");
      return;
    }
    protocol_.sendAck(command);
    return;
  }

  if (strcmp(command.name, "conveyor.start") == 0) {
    if (sortActive_ || calibration_.capturing()) {
      protocol_.sendError(command, "busy", "Sorting or calibration is active");
      return;
    }
    actuators_.startConveyor();
    protocol_.sendAck(command);
    return;
  }
  const bool runSort = strcmp(command.name, "sort.run") == 0;
  if (strcmp(command.name, "carousel.bin") == 0 || runSort) {
    if (!command.hasBin || command.bin >= Config::BIN_COUNT) {
      protocol_.sendError(command, "invalid_bin", "bin must be an integer from 0 to 5");
      return;
    }
    if (mode_ != MachineMode::Idle) {
      protocol_.sendError(command, "busy", "Carousel is already active");
      return;
    }
    if (calibration_.capturing()) {
      protocol_.sendError(command, "calibration_active", "Save or cancel calibration first");
      return;
    }
    if (!calibration_.calibrated()) {
      protocol_.sendError(command, "bins_uncalibrated", "Bin positions require calibration");
      return;
    }
    if (runSort && !servoLayoutCalibrated()) {
      protocol_.sendError(command, "servos_uncalibrated", "Servo positions require calibration");
      return;
    }
    if (runSort && (!sensors_.snapshot().ir2Active || actuators_.conveyorRunning())) {
      protocol_.sendError(command, "item_not_ready", "IR2 must be active and conveyor stopped");
      return;
    }
    if (!actuators_.carouselPositionKnown()) {
      protocol_.sendError(command, "position_unknown", "Home carousel before selecting a bin");
      return;
    }
    const int64_t delta = static_cast<int64_t>(calibration_.position(command.bin)) -
                          actuators_.carouselPosition();
    if (delta < -Config::MAX_CAROUSEL_COMMAND_STEPS ||
        delta > Config::MAX_CAROUSEL_COMMAND_STEPS) {
      protocol_.sendError(command, "step_limit", "Bin move exceeds configured command limit");
      return;
    }
    if (delta != 0 && !actuators_.startCarouselMove(static_cast<int32_t>(delta))) {
      protocol_.sendError(command, "busy", "Carousel is already active");
      return;
    }
    sortActive_ = runSort;
    if (runSort) actuators_.stopConveyor();
    mode_ = MachineMode::CarouselMove;
    beginOperation(command);
    protocol_.sendAck(command);
    if (delta == 0) finishOperation(CarouselResult::MoveComplete);
    return;
  }
  if (strcmp(command.name, "carousel.move") == 0) {
    if (!command.hasSteps || command.steps == 0) {
      protocol_.sendError(command, "invalid_steps",
                          "carousel.move requires nonzero integer steps");
      return;
    }
    const int64_t magnitude = command.steps > 0
                                  ? static_cast<int64_t>(command.steps)
                                  : -static_cast<int64_t>(command.steps);
    if (magnitude > Config::MAX_CAROUSEL_COMMAND_STEPS) {
      protocol_.sendError(command, "step_limit",
                          "steps exceeds configured command limit");
      return;
    }
    if (mode_ != MachineMode::Idle) {
      protocol_.sendError(command, "busy", "Carousel is already active");
      return;
    }
    if (!actuators_.startCarouselMove(command.steps)) {
      protocol_.sendError(command, "busy", "Carousel is already active");
      return;
    }
    mode_ = MachineMode::CarouselMove;
    beginOperation(command);
    protocol_.sendAck(command);
    return;
  }
  if (strcmp(command.name, "carousel.stop") == 0) {
    if (sortActive_) {
      protocol_.sendError(command, "busy", "Use emergency stop to abort sorting");
      return;
    }
    calibration_.cancel();
    if (isCarouselOperation(mode_)) {
      actuators_.stopCarousel();
      protocol_.sendAck(command);
      abortOperation("requested");
      mode_ = MachineMode::Idle;
      return;
    }
    actuators_.stopCarousel();
    protocol_.sendAck(command);
    return;
  }
  if (strcmp(command.name, "carousel.home") == 0) {
    if (!command.hasDirection ||
        (command.direction != -1 && command.direction != 1) ||
        !command.hasMaxSteps || command.maxSteps == 0 ||
        command.maxSteps > Config::MAX_CAROUSEL_HOME_STEPS) {
      protocol_.sendError(
          command, "invalid_home_parameters",
          "carousel.home requires direction (-1 or 1) and max_steps");
      return;
    }
    if (mode_ != MachineMode::Idle) {
      protocol_.sendError(command, "busy", "Carousel is already active");
      return;
    }
    calibration_.cancel();
    const bool started = actuators_.startCarouselHome(
        command.direction, command.maxSteps, sensors_.snapshot().limitActive);
    if (!started) {
      protocol_.sendError(command, "home_failed", "Carousel could not start homing");
      return;
    }
    if (actuators_.carouselBusy()) {
      mode_ = MachineMode::CarouselHome;
      beginOperation(command);
    } else {
      // Defensive handling if homing completes immediately.
      activeOperation_ = command;
      protocol_.sendAck(command);
      finishOperation(CarouselResult::HomeComplete);
      return;
    }
    protocol_.sendAck(command);
    return;
  }
  if (strcmp(command.name, "servo.set") == 0) {
    if (sortActive_) {
      protocol_.sendError(command, "busy", "Sorting is active");
      return;
    }
    if (!command.hasServo || !command.hasAngle || command.servo < 1 ||
        command.servo > 2 || command.angle < 0 || command.angle > 180) {
      protocol_.sendError(command, "invalid_servo_parameters",
                          "servo.set requires servo 1 or 2 and angle 0..180");
      return;
    }
    if (!actuators_.setServo(command.servo, command.angle)) {
      protocol_.sendError(command, "servo_failed", "Servo command rejected");
      return;
    }
    protocol_.sendAck(command);
    return;
  }

  protocol_.sendError(command, "unknown_command", "Command is not supported");
}

void MachineController::sendStatus() {
  protocol_.sendStatus(
      mode_, sensors_.snapshot(), actuators_.conveyorRunning(),
      actuators_.carouselBusy(), actuators_.carouselHoming(),
      actuators_.carouselPosition(), actuators_.carouselPositionKnown(),
      actuators_.servoAngle(1), actuators_.servoAngle(2), calibration_.calibrated(),
      calibration_.capturing(), calibration_.capturedMask());
}

void MachineController::updateOutputsAndDisplay(uint32_t nowMs) {
  const bool stopped = mode_ == MachineMode::EmergencyStop;
  actuators_.setIndicators(!stopped, stopped);
  display_.update(nowMs, mode_, sensors_.snapshot(),
                  actuators_.conveyorRunning(), actuators_.carouselBusy(),
                  actuators_.carouselPosition(),
                  actuators_.carouselPositionKnown());
}

void MachineController::beginOperation(const Command& command) {
  activeOperation_ = command;
}

void MachineController::finishOperation(CarouselResult result) {
  if (sortActive_ && result == CarouselResult::MoveComplete && sortStage_ == 0) {
    mode_ = MachineMode::Sorting;
    actuators_.setServo(2, Config::GATE_CLOSED);
    actuators_.setServo(1, Config::DIVERTER_REST);
    sortStage_ = 1;
    sortStageAt_ = millis();
    return;
  }
  if (!isCarouselOperation(mode_) && result != CarouselResult::HomeComplete) {
    return;
  }
  const char* commandName = activeOperation_.name;
  const char* resultName = "completed";
  const char* reason = nullptr;
  if (result == CarouselResult::HomeTimeout) {
    resultName = "failed";
    reason = "home_timeout";
  }
  protocol_.sendOperationEvent(
      activeOperation_.hasId, activeOperation_.id, commandName, resultName,
      reason, actuators_.carouselPosition(),
      actuators_.carouselPositionKnown());
  mode_ = MachineMode::Idle;
  activeOperation_ = Command{};
}

void MachineController::updateSort(uint32_t nowMs) {
  if (!sortActive_ || mode_ != MachineMode::Sorting) return;
  const uint32_t delays[] = {300, 500, 1000, 400, 400};
  if (static_cast<uint32_t>(nowMs - sortStageAt_) < delays[sortStage_ - 1]) return;
  sortStageAt_ = nowMs;
  switch (sortStage_++) {
    case 1: actuators_.setServo(1, Config::DIVERTER_PUSH); break;
    case 2: actuators_.setServo(2, Config::GATE_OPEN); break;
    case 3: actuators_.setServo(2, Config::GATE_CLOSED); break;
    case 4: actuators_.setServo(1, Config::DIVERTER_REST); break;
    case 5:
      sortActive_ = false;
      sortStage_ = 0;
      finishOperation(CarouselResult::MoveComplete);
      break;
  }
}

void MachineController::abortOperation(const char* reason) {
  if (!isCarouselOperation(mode_)) return;
  const char* commandName = activeOperation_.name;
  protocol_.sendOperationEvent(
      activeOperation_.hasId, activeOperation_.id, commandName, "aborted",
      reason, actuators_.carouselPosition(),
      actuators_.carouselPositionKnown());
  activeOperation_ = Command{};
}

bool MachineController::rejectIfStopped(const Command& command) {
  if (mode_ != MachineMode::EmergencyStop) return false;
  protocol_.sendError(command, "estop_active",
                      "Reset emergency stop before motion commands");
  return true;
}

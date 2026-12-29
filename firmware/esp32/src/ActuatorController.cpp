#include "ActuatorController.h"

#include "Config.h"

namespace {
constexpr uint8_t kStepperPins[4] = {
    Config::STEPPER_IN1_PIN,
    Config::STEPPER_IN2_PIN,
    Config::STEPPER_IN3_PIN,
    Config::STEPPER_IN4_PIN,
};

// Eight-step half-step sequence for a 28BYJ-48 driven by a ULN2003.
constexpr uint8_t kStepperPhases[8] = {
    0b0001, 0b0011, 0b0010, 0b0110,
    0b0100, 0b1100, 0b1000, 0b1001,
};
}  // namespace

void ActuatorController::begin() {
  const uint8_t outputPins[] = {
      Config::CONVEYOR_ENA_PIN, Config::CONVEYOR_IN1_PIN,
      Config::CONVEYOR_IN2_PIN, Config::BUZZER_PIN,
      Config::RED_LED_PIN,      Config::GREEN_LED_PIN,
      kStepperPins[0],          kStepperPins[1],
      kStepperPins[2],          kStepperPins[3],
  };
  for (uint8_t pin : outputPins) {
    pinMode(pin, OUTPUT);
    digitalWrite(pin, LOW);
  }
  stopConveyor();
  deenergizeStepper();
  setIndicators(false, false);
}

void ActuatorController::startConveyor() {
  const bool forward = Config::CONVEYOR_FORWARD_DIRECTION >= 0;
  digitalWrite(Config::CONVEYOR_IN1_PIN, forward ? HIGH : LOW);
  digitalWrite(Config::CONVEYOR_IN2_PIN, forward ? LOW : HIGH);
  digitalWrite(Config::CONVEYOR_ENA_PIN, HIGH);
  conveyorRunning_ = true;
}

void ActuatorController::stopConveyor() {
  digitalWrite(Config::CONVEYOR_ENA_PIN, LOW);
  digitalWrite(Config::CONVEYOR_IN1_PIN, LOW);
  digitalWrite(Config::CONVEYOR_IN2_PIN, LOW);
  conveyorRunning_ = false;
}

bool ActuatorController::conveyorRunning() const { return conveyorRunning_; }

bool ActuatorController::startCarouselMove(int32_t steps) {
  if (carouselAction_ != CarouselAction::Idle || steps == 0) {
    return false;
  }
  direction_ = steps > 0 ? 1 : -1;
  const int64_t magnitude = steps > 0 ? static_cast<int64_t>(steps)
                                     : -static_cast<int64_t>(steps);
  stepsRemaining_ = static_cast<uint32_t>(magnitude);
  carouselAction_ = CarouselAction::Move;
  lastStepAtUs_ = micros();
  return true;
}

bool ActuatorController::startCarouselHome(int8_t direction,
                                           uint32_t maxSteps,
                                           bool limitAlreadyActive) {
  if (carouselAction_ != CarouselAction::Idle ||
      (direction != -1 && direction != 1) || maxSteps == 0) {
    return false;
  }
  // Approach the switch from the same direction even if it starts pressed.
  homeDirection_ = direction;
  homeReleasing_ = limitAlreadyActive;
  direction_ = homeReleasing_ ? -direction : direction;
  homeStepsTaken_ = 0;
  homeMaxSteps_ = maxSteps;
  carouselPositionKnown_ = false;
  carouselAction_ = CarouselAction::Home;
  lastStepAtUs_ = micros();
  return true;
}

CarouselResult ActuatorController::updateCarousel(bool limitActive,
                                                  uint32_t nowUs) {
  if (carouselAction_ == CarouselAction::Idle) {
    return CarouselResult::None;
  }

  if (carouselAction_ == CarouselAction::Home && homeReleasing_ && !limitActive) {
    homeReleasing_ = false;
    direction_ = homeDirection_;
  }
  if (carouselAction_ == CarouselAction::Home && !homeReleasing_ && limitActive) {
    finishHome();
    return CarouselResult::HomeComplete;
  }

  if (static_cast<uint32_t>(nowUs - lastStepAtUs_) <
      Config::STEPPER_INTERVAL_US) {
    return CarouselResult::None;
  }
  lastStepAtUs_ = nowUs;
  phase_ = static_cast<uint8_t>((phase_ + (direction_ > 0 ? 1 : 7)) % 8);
  writeStepperPhase();

  if (carouselAction_ == CarouselAction::Move) {
    if (carouselPositionKnown_) {
      carouselPosition_ += direction_;
    }
    if (--stepsRemaining_ == 0) {
      carouselAction_ = CarouselAction::Idle;
      // Keep the final phase energized so the tracked position can be held.
      return CarouselResult::MoveComplete;
    }
    return CarouselResult::None;
  }

  ++homeStepsTaken_;
  if (homeStepsTaken_ >= homeMaxSteps_) {
    carouselAction_ = CarouselAction::Idle;
    carouselPositionKnown_ = false;
    deenergizeStepper();
    return CarouselResult::HomeTimeout;
  }
  return CarouselResult::None;
}

void ActuatorController::stopCarousel() {
  if (carouselAction_ != CarouselAction::Idle || stepperEnergized_) {
    // Once outputs are released, an unobserved movement may invalidate the count.
    carouselPositionKnown_ = false;
  }
  carouselAction_ = CarouselAction::Idle;
  stepsRemaining_ = 0;
  deenergizeStepper();
}

bool ActuatorController::carouselBusy() const {
  return carouselAction_ != CarouselAction::Idle;
}

bool ActuatorController::carouselHoming() const {
  return carouselAction_ == CarouselAction::Home;
}

int64_t ActuatorController::carouselPosition() const {
  return carouselPosition_;
}

bool ActuatorController::carouselPositionKnown() const {
  return carouselPositionKnown_;
}

bool ActuatorController::setServo(uint8_t servoNumber, int16_t angle) {
  if (angle < 0 || angle > 180 || (servoNumber != 1 && servoNumber != 2)) {
    return false;
  }
  if (servoNumber == 1) {
    if (!servo1Attached_) {
      servo1_.attach(Config::SERVO_1_PIN);
      servo1Attached_ = true;
    }
    servo1_.write(angle);
    servo1Angle_ = angle;
    return true;
  }

  if (!servo2Attached_) {
    servo2_.attach(Config::SERVO_2_PIN);
    servo2Attached_ = true;
  }
  servo2_.write(angle);
  servo2Angle_ = angle;
  return true;
}

int16_t ActuatorController::servoAngle(uint8_t servoNumber) const {
  if (servoNumber == 1) return servo1Angle_;
  if (servoNumber == 2) return servo2Angle_;
  return -1;
}

void ActuatorController::emergencyStop() {
  stopConveyor();
  stopCarousel();
  carouselPositionKnown_ = false;
  if (servo1Attached_) {
    servo1_.detach();
    servo1Attached_ = false;
  }
  if (servo2Attached_) {
    servo2_.detach();
    servo2Attached_ = false;
  }
}

void ActuatorController::setIndicators(bool ready, bool emergencyStop) {
  const uint8_t ledOff = Config::LED_ON_LEVEL == HIGH ? LOW : HIGH;
  const uint8_t buzzerOff = Config::BUZZER_ON_LEVEL == HIGH ? LOW : HIGH;
  digitalWrite(Config::GREEN_LED_PIN,
               ready ? Config::LED_ON_LEVEL : ledOff);
  digitalWrite(Config::RED_LED_PIN,
               emergencyStop ? Config::LED_ON_LEVEL : ledOff);
  digitalWrite(Config::BUZZER_PIN,
               emergencyStop ? Config::BUZZER_ON_LEVEL : buzzerOff);
}

void ActuatorController::writeStepperPhase() {
  const uint8_t pattern = kStepperPhases[phase_];
  for (uint8_t index = 0; index < 4; ++index) {
    digitalWrite(kStepperPins[index], (pattern & (1U << index)) ? HIGH : LOW);
  }
  stepperEnergized_ = true;
}

void ActuatorController::deenergizeStepper() {
  for (uint8_t pin : kStepperPins) {
    digitalWrite(pin, LOW);
  }
  stepperEnergized_ = false;
}

void ActuatorController::finishHome() {
  carouselAction_ = CarouselAction::Idle;
  stepsRemaining_ = 0;
  carouselPosition_ = 0;
  carouselPositionKnown_ = true;
  // Retain the last driven phase if homing moved the motor. If the switch
  // was already active, leave the existing output state unchanged.
}

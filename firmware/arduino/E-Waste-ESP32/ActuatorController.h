#pragma once

#include <Arduino.h>
#include <ESP32Servo.h>

#include "MachineTypes.h"

class ActuatorController {
 public:
  void begin();

  void startConveyor();
  void stopConveyor();
  bool conveyorRunning() const;

  bool startCarouselMove(int32_t steps);
  bool startCarouselHome(int8_t direction, uint32_t maxSteps,
                         bool limitAlreadyActive);
  CarouselResult updateCarousel(bool limitActive, uint32_t nowUs);
  void stopCarousel();
  bool carouselBusy() const;
  bool carouselHoming() const;
  int64_t carouselPosition() const;
  bool carouselPositionKnown() const;

  bool setServo(uint8_t servoNumber, int16_t angle);
  int16_t servoAngle(uint8_t servoNumber) const;
  void emergencyStop();
  void setIndicators(bool ready, bool emergencyStop);

 private:
  enum class CarouselAction : uint8_t { Idle, Move, Home };

  void writeStepperPhase();
  void deenergizeStepper();
  void finishHome();

  Servo servo1_;
  Servo servo2_;
  bool servo1Attached_ = false;
  bool servo2Attached_ = false;
  int16_t servo1Angle_ = -1;
  int16_t servo2Angle_ = -1;

  bool conveyorRunning_ = false;
  CarouselAction carouselAction_ = CarouselAction::Idle;
  int8_t direction_ = 1;
  uint8_t phase_ = 0;
  bool stepperEnergized_ = false;
  uint32_t stepsRemaining_ = 0;
  uint32_t homeStepsTaken_ = 0;
  uint32_t homeMaxSteps_ = 0;
  bool homeReleasing_ = false;
  int8_t homeDirection_ = 1;
  uint32_t lastStepAtUs_ = 0;
  int64_t carouselPosition_ = 0;
  bool carouselPositionKnown_ = false;
};

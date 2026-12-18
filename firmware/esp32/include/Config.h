#pragma once

#include <Arduino.h>

// GPIO assignments mirror the provisional mapping in docs/HARDWARE.md.
namespace Config {
constexpr uint8_t IR_SENSOR_1_PIN = 34;
constexpr uint8_t IR_SENSOR_2_PIN = 35;
constexpr uint8_t LIMIT_SWITCH_PIN = 27;

constexpr uint8_t CONVEYOR_ENA_PIN = 25;
constexpr uint8_t CONVEYOR_IN1_PIN = 16;
constexpr uint8_t CONVEYOR_IN2_PIN = 17;

constexpr uint8_t SERVO_1_PIN = 18;
constexpr uint8_t SERVO_2_PIN = 19;

constexpr uint8_t STEPPER_IN1_PIN = 13;
constexpr uint8_t STEPPER_IN2_PIN = 14;
constexpr uint8_t STEPPER_IN3_PIN = 26;
constexpr uint8_t STEPPER_IN4_PIN = 33;

constexpr uint8_t LCD_SDA_PIN = 21;
constexpr uint8_t LCD_SCL_PIN = 22;
constexpr uint8_t BUZZER_PIN = 23;
constexpr uint8_t RED_LED_PIN = 4;
constexpr uint8_t GREEN_LED_PIN = 5;

// docs/HARDWARE.md does not specify logic polarity or the LCD backpack
// address. These commissioning defaults must be checked against the actual
// modules and wiring before operation.
constexpr uint8_t SENSOR_ACTIVE_LEVEL = LOW;
constexpr uint8_t LIMIT_ACTIVE_LEVEL = LOW;
constexpr uint8_t LED_ON_LEVEL = HIGH;
constexpr uint8_t BUZZER_ON_LEVEL = HIGH;
constexpr uint8_t LCD_I2C_ADDRESS = 0x27;

constexpr uint32_t INPUT_DEBOUNCE_MS = 25;
constexpr uint32_t LCD_REFRESH_MS = 250;
constexpr uint32_t STEPPER_INTERVAL_US = 2000;
constexpr int32_t MAX_CAROUSEL_COMMAND_STEPS = 100000;
constexpr uint32_t MAX_CAROUSEL_HOME_STEPS = 100000;

// A positive conveyor direction is the firmware's default "forward".
// Change this if the assembled belt runs the opposite way.
constexpr int8_t CONVEYOR_FORWARD_DIRECTION = 1;
}  // namespace Config

#include <Arduino.h>
#include <Wire.h>
#include <ESP32Servo.h>
#include <AccelStepper.h>
#include <hd44780.h>
#include <hd44780ioClass/hd44780_I2Cexp.h>

// ---------------- PIN CONFIGURATION ----------------

// L298N conveyor motor
#define MOTOR_IN1 16
#define MOTOR_IN2 17
#define MOTOR_ENA 25

// IR sensors
#define IR_SENSOR_1 34
#define IR_SENSOR_2 35

// Carousel home limit switch
#define LIMIT_SWITCH 27

// Servos
#define SERVO_DIVERTER_PIN 18
#define SERVO_GATE_PIN 19

// ULN2003 stepper driver
#define STEP_IN1 13
#define STEP_IN2 14
#define STEP_IN3 26
#define STEP_IN4 33

// Other components
#define BUZZER_PIN 23
#define RED_LED 4
#define GREEN_LED 5

// ---------------- OBJECTS ----------------

Servo diverterServo;
Servo gateServo;

hd44780_I2Cexp lcd;

// AccelStepper HALF4WIRE sequence:
// IN1, IN3, IN2, IN4
AccelStepper carousel(
  AccelStepper::HALF4WIRE,
  STEP_IN1,
  STEP_IN3,
  STEP_IN2,
  STEP_IN4
);

// ---------------- SETTINGS ----------------

// Adjust these after mechanical testing.
const long STEPS_PER_REVOLUTION = 4096;
const float NUMBER_OF_BINS = 5.0;

const int IR_ACTIVE = LOW;
const int HOME_ACTIVE = LOW;

// Change to +1 if the carousel moves away from
// the home switch when it should approach it.
const int HOME_DIRECTION = -1;

// Servo positions: calibrate on your mechanism.
const int DIVERTER_HOME = 90;
const int DIVERTER_PUSH = 30;

const int GATE_CLOSED = 0;
const int GATE_OPEN = 90;

// Stepper settings
const float MAX_SPEED = 600;
const float ACCELERATION = 250;
const float HOMING_SPEED = 250;

// Timeouts
const unsigned long HOME_TIMEOUT = 15000;
const unsigned long MOVE_TIMEOUT = 30000;

// ---------------- SYSTEM STATE ----------------

bool systemReady = false;
bool waitingForSort = false;
bool conveyorRunning = false;

bool previousIR1 = false;
bool previousIR2 = false;

String serialCommand = "";

// ---------------- CONVEYOR ----------------

void conveyorOn() {
  digitalWrite(MOTOR_IN1, HIGH);
  digitalWrite(MOTOR_IN2, LOW);
  digitalWrite(MOTOR_ENA, HIGH);

  conveyorRunning = true;
}

void conveyorOff() {
  digitalWrite(MOTOR_ENA, LOW);
  digitalWrite(MOTOR_IN1, LOW);
  digitalWrite(MOTOR_IN2, LOW);

  conveyorRunning = false;
}

// ---------------- INDICATORS ----------------

void successSignal() {
  digitalWrite(GREEN_LED, HIGH);
  digitalWrite(RED_LED, LOW);

  tone(BUZZER_PIN, 1800, 200);
  delay(250);

  digitalWrite(GREEN_LED, LOW);
}

void errorSignal() {
  digitalWrite(RED_LED, HIGH);
  digitalWrite(GREEN_LED, LOW);

  tone(BUZZER_PIN, 500, 600);
  delay(650);

  digitalWrite(RED_LED, LOW);
}

// ---------------- LCD ----------------

void showMessage(String line1, String line2) {
  lcd.clear();

  lcd.setCursor(0, 0);
  lcd.print(line1);

  lcd.setCursor(0, 1);
  lcd.print(line2);
}

// ---------------- STEPPER HOMING ----------------

bool homeCarousel() {

  showMessage("Carousel Homing", "Please wait...");

  unsigned long startTime = millis();

  // If switch is already pressed, move away first.
  if (digitalRead(LIMIT_SWITCH) == HOME_ACTIVE) {

    carousel.setSpeed(-HOME_DIRECTION * HOMING_SPEED);

    while (digitalRead(LIMIT_SWITCH) == HOME_ACTIVE) {

      carousel.runSpeed();

      if (millis() - startTime > HOME_TIMEOUT) {
        carousel.disableOutputs();
        return false;
      }
    }
  }

  // Approach the home switch.
  startTime = millis();

  carousel.setSpeed(HOME_DIRECTION * HOMING_SPEED);

  while (digitalRead(LIMIT_SWITCH) != HOME_ACTIVE) {

    carousel.runSpeed();

    if (millis() - startTime > HOME_TIMEOUT) {
      carousel.disableOutputs();
      return false;
    }
  }

  // Basic switch debounce.
  delay(40);

  if (digitalRead(LIMIT_SWITCH) != HOME_ACTIVE) {
    carousel.disableOutputs();
    return false;
  }

  carousel.setCurrentPosition(0);
  carousel.disableOutputs();

  showMessage("Home Position", "Bin 1 Ready");

  delay(700);

  return true;
}

// ---------------- MOVE TO BIN ----------------

bool moveToBin(int binNumber) {

  if (binNumber < 0 || binNumber > 4) {
    return false;
  }

  if (!systemReady) {
    return false;
  }

  showMessage("Moving Carousel", "Selecting Bin...");

  // Calculate absolute target positions.
  long targetPosition = lround(
    binNumber * (STEPS_PER_REVOLUTION / NUMBER_OF_BINS)
  );

  carousel.enableOutputs();
  carousel.moveTo(targetPosition);

  unsigned long startTime = millis();

  while (carousel.distanceToGo() != 0) {

    carousel.run();

    if (millis() - startTime > MOVE_TIMEOUT) {
      carousel.disableOutputs();
      return false;
    }
  }

  carousel.disableOutputs();

  return true;
}

// ---------------- SORTING PROCESS ----------------

void sortWaste(int binNumber) {

  if (!systemReady || !waitingForSort) {
    Serial.println("ERROR: System not ready for sorting");
    return;
  }

  conveyorOff();

  showMessage("Sorting Waste", "Please wait...");

  // First align the correct bin under the opening.
  if (!moveToBin(binNumber)) {

    showMessage("Carousel Error", "Check Motor/Switch");
    errorSignal();

    systemReady = false;
    waitingForSort = true;

    return;
  }

  // Ensure gate begins closed.
  gateServo.write(GATE_CLOSED);
  diverterServo.write(DIVERTER_HOME);
  delay(300);

  // Move the object towards the drop opening.
  diverterServo.write(DIVERTER_PUSH);
  delay(500);

  // Open the release gate.
  gateServo.write(GATE_OPEN);
  delay(1000);

  // Close gate and return diverter.
  gateServo.write(GATE_CLOSED);
  delay(400);

  diverterServo.write(DIVERTER_HOME);
  delay(400);

  // Display selected bin.
  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print("Sorting Complete");

  lcd.setCursor(0, 1);
  lcd.print("Selected Bin: ");
  lcd.print(binNumber + 1);

  successSignal();

  Serial.print("EVENT:SORT_COMPLETE:");
  Serial.println(binNumber);

  waitingForSort = false;

  delay(1000);

  showMessage("System Ready", "Waiting for Waste");
}

// ---------------- SERIAL COMMANDS ----------------

void processCommand(String command) {

  command.trim();

  if (command.startsWith("SORT:")) {

    int binNumber = command.substring(5).toInt();

    if (binNumber >= 0 && binNumber <= 4) {
      sortWaste(binNumber);
    } else {
      Serial.println("ERROR: Invalid bin number");
    }
  }

  else if (command == "HOME") {

    conveyorOff();

    systemReady = homeCarousel();

    if (systemReady) {
      Serial.println("EVENT:HOME_COMPLETE");
      successSignal();
    } else {
      Serial.println("ERROR: HOMING_FAILED");
      errorSignal();
    }
  }

  else if (command == "BELT:ON") {

    if (systemReady && !waitingForSort) {
      conveyorOn();
      showMessage("Conveyor Running", "Scanning Waste");
    }
  }

  else if (command == "BELT:OFF") {

    conveyorOff();
    showMessage("Conveyor Stopped", "Manual Command");
  }

  else if (command == "STOP") {

    conveyorOff();
    diverterServo.write(DIVERTER_HOME);
    gateServo.write(GATE_CLOSED);

    waitingForSort = true;

    showMessage("SYSTEM STOPPED", "Check Machine");

    Serial.println("EVENT:SOFTWARE_STOP");
  }

  else {
    Serial.println("ERROR: Unknown Command");
  }
}

// ---------------- SETUP ----------------

void setup() {

  Serial.begin(115200);

  pinMode(MOTOR_IN1, OUTPUT);
  pinMode(MOTOR_IN2, OUTPUT);
  pinMode(MOTOR_ENA, OUTPUT);

  pinMode(IR_SENSOR_1, INPUT);
  pinMode(IR_SENSOR_2, INPUT);

  pinMode(LIMIT_SWITCH, INPUT_PULLUP);

  pinMode(BUZZER_PIN, OUTPUT);
  pinMode(RED_LED, OUTPUT);
  pinMode(GREEN_LED, OUTPUT);

  conveyorOff();

  digitalWrite(RED_LED, LOW);
  digitalWrite(GREEN_LED, LOW);

  // LCD
  Wire.begin(21, 22);

  int lcdStatus = lcd.begin(20, 4);

  if (lcdStatus) {
    Serial.println("ERROR: LCD initialization failed");
  } else {
    lcd.backlight();
    showMessage("E-WASTE INTELLIGENCE", "Starting System...");
  }

  // Servos
  diverterServo.setPeriodHertz(50);
  gateServo.setPeriodHertz(50);

  diverterServo.attach(SERVO_DIVERTER_PIN, 500, 2400);
  gateServo.attach(SERVO_GATE_PIN, 500, 2400);

  diverterServo.write(DIVERTER_HOME);
  gateServo.write(GATE_CLOSED);

  // Stepper
  carousel.setMaxSpeed(MAX_SPEED);
  carousel.setAcceleration(ACCELERATION);

  delay(1000);

  // Save initial sensor states.
  previousIR1 = (digitalRead(IR_SENSOR_1) == IR_ACTIVE);
  previousIR2 = (digitalRead(IR_SENSOR_2) == IR_ACTIVE);

  // Home carousel before enabling sorting.
  systemReady = homeCarousel();

  if (systemReady) {
    showMessage("System Ready", "Waiting for Waste");
    Serial.println("EVENT:SYSTEM_READY");
    successSignal();
  } else {
    showMessage("Homing Failed", "Check Carousel");
    Serial.println("ERROR:HOMING_FAILED");
    errorSignal();
  }
}

// ---------------- MAIN LOOP ----------------

void loop() {

  // Read serial commands.
  while (Serial.available()) {

    char incoming = Serial.read();

    if (incoming == '\n') {
      processCommand(serialCommand);
      serialCommand = "";
    }
    else if (incoming != '\r') {
      serialCommand += incoming;
    }
  }

  if (!systemReady || waitingForSort) {
    return;
  }

  bool ir1Detected = (digitalRead(IR_SENSOR_1) == IR_ACTIVE);
  bool ir2Detected = (digitalRead(IR_SENSOR_2) == IR_ACTIVE);

  // First sensor: object enters conveyor.
  if (ir1Detected && !previousIR1) {

    conveyorOn();

    showMessage("Waste Detected", "Moving to Camera");
    Serial.println("EVENT:OBJECT_ENTERED");
  }

  // Second sensor: object reaches camera station.
  if (ir2Detected && !previousIR2) {

    conveyorOff();

    waitingForSort = true;

    showMessage("Object at Camera", "AI Classification");

    Serial.println("EVENT:OBJECT_READY");
  }

  previousIR1 = ir1Detected;
  previousIR2 = ir2Detected;
}
#include <Arduino.h>

#include "MachineController.h"

namespace {
MachineController machine;
}

void setup() {
  Serial.begin(115200);
  machine.begin();
}

void loop() { machine.update(); }

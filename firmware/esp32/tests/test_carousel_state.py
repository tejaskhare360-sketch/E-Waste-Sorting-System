"""Exercise the real actuator state machine with simulated GPIO and time."""
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize('approved', [False, True])
def test_home_and_estop(tmp_path, approved):
    compiler = shutil.which('c++')
    if not compiler:
        pytest.skip('A host C++ compiler is required')
    config = (ROOT / 'include/Config.h').read_text().replace(
        'ALLOW_UNPOWERED_HOME_HOLD = false',
        f'ALLOW_UNPOWERED_HOME_HOLD = {str(approved).lower()}')
    (tmp_path / 'Config.h').write_text(config)
    (tmp_path / 'Arduino.h').write_text('''#pragma once
#include <cstdint>
#include <cstddef>
constexpr uint8_t LOW=0, HIGH=1, OUTPUT=1;
extern uint8_t levels[256];
extern uint32_t clockUs;
inline void pinMode(uint8_t, uint8_t) {}
inline void digitalWrite(uint8_t p, uint8_t v) { levels[p]=v; }
inline uint32_t micros() { return clockUs; }
''')
    (tmp_path / 'ESP32Servo.h').write_text('''#pragma once
class Servo { public: void attach(int) {} void write(int) {} void detach() {} };
''')
    (tmp_path / 'test.cpp').write_text('''#include <cassert>
#include <Arduino.h>
#include <ESP32Servo.h>
#define private public
#include "ActuatorController.h"
#undef private
#include "Config.h"
uint8_t levels[256] = {};
uint32_t clockUs = 0;
bool energized() { return levels[Config::STEPPER_IN1_PIN] || levels[Config::STEPPER_IN2_PIN] || levels[Config::STEPPER_IN3_PIN] || levels[Config::STEPPER_IN4_PIN]; }
int main() {
  ActuatorController a; a.begin();
  bool started = a.startCarouselHome(1, 10, true);
  assert(started == APPROVED);
  assert(energized() == APPROVED);
  assert(a.carouselPositionKnown() == APPROVED);
  if (APPROVED) {
    assert(a.startCarouselMove(2));
    clockUs += Config::STEPPER_INTERVAL_US; a.updateCarousel(false, clockUs);
    clockUs += Config::STEPPER_INTERVAL_US; assert(a.updateCarousel(false, clockUs)==CarouselResult::MoveComplete);
    assert(a.carouselPosition()==2 && energized());
  }
  a.emergencyStop(); assert(!energized() && !a.carouselPositionKnown());
  // Even an idle, unpowered controller with a known position must invalidate it.
  a.carouselPositionKnown_ = true;
  a.emergencyStop(); assert(!a.carouselPositionKnown());
}
''')
    executable = tmp_path / 'test'
    subprocess.run([compiler, '-std=c++11', f'-DAPPROVED={int(approved)}',
                    '-I', str(tmp_path), '-I', str(ROOT / 'include'),
                    str(ROOT / 'src/ActuatorController.cpp'), str(tmp_path / 'test.cpp'),
                    '-o', str(executable)], check=True)
    subprocess.run([str(executable)], check=True)

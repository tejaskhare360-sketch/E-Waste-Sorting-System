from pathlib import Path
import shutil
import subprocess
import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_capture_save_reload(tmp_path):
    compiler = shutil.which('c++')
    if not compiler:
        pytest.skip('Host C++ compiler required')
    (tmp_path / 'Arduino.h').write_text('#pragma once\n#include <cstdint>\nconstexpr uint8_t LOW=0,HIGH=1;\n')
    (tmp_path / 'Preferences.h').write_text('''#pragma once
#include <cstring>
#include <cstdint>
inline unsigned char storage[128] = {};
inline size_t length = 0;
class Preferences { public:
 bool begin(const char*, bool) { return true; } void end() {}
 size_t getBytesLength(const char*) { return length; }
 size_t getBytes(const char*, void* p, size_t n) { if(n!=length) return 0; memcpy(p,storage,n); return n; }
 size_t putBytes(const char*, const void* p, size_t n) { memcpy(storage,p,n); length=n; return n; }
};
''')
    (tmp_path / 'test.cpp').write_text('''#include <cassert>
#include "CarouselCalibration.h"
int main() {
 CarouselCalibration c; c.begin(); assert(!c.calibrated()); c.start();
 assert(c.capture(0,0)); assert(!c.capture(1,0)); assert(!c.save());
 for(int i=1;i<6;i++) assert(c.capture(i,i*10));
 assert(c.save() && c.calibrated());
 CarouselCalibration d; d.begin(); assert(d.calibrated() && d.position(5)==50);
}
''')
    subprocess.run([compiler, '-std=c++17', '-I', str(tmp_path), '-I', str(ROOT/'include'), str(tmp_path/'test.cpp'), '-o', str(tmp_path/'test')], check=True)
    subprocess.run([str(tmp_path/'test')], check=True)

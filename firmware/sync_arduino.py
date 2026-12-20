"""Copy the PlatformIO source into the Arduino sketch, or check the copy."""

import argparse
from pathlib import Path
import shutil


FIRMWARE = Path(__file__).resolve().parent
MASTER = FIRMWARE / "esp32"
SKETCH = FIRMWARE / "arduino" / "E-Waste-ESP32"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="report differences without writing")
    args = parser.parse_args()
    sources = {p.name: p for p in (MASTER / "include").glob("*.h")}
    sources.update({p.name: p for p in (MASTER / "src").glob("*.cpp") if p.name != "main.cpp"})
    sources["E-Waste-ESP32.ino"] = MASTER / "src" / "main.cpp"
    unexpected = [p for p in SKETCH.iterdir() if p.suffix in {".h", ".cpp", ".ino"} and p.name not in sources]
    if unexpected:
        print("Unexpected sketch source files:", ", ".join(p.name for p in unexpected))
        return 1
    different = [name for name, source in sources.items()
                 if not (SKETCH / name).is_file() or (SKETCH / name).read_bytes() != source.read_bytes()]
    if args.check:
        if different:
            print("Out of sync:", ", ".join(different))
            return 1
        print(f"Arduino sketch matches {len(sources)} master source files.")
        return 0
    for name in different:
        shutil.copyfile(sources[name], SKETCH / name)
    print(f"Synchronized {len(different)} files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

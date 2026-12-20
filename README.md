# E-Waste Sorting System

An AI-powered automated e-waste sorting and recycling system.

## Categories

1. PCBs
2. Wires
3. Cells and Batteries
4. Plastic Scrap
5. Scrap Metals
6. Others

The list defines logical bin indexes 0 through 5 in the same order. The model
still trains on the first five categories. Others is the low-confidence review
fallback and is not sellable inventory. Physical carousel offsets must be
measured before bin selection can be used. See the
[firmware notes](firmware/esp32/README.md).

## System Workflow

1. Object detection using IR sensors.
2. Automated conveyor movement.
3. Image capture using an Android IP Webcam.
4. AI-based waste classification.
5. Automated carousel positioning.
6. Servo-controlled sorting.
7. LCD status display.
8. Database inventory management.
9. Web-based marketplace.

## Technology Stack

- ESP32
- Python
- OpenCV
- TensorFlow/Keras
- FastAPI
- PostgreSQL
- React

## Project Structure

- `firmware/` - ESP32 firmware
- `edge/` - Camera, AI and machine control
- `backend/` - API and database
- `frontend/` - Web marketplace
- `models/` - AI models
- `docs/` - Documentation

# Hardware Configuration

## Controller
- ESP32 DevKit V1 (30-pin)

## Conveyor
- 12V 60RPM geared DC motor
- L298N motor driver

## Carousel
- 28BYJ-48 stepper motor
- ULN2003 driver
- Micro limit switch

## Sorting Mechanism
- 2 × SG90 servo motors

## Sensors
- 2 × IR obstacle sensors

## Camera
- Android phone
- IP Webcam over Wi-Fi

## Display
- 20×4 I2C LCD

## Power
- 12V adapter
- LM2596 buck converter (12V to 5V)

## Provisional ESP32 Pin Mapping

| Component | GPIO |
|---|---:|
| IR Sensor 1 | 34 |
| IR Sensor 2 | 35 |
| Limit Switch | 27 |
| L298N ENA | 25 |
| L298N IN1 | 16 |
| L298N IN2 | 17 |
| Servo 1 | 18 |
| Servo 2 | 19 |
| ULN2003 IN1 | 13 |
| ULN2003 IN2 | 14 |
| ULN2003 IN3 | 26 |
| ULN2003 IN4 | 33 |
| LCD SDA | 21 |
| LCD SCL | 22 |
| Buzzer | 23 |
| Red LED | 4 |
| Green LED | 5 |

**Note:** Pin assignments are provisional and must be verified against the actual wiring.
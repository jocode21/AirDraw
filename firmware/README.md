# AirDraw Glove Firmware

Arduino sketch for the ESP32 DevKit V1 glove. It is a skeleton, not a
finished product: it reads the sensor and buttons and sends the JSON
packet the desktop app expects. Tune thresholds and calibration after
your first real tests — do not present untested values as results.

## Setup

1. Install Arduino IDE (or PlatformIO) and the ESP32 board package.
2. Board: ESP32 Dev Module (or your exact DevKit V1 entry), USB port.
3. Library Manager: install Adafruit Unified Sensor + Adafruit BNO055.
   BLE comes with the ESP32 board package.
4. Open `AirDraw_Glove.ino`, check the pins at the top match your wiring,
   then upload.

## Wiring (must match airdraw/hardware.py)

| Part | Connection |
|---|---|
| BNO055 | SDA GPIO21, SCL GPIO22, 3.3 V, GND, ADR to GND (address 0x28) |
| Click | GPIO13, active-low (INPUT_PULLUP) |
| Mode | GPIO14, active-low |
| Next | GPIO27, active-low |
| Pause | GPIO26, active-low |
| Battery ADC (optional) | GPIO34 via 100k/100k divider from BAT+ |

## Test order (do not skip)

1. **USB Serial first.** Open Serial Monitor at 115200. You should see
   one JSON line every 50 ms, e.g.
   `{"roll": 12.30, "pitch": -4.00, "yaw": 90.00, "ax": 0.100, ...}`
   Tilt the sensor: roll/pitch must move. Press a button: its `btn`
   entry must become 1.
2. **Desktop Serial.** In the app, Device page → Serial → your port
   (Windows: COM3 etc., Linux: /dev/ttyUSB0) → Connect hardware.
   The hand feed, roll/pitch/yaw, and button dots must follow the glove.
3. **BLE second.** Only after step 2 passes: Device page → BLE →
   Connect hardware. The glove advertises as `AirDraw`. If it is not
   found, check power, range, and that no other device is already
   connected to it (BLE allows one central at a time).
4. **Battery last.** Only after the 100k/100k divider is fitted, set
   `ENABLE_BATTERY` to 1 in the sketch and re-upload. Before that, the
   packet omits `batt_mv` on purpose and the app shows “not measured”.

## Notes and limits

- BNO055 Euler axes: this sketch maps x=yaw, y=roll, z=pitch. If your
  hand feed moves on the wrong axis, swap the mapping in the sketch and
  re-test. Do not patch the desktop app to compensate.
- Mode starts at Drawing (index 1, the desktop default). Pressing Mode
  cycles Cursor → Drawing → Presentation → Media → Shortcuts.
- BLE notify sends packets without a trailing newline; the desktop BLE
  receiver buffers and also accepts a complete single notification.
- Single-cell 3.7 V only, protected TP4056 only. Never a 7 V pack with a
  standard TP4056, never raw battery to the 3.3 V pin, never wear while
  charging. Start on USB power, validate the battery circuit separately.
- This firmware does not yet move the Windows cursor or send keys.
  That is the desktop OS-injection step, separate from this receiver.

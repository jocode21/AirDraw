# AirDraw

A wearable glove that controls a Windows computer by hand movement — cursor, drawing, slides, media and shortcuts, without touching a mouse.

**How it works:** hand movement → BNO055 sensor → ESP32 → Bluetooth → Windows computer.

This repo has both halves of the project:

- **Desktop app** (Python + PySide6) — shows the live hand feed, receives the glove data, and can control the real Windows cursor and keys.
- **Glove firmware** (`firmware/AirDraw_Glove.ino`) — Arduino sketch for the ESP32 in the glove.

## Hardware

| Part | Notes |
|---|---|
| ESP32 DevKit V1 | Main controller, built-in Bluetooth, sits at the wrist |
| BNO055 9-axis IMU | On the back of the hand. Works out hand direction inside the chip |
| Tactile push buttons | Click + Mode wired now; Next + Pause reserved |
| Single-cell 3.7 V battery | Li-ion / Li-Po, portable power for the glove |
| TP4056 module (with protection) | Charges the battery safely |
| Glove, perfboard, wires, switch, pouch, enclosure, Velcro straps | Holds everything on the hand |

### Wiring (keep these pins the same in firmware and app)

| Part | Connection |
|---|---|
| BNO055 | SDA → GPIO 21, SCL → GPIO 22, 3.3 V, GND, ADD → GND (address 0x28) |
| Click button | GPIO 13, active-low (`INPUT_PULLUP`) |
| Mode button | GPIO 14, active-low |
| Next button (reserved) | GPIO 27, active-low |
| Pause button (reserved) | GPIO 26, active-low |
| Battery reading (optional) | GPIO 34 via 100k/100k divider from BAT+ |

**Safety:** single 3.7 V cell only — never a 7 V pack with a TP4056. Never connect the raw battery straight to the ESP32 3.3 V pin. Do not wear the glove while charging. Test on USB power first.

## Modes and gestures

Five modes, changed with the Mode button: **Cursor, Drawing, Presentation, Media, Shortcuts.**

- Tilt the hand left/right past ±25° → previous / next (slides, media)
- Click button tap → click / play-pause / Enter (depends on mode)
- Hold Click and move → draw
- Pause → freeze the cursor

Gesture rules are simple thresholds, no ML. Tilt must be held ~0.3 s so one tilt fires once. These are starting values — tune them with the real glove.

## Run the desktop app

**Windows:** install Python 3.11+ from python.org (tick **Add Python to PATH**), then double-click `run_windows.bat`. First run installs PySide6, then opens AirDraw.

**Linux / macOS:**

```bash
python3 -m pip install -r requirements.txt
python3 main.py
```

**Build a Windows .exe:** on a Windows PC, double-click `build_windows.bat`. It creates `dist\AirDraw.exe`.

The app opens in **simulation mode** — fake hand data, so you can see every page without the glove. Simulation never moves your real cursor.

## Connect the real glove

1. Flash the firmware first — see [`firmware/README.md`](firmware/README.md).
2. For hardware support in the app, install the extra packages:
   ```bash
   pip install -r requirements-hardware.txt
   ```
3. In the app, open the **Device** page, pick Serial (USB cable) or BLE (Bluetooth), and click **Connect hardware**. Test with the USB cable first, Bluetooth second.
4. To control the real Windows cursor, tick **"Control the real Windows cursor"** on the Cursor page. It is off by default and only works with a real glove connected.

### Data format (glove → app)

One JSON line per sample, about 20 times a second, same format over USB Serial and Bluetooth (BLE UART, device name `AirDraw`):

```json
{"roll": 12.3, "pitch": -4.0, "yaw": 90.0, "ax": 0.10, "ay": 0.00, "az": 1.00, "gx": 0.0, "gy": 0.0, "gz": 0.0, "btn": [1, 0, 0, 0], "batt_mv": 3900}
```

`btn` order is Click / Mode / Next / Pause, 1 = pressed. `batt_mv` is only sent if the optional battery divider is fitted — without it, the app shows battery as "not measured" instead of guessing.

## Repo layout

```text
main.py                     App entry point
airdraw/
  hardware.py               The hardware contract: pins, packet format, thresholds
  receiver.py               Reads glove data over USB Serial / Bluetooth
  os_control.py             Real Windows cursor / click / keys (opt-in)
  gesture_processor.py      Tilt + button → action rules
  simulator.py              Fake hand data for simulation mode
  main_window.py            The 10 app pages
  ...                       Cursor, drawing, presentation, battery, theme, widgets
firmware/
  AirDraw_Glove.ino         ESP32 glove firmware (Arduino)
  README.md                 How to flash and test the glove
requirements.txt            App packages (PySide6)
requirements-hardware.txt   Extra packages for the real glove (pyserial, bleak)
run_windows.bat             Run the app on Windows
build_windows.bat           Build AirDraw.exe on Windows
run_linux.sh                Run the app on Linux
```

## Status (honest)

- Desktop app + firmware are written. The firmware still needs its first compile/upload in Arduino IDE and bench testing with the real parts: sensor → buttons → gestures → USB → Bluetooth → battery → glove.
- Bluetooth range of 10 m is the target, not measured yet. No accuracy or battery-life numbers yet.
- Still to do in the app: a Media page, real BNO055 calibration display, and real device name/MAC on the Device page in hardware mode.

## Work on it (fork)

1. Click **Fork** at the top of this repo.
2. Clone your fork, make your change on a new branch.
3. Open a pull request back here with a short note on what you changed and how you tested it.

Please keep the wiring pins and the JSON packet format as they are — firmware, app and report all depend on them. If you must change them, say so clearly in the pull request.

## Licence

MIT — see [LICENSE](LICENSE). Use it, fork it, build on it.

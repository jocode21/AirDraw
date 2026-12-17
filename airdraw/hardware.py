"""Hardware contract for AirDraw Pro v2 — no Qt, no PySide dependency.

This is the *only* place the desktop app needs to change when the real
glove arrives. The ESP32 firmware should send one JSON line per sample
over BLE UART or USB Serial (the parser is identical for both):

    {"roll": 12.3, "pitch": -4.0, "yaw": 90.0,
     "ax": 0.10, "ay": 0.00, "az": 1.00,
     "gx": 0.0, "gy": 0.0, "gz": 0.0,
     "btn": [1, 0, 0, 0], "batt_mv": 3900}

* ``roll/pitch/yaw`` — degrees from the BNO055 (NDOF fusion, Euler).
* ``ax/ay/az`` — acceleration in g. ``gx/gy/gz`` — gyro in deg/s.
* ``btn`` — in BUTTONS order, 1 = pressed. Buttons are active-low on
  the ESP32 (INPUT_PULLUP), so firmware must invert the raw pin read.
* ``batt_mv`` — OPTIONAL. Only present if the ADC divider (see README)
  is fitted. If absent, battery percent is *unknown*, never invented.
* ``mode`` — OPTIONAL firmware mode index (0..4, MODES order). If
  absent, the desktop keeps its current mode.

Locked hardware (see README / project brief):
  ESP32 DevKit V1 + BNO055 (I2C) + 2-4 tactile buttons, NO flex sensors.
  BNO055: SDA GPIO21, SCL GPIO22, 3.3 V, GND, address 0x28 (ADR=GND).
  Buttons (active-low, INPUT_PULLUP):
    Click GPIO13, Mode GPIO14, Next GPIO27, Pause GPIO26.
  If only 2 buttons are wired, wire Click + Mode and send 0 for the rest.
  Battery ADC (optional): GPIO34 via a 100k/100k divider from BAT+.
  NEVER connect raw battery voltage to the ESP32 3.3 V pin, and never
  connect a 7 V pack to a standard TP4056 (single cell only, 3.7 V).
"""

from __future__ import annotations

BUTTONS = ("Click", "Mode", "Next", "Pause")
MODES = ("Cursor", "Drawing", "Presentation", "Media", "Shortcuts")

PINS = {
    "BNO055_SDA": 21,
    "BNO055_SCL": 22,
    "BTN_Click": 13,
    "BTN_Mode": 14,
    "BTN_Next": 27,
    "BTN_Pause": 26,
    "BAT_ADC": 34,  # optional, via 100k/100k divider
}

# IMU gesture thresholds (rule-based, no ML). Tune after real tests;
# these are starting values, not measured results.
TILT_DEGREES = 25.0


def clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def battery_percent_from_mv(millivolts: float | None) -> float | None:
    """Rough single-cell estimate only (3.30 V = 0 %, 4.20 V = 100 %).

    A Li-ion discharge curve is not linear, so this is an estimate for
    display, not a fuel-gauge reading. Returns None if no reading.
    """
    if millivolts is None:
        return None
    return round(clamp((millivolts - 3300) / (4200 - 3300) * 100, 0, 100), 1)


def parse_packet(data) -> dict:
    """Validate one firmware packet and return snapshot-ready fields.

    Accepts a dict or a JSON string/bytes. Raises ValueError on bad
    input instead of inventing values. Unknown keys are ignored so
    firmware can add fields later without breaking this app.
    """
    import json

    if isinstance(data, (str, bytes)):
        try:
            data = json.loads(data)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"not a valid AirDraw JSON packet: {data!r}") from exc
    if not isinstance(data, dict):
        raise ValueError("AirDraw packet must be a JSON object")

    out: dict = {}
    for key in ("roll", "pitch", "yaw", "ax", "ay", "az", "gx", "gy", "gz"):
        if key in data:
            out[key] = float(data[key])
    # Map ax/ay/az/gx/gy/gz onto the snapshot's accel_*/gyro_* names.
    for short, full in (("ax", "accel_x"), ("ay", "accel_y"), ("az", "accel_z"),
                        ("gx", "gyro_x"), ("gy", "gyro_y"), ("gz", "gyro_z")):
        if short in out:
            out[full] = out.pop(short)
    if "btn" in data:
        raw = data["btn"]
        if not isinstance(raw, (list, tuple)) or len(raw) != 4:
            raise ValueError("btn must be a list of 4 values in Click/Mode/Next/Pause order")
        out["buttons"] = {name: 1 if int(v) else 0 for name, v in zip(BUTTONS, raw)}
    if "batt_mv" in data and data["batt_mv"] is not None:
        out["battery_voltage"] = float(data["batt_mv"]) / 1000.0
        out["battery_percent"] = battery_percent_from_mv(float(data["batt_mv"]))
    if "mode" in data and data["mode"] is not None:
        idx = int(data["mode"])
        if 0 <= idx < len(MODES):
            out["mode"] = MODES[idx]
    return out


def detect_action(roll: float, pitch: float, buttons: dict) -> str | None:
    """Rule-based IMU + button gesture, using only locked hardware.

    Returns an action label or None. No finger data is used anywhere:
    there are no flex sensors in this project. Tilt actions should be
    debounced / held (e.g. 0.3 s) in firmware or in the caller before
    they fire, to avoid accidental triggers from normal hand movement.
    """
    if buttons.get("Pause"):
        return "Pause cursor"
    if buttons.get("Mode"):
        return "Cycle mode"
    if buttons.get("Click") and abs(roll) < TILT_DEGREES and abs(pitch) < TILT_DEGREES:
        # Click alone; Click + movement is Draw, handled by the caller
        # (drawing_controller.active + cursor motion), not here.
        return "Click / Play-Pause"
    if roll > TILT_DEGREES:
        return "Next slide / Next track"
    if roll < -TILT_DEGREES:
        return "Previous slide / Previous track"
    return None

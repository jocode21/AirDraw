"""IMU + button gestures for the locked AirDraw glove (no flex sensors)."""

from __future__ import annotations

from .hardware import detect_action


class GestureProcessor:
    """Owns gesture-to-action mappings independently of the interface.

    Triggers use only what the glove actually has: BNO055 orientation
    and 2-4 tactile buttons. See hardware.py for thresholds and pins.
    """

    def __init__(self) -> None:
        self.mappings: list[dict[str, str]] = [
            {"gesture": "Tilt right", "trigger": "Roll > +25° (held)", "action": "Next slide / Next track"},
            {"gesture": "Tilt left", "trigger": "Roll < -25° (held)", "action": "Previous slide / Previous track"},
            {"gesture": "Click tap", "trigger": "Click button, hand steady", "action": "Click / Play-Pause"},
            {"gesture": "Click + move", "trigger": "Hold Click while moving hand", "action": "Draw"},
            {"gesture": "Mode button", "trigger": "Mode button press", "action": "Cycle mode"},
            {"gesture": "Pause button", "trigger": "Pause button press", "action": "Pause cursor"},
            {"gesture": "Next button", "trigger": "Next button press", "action": "Next slide / Next track"},
        ]

    def set_action(self, index: int, action: str) -> None:
        if 0 <= index < len(self.mappings):
            self.mappings[index]["action"] = action

    def detect(self, roll: float, pitch: float, buttons: dict) -> str | None:
        """Current IMU + button action, or None if no gesture is active."""
        return detect_action(roll, pitch, buttons)

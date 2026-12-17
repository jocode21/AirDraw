from __future__ import annotations

from dataclasses import dataclass

from .utils import clamp


@dataclass
class CursorSettings:
    sensitivity: int = 62
    speed: int = 54
    acceleration: int = 38
    dead_zone: int = 4
    smoothing: int = 42
    invert_x: bool = False
    invert_y: bool = False


class CursorController:
    def __init__(self) -> None:
        self.settings = CursorSettings()
        self._last: tuple[float, float] | None = None

    def reset(self) -> None:
        self._last = None

    def position(self, roll: float, pitch: float, width: int, height: int) -> tuple[int, int]:
        settings = self.settings
        x_sign = -1 if settings.invert_x else 1
        y_sign = -1 if settings.invert_y else 1
        dead = settings.dead_zone / 20
        x_value = 0 if abs(roll) < dead else roll
        y_value = 0 if abs(pitch) < dead else pitch
        # Acceleration: larger hand angles move proportionally faster.
        magnitude = (abs(x_value) + abs(y_value)) / 2
        accel_boost = 1 + (settings.acceleration / 100) * (magnitude / 30)
        scale = settings.sensitivity / 100 * settings.speed / 55 * accel_boost
        tx = width / 2 + x_sign * x_value * scale * 15
        ty = height / 2 + y_sign * y_value * scale * 15
        tx = clamp(tx, 12, width - 12)
        ty = clamp(ty, 12, height - 12)
        # Smoothing: higher = slower, steadier response (was previously
        # shown in the UI but ignored by this calculation).
        if self._last is None:
            self._last = (tx, ty)
        else:
            alpha = 1 - (settings.smoothing / 100) * 0.7
            self._last = (self._last[0] + (tx - self._last[0]) * alpha,
                          self._last[1] + (ty - self._last[1]) * alpha)
        return int(self._last[0]), int(self._last[1])

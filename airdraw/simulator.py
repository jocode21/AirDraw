from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass, field

from PySide6.QtCore import QObject, QTimer, Signal


@dataclass
class SensorSnapshot:
    roll: float = 0.0
    pitch: float = 0.0
    yaw: float = 0.0
    accel_x: float = 0.02
    accel_y: float = -0.03
    accel_z: float = 1.0
    gyro_x: float = 0.0
    gyro_y: float = 0.0
    gyro_z: float = 0.0
    # NO flex sensors in this project: buttons only (see hardware.py).
    # Order is Click / Mode / Next / Pause; 1 = pressed.
    buttons: dict[str, int] = field(default_factory=lambda: {
        "Click": 0, "Mode": 0, "Next": 0, "Pause": 0
    })
    battery_percent: float = 85.0
    battery_voltage: float = 3.91
    # Health is NOT measured by a TP4056 and is not invented here.
    battery_health: float | None = None
    rssi: int = -46
    quality: int = 92
    connected: bool = True
    device_name: str = "AirDraw Alpha-1"
    mac_address: str = "00:1A:7D:DA:71:13"
    firmware: str = "v2.4.1"
    tool: str = "Pencil"
    mode: str = "Drawing"
    runtime: str = "4h 12m"


class SensorSimulator(QObject):
    """Simulation-only data source; a BLE manager can implement the same signals."""

    updated = Signal(object)
    activity = Signal(str, str, float)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.snapshot = SensorSnapshot()
        self._started = time.monotonic()
        self._phase = 0.0
        self._prev_mode_pressed = False
        self.hardware_mode = False
        self.timer = QTimer(self)
        self.timer.setInterval(50)
        self.timer.timeout.connect(self.tick)
        self.timer.start()
        self.log("Simulation started", "cyan")
        self.log("Connected to AirDraw Alpha-1", "green")

    def log(self, message: str, level: str = "cyan") -> None:
        self.activity.emit(message, level, time.time())

    def set_button(self, button: str, pressed: bool) -> None:
        """Manual button press from the Gestures page (demo / test).

        Mode is edge-triggered: one press cycles the mode once.
        In hardware mode the same field is filled by hardware.parse_packet.
        """
        if button not in self.snapshot.buttons:
            return
        self.snapshot.buttons[button] = 1 if pressed else 0
        if button == "Mode" and pressed and not self._prev_mode_pressed:
            modes = ("Cursor", "Drawing", "Presentation", "Media", "Shortcuts")
            cur = modes.index(self.snapshot.mode) if self.snapshot.mode in modes else 0
            self.set_mode(modes[(cur + 1) % len(modes)])
        self._prev_mode_pressed = bool(pressed) if button == "Mode" else self._prev_mode_pressed
        self.updated.emit(self.snapshot)

    def update_from_packet(self, packet) -> None:
        """Apply one real ESP32 packet (see hardware.parse_packet).

        This is the connect-later hook: replace the simulator's tick
        source with a BLE/Serial reader that calls this, and the whole
        UI — hand feed, cursor preview, drawing, battery — follows
        without any other UI change.
        """
        from .hardware import parse_packet
        fields = parse_packet(packet)
        if not self.hardware_mode:
            # A real packet must not be overwritten by the next 50 ms
            # simulator tick. Switch the data source, once, to hardware.
            self.hardware_mode = True
            self.timer.stop()
            self.log("Hardware data source active · simulator paused", "green")
        for key, value in fields.items():
            setattr(self.snapshot, key, value)
        self.updated.emit(self.snapshot)

    def use_simulation(self) -> None:
        """Return to simulation mode (demo / testing only)."""
        self.hardware_mode = False
        self.timer.start()

    def set_tool(self, tool: str) -> None:
        self.snapshot.tool = tool
        self.log(f"{tool} selected", "cyan")
        self.updated.emit(self.snapshot)

    def set_mode(self, mode: str) -> None:
        self.snapshot.mode = mode
        self.log(f"{mode} mode enabled", "green")
        self.updated.emit(self.snapshot)

    def reconnect(self) -> None:
        self.snapshot.connected = False
        self.snapshot.quality = 0
        self.log("Searching for AirDraw device…", "amber")
        self.updated.emit(self.snapshot)
        QTimer.singleShot(1600, self._finish_reconnect)

    def _finish_reconnect(self) -> None:
        self.snapshot.connected = True
        self.snapshot.quality = random.randint(88, 98)
        self.snapshot.rssi = random.randint(-55, -38)
        self.log("Connected to AirDraw Alpha-1", "green")
        self.updated.emit(self.snapshot)

    def tick(self) -> None:
        self._phase += 0.025
        t = self._phase
        s = self.snapshot
        # Smooth, low-amplitude movement plus sensor-like noise.
        s.roll = 9 * math.sin(t * 0.73) + random.uniform(-0.25, 0.25)
        s.pitch = 7 * math.sin(t * 0.49 + 1.2) + random.uniform(-0.22, 0.22)
        s.yaw = (12 * math.sin(t * 0.31 + 2.0) + random.uniform(-0.3, 0.3)) % 360
        s.accel_x = 0.22 * math.sin(t * 1.8) + random.uniform(-0.025, 0.025)
        s.accel_y = 0.18 * math.cos(t * 1.4) + random.uniform(-0.025, 0.025)
        s.accel_z = 1.0 + 0.08 * math.sin(t * 0.9) + random.uniform(-0.02, 0.02)
        s.gyro_x = 18 * math.sin(t * 1.2) + random.uniform(-1.5, 1.5)
        s.gyro_y = 14 * math.cos(t * 1.0) + random.uniform(-1.5, 1.5)
        s.gyro_z = 11 * math.sin(t * 0.7 + 1) + random.uniform(-1.2, 1.2)
        # No finger data: hand pose comes from roll/pitch/yaw + buttons.
        # A gradual discharge keeps the fake battery believable in a long demo.
        s.battery_percent = max(5.0, 85 - (time.monotonic() - self._started) / 18000)
        s.battery_voltage = 3.35 + s.battery_percent / 100 * 0.75
        s.quality = max(80, min(99, int(91 + 5 * math.sin(t * 0.16))))
        s.rssi = -100 + round(s.quality * 0.62)
        self.updated.emit(s)

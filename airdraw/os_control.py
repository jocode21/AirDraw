"""Windows OS control for AirDraw Pro — cursor + keyboard, opt-in only.

Windows-only, zero extra dependencies (ctypes + Win32). On any other
platform every method is a safe no-op that returns False, so the app
can be developed and tested on Linux/macOS without moving a cursor.

Safety rules (enforced by main_window, not just documented here):
  * OFF by default. The user must tick "Control the real Windows cursor"
    on the Cursor page.
  * The caller must also require a real hardware connection
    (simulator.hardware_mode). Simulation must NEVER move the real
    cursor — simulated sine waves would hijack the desktop.
  * Pause freezes OS movement too (main_window skips the call).
  * Every Win32 call is wrapped so a failure never crashes the app.

For tests, pass backend="fake": calls are recorded in ``events`` and
nothing touches the OS. That is how the offscreen tests verify the
gesture wiring on Linux.

Keys sent (gesture -> Windows):
  Presentation: Next = Right arrow, Previous = Left arrow
  Media:        Play/Pause = VK_MEDIA_PLAY_PAUSE, Next = VK_MEDIA_NEXT_TRACK,
                Previous = VK_MEDIA_PREV_TRACK
  Shortcuts:    Next = Right, Previous = Left, Click = Enter (Pause only freezes)
  Cursor/Drawing: Click = left mouse click; Drawing hold = mouse down/up
                  so Paint actually draws while the hand moves.
"""

from __future__ import annotations

import sys

# Virtual-key codes (Win32).
VK_LEFT = 0x25
VK_RIGHT = 0x27
VK_RETURN = 0x0D
VK_ESCAPE = 0x1B
VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PLAY_PAUSE = 0xB3
VK_MEDIA_PREV_TRACK = 0xB1

MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
KEYEVENTF_KEYUP = 0x0002

KEYS = {
    "next": VK_RIGHT,
    "previous": VK_LEFT,
    "enter": VK_RETURN,
    "escape": VK_ESCAPE,
    "play_pause": VK_MEDIA_PLAY_PAUSE,
    "next_track": VK_MEDIA_NEXT_TRACK,
    "prev_track": VK_MEDIA_PREV_TRACK,
}


def is_windows() -> bool:
    return sys.platform == "win32"


class OsController:
    """Thin, fail-safe wrapper around Win32 cursor/keyboard input."""

    def __init__(self, backend: str | None = None) -> None:
        # backend: "win32" (auto on Windows), "fake" (tests), "none".
        if backend is None:
            backend = "win32" if is_windows() else "none"
        self.backend = backend
        self.enabled = False  # user opt-in, set by main_window
        self.events: list[tuple] = []  # fake backend record, for tests
        self._user32 = None
        if backend == "win32":
            try:
                import ctypes

                self._user32 = ctypes.windll.user32
            except Exception:
                self.backend = "none"

    @property
    def active(self) -> bool:
        """True only when the user opted in AND a real backend exists."""
        return self.enabled and self.backend in ("win32", "fake")

    def screen_size(self) -> tuple[int, int]:
        if self.backend == "win32" and self._user32 is not None:
            try:
                return int(self._user32.GetSystemMetrics(0)), int(self._user32.GetSystemMetrics(1))
            except Exception:
                pass
        return 1920, 1080  # fallback for fake/none; caller uses ratios

    def move_to(self, x: int, y: int) -> bool:
        if not self.active:
            return False
        if self.backend == "fake":
            self.events.append(("move_to", int(x), int(y)))
            return True
        try:
            return bool(self._user32.SetCursorPos(int(x), int(y)))
        except Exception:
            return False

    def move_to_ratio(self, x_ratio: float, y_ratio: float) -> bool:
        width, height = self.screen_size()
        return self.move_to(int(x_ratio * width), int(y_ratio * height))

    def _mouse_event(self, flag: int) -> bool:
        if not self.active:
            return False
        if self.backend == "fake":
            self.events.append(("mouse", flag))
            return True
        try:
            self._user32.mouse_event(flag, 0, 0, 0, 0)
            return True
        except Exception:
            return False

    def mouse_down(self) -> bool:
        return self._mouse_event(MOUSEEVENTF_LEFTDOWN)

    def mouse_up(self) -> bool:
        return self._mouse_event(MOUSEEVENTF_LEFTUP)

    def click(self) -> bool:
        return self.mouse_down() and self.mouse_up()

    def press_key(self, name: str) -> bool:
        """Press and release one named key. Unknown names are ignored."""
        if name not in KEYS:
            return False
        if not self.active:
            return False
        vk = KEYS[name]
        if self.backend == "fake":
            self.events.append(("key", name, vk))
            return True
        try:
            self._user32.keybd_event(vk, 0, 0, 0)
            self._user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
            return True
        except Exception:
            return False

from __future__ import annotations


class PresentationController:
    def __init__(self) -> None:
        self.slide = 3
        self.total_slides = 12
        self.active = False
        self.laser_enabled = False

    def next_slide(self) -> None:
        self.slide = min(self.total_slides, self.slide + 1)

    def previous_slide(self) -> None:
        self.slide = max(1, self.slide - 1)

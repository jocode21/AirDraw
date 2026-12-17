from __future__ import annotations


class DrawingController:
    """Drawing-session state shared by controls and the canvas widget."""

    def __init__(self) -> None:
        self.active = False
        self.tool = "Pencil"
        self.color = "#4CC9F0"
        self.size = 4
        self.opacity = 100

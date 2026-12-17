from __future__ import annotations

import math

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QFrame, QWidget

CYAN = QColor("#4CC9F0")
PURPLE = QColor("#7B61FF")
GREEN = QColor("#22C55E")
AMBER = QColor("#F59E0B")
RED = QColor("#EF4444")
MUTED = QColor("#94A3B8")
PANEL = QColor("#131A23")
GRID = QColor("#24303D")


class Card(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")


class Sparkline(QWidget):
    def __init__(self, color: QColor = CYAN, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.color = color
        self.values: list[float] = []
        self.setMinimumHeight(44)
        self.setMinimumWidth(80)

    def set_values(self, values: list[float]) -> None:
        self.values = values[-48:]
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(2, 4, -2, -4)
        painter.setPen(QPen(GRID, 1, Qt.PenStyle.DotLine))
        painter.drawLine(rect.left(), rect.center().y(), rect.right(), rect.center().y())
        if len(self.values) < 2:
            painter.end()
            return
        low = min(self.values)
        high = max(self.values)
        span = max(0.001, high - low)
        points = [
            QPointF(
                rect.left() + i * rect.width() / (len(self.values) - 1),
                rect.bottom() - ((value - low) / span) * rect.height(),
            )
            for i, value in enumerate(self.values)
        ]
        path = QPainterPath(points[0])
        for point in points[1:]:
            path.lineTo(point)
        fill = QPainterPath(path)
        fill.lineTo(rect.right(), rect.bottom())
        fill.lineTo(rect.left(), rect.bottom())
        fill.closeSubpath()
        fill_color = QColor(self.color)
        fill_color.setAlpha(27)
        painter.fillPath(fill, fill_color)
        painter.setPen(QPen(self.color, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.drawPath(path)
        painter.end()


class BatteryRing(QWidget):
    def __init__(self, percent: float = 85, compact: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.percent = percent
        self.compact = compact
        self.setMinimumSize(126 if compact else 196, 126 if compact else 196)
        self.setMaximumSize(210, 210)

    def set_percent(self, percent: float) -> None:
        self.percent = max(0, min(100, percent))
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height())
        margin = 12 if self.compact else 18
        arc = self.rect().adjusted(margin, margin, -margin, -margin)
        pen_width = 7 if self.compact else 10
        p.setPen(QPen(QColor("#273341"), pen_width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(arc, 0, 360 * 16)
        color = GREEN if self.percent >= 45 else AMBER if self.percent >= 20 else RED
        p.setPen(QPen(color, pen_width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(arc, 90 * 16, -int(360 * 16 * self.percent / 100))
        font = p.font()
        font.setBold(True)
        font.setPointSize(24 if not self.compact else 17)
        p.setFont(font)
        p.setPen(QColor("#F8FAFC"))
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, f"{round(self.percent)}%")
        p.end()


class WireframeHand(QWidget):
    """Live hand feed for the locked AirDraw glove — no flex sensors.

    The hand is a relaxed, fixed pose. What moves is the whole hand:
    it rotates with BNO055 roll and shifts with pitch, exactly as the
    wearer's hand moves. The four button dots underneath (C/M/N/P)
    light up when Click / Mode / Next / Pause is pressed, and the
    current mode is shown below them. This is the feed the user asked
    to keep, rebuilt from orientation + buttons only.
    """

    FINGERS = ("Thumb", "Index", "Middle", "Ring", "Little")
    BUTTONS = ("Click", "Mode", "Next", "Pause")

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        # Fixed relaxed pose (was previously driven by flex sensors).
        self.angles = {"Thumb": 16, "Index": 22, "Middle": 30, "Ring": 38, "Little": 44}
        self.roll = 0.0
        self.pitch = 0.0
        self.buttons: dict[str, int] = {name: 0 for name in self.BUTTONS}
        self.mode = "Cursor"
        self.setMinimumSize(170, 180)

    def set_state(self, roll: float, pitch: float, buttons: dict | None = None, mode: str = "Cursor") -> None:
        self.roll = float(roll)
        self.pitch = float(pitch)
        if buttons:
            self.buttons = {name: 1 if buttons.get(name) else 0 for name in self.BUTTONS}
        self.mode = mode
        self.update()

    def set_angles(self, angles: dict[str, float]) -> None:
        # Kept for compatibility with any old caller: finger angles no
        # longer drive the feed, so this is intentionally a no-op.
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        sx = self.width() / 220
        sy = self.height() / 300
        scale = min(sx, sy)
        painter.translate((self.width() - 220 * scale) / 2, (self.height() - 300 * scale) / 2)
        painter.scale(scale, scale)
        # Whole-hand motion from the BNO055: rotate with roll, shift with pitch.
        painter.save()
        painter.translate(110, 185)
        painter.rotate(max(-45.0, min(45.0, self.roll)))
        painter.translate(-110, -185 + max(-12.0, min(12.0, self.pitch * 0.4)))

        # Soft aura behind the palm.
        aura = QColor("#4CC9F0")
        aura.setAlpha(14)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(aura)
        painter.drawEllipse(55, 130, 110, 115)

        # Palm body.
        palm = QPainterPath()
        palm.moveTo(66, 150)
        palm.quadTo(64, 140, 77, 137)
        palm.lineTo(150, 137)
        palm.quadTo(164, 140, 165, 153)
        palm.lineTo(159, 220)
        palm.quadTo(156, 237, 139, 239)
        palm.lineTo(84, 239)
        palm.quadTo(66, 236, 64, 220)
        palm.closeSubpath()
        painter.setBrush(QColor(76, 201, 240, 10))
        painter.setPen(QPen(QColor(76, 201, 240, 145), 1.6))
        painter.drawPath(palm)

        # Wrist cuff.
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(76, 201, 240, 90), 1.3))
        painter.drawRoundedRect(83, 236, 64, 26, 7, 7)
        painter.drawLine(86, 244, 144, 244)

        # Five fingers in a fixed relaxed pose (no flex sensors).
        anchors = [
            (76, 174, -145, 25, [30, 22, 17], 8.5),  # thumb
            (86, 140, -93, 0, [34, 26, 21], 8.5),
            (108, 138, -92, 0, [39, 28, 23], 9.0),
            (130, 139, -89, 0, [35, 25, 20], 8.0),
            (151, 145, -79, 0, [25, 19, 15], 7.0),
        ]
        for name, (x, y, base_angle, _, segments, width) in zip(self.FINGERS, anchors):
            bend = self.angles.get(name, 0)
            angle = math.radians(base_angle)
            start = QPointF(x, y)
            points = [start]
            for segment_index, length in enumerate(segments):
                x += math.cos(angle) * length
                y += math.sin(angle) * length
                points.append(QPointF(x, y))
                angle += math.radians((bend / 100) * 62)

            for i in range(len(points) - 1):
                w = width - i * 1.5
                alpha = 205 - i * 27
                color = QColor(76, 201, 240, alpha)
                painter.setPen(QPen(color, w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawLine(points[i], points[i + 1])
                joint_pen = QPen(QColor(76, 201, 240, 125), 1.0)
                painter.setPen(joint_pen)
                painter.setBrush(QColor(11, 15, 20, 220))
                painter.drawEllipse(points[i], w * 0.62, w * 0.62)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#4CC9F0"))
            painter.drawEllipse(points[-1], 3.2, 3.2)

        # Palm sensor traces.
        painter.setPen(QPen(QColor(76, 201, 240, 48), 1, Qt.PenStyle.DotLine))
        painter.drawLine(80, 184, 151, 184)
        painter.drawLine(79, 206, 151, 206)
        painter.restore()
        # Button indicators: C = Click, M = Mode, N = Next, P = Pause.
        for i, name in enumerate(self.BUTTONS):
            x = 42 + i * 46
            pressed = bool(self.buttons.get(name))
            painter.setPen(QPen(QColor("#4CC9F0" if pressed else "#475569"), 1.4))
            painter.setBrush(QColor(76, 201, 240, 220) if pressed else QColor(11, 15, 20, 220))
            painter.drawEllipse(x, 276, 22, 22)
            painter.setPen(QPen(QColor("#07151B" if pressed else "#94A3B8"), 1))
            painter.drawText(x, 276, 22, 22, Qt.AlignmentFlag.AlignCenter, name[0])
        painter.setPen(QPen(QColor("#94A3B8"), 1))
        painter.drawText(0, 252, 220, 16, Qt.AlignmentFlag.AlignCenter, f"MODE: {self.mode.upper()}")
        painter.end()


class OrientationCube(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.roll = self.pitch = self.yaw = 0.0
        self.setMinimumSize(150, 150)

    def set_orientation(self, roll: float, pitch: float, yaw: float) -> None:
        self.roll, self.pitch, self.yaw = roll, pitch, yaw
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        size = min(self.width(), self.height())
        scale = size * 0.27
        cx, cy = self.width() / 2, self.height() / 2
        rx, ry, rz = map(math.radians, (self.pitch, self.yaw * 0.4, self.roll))
        corners = [(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1),
                   (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]
        points: list[QPointF] = []
        for x, y, z in corners:
            x1, y1 = x * math.cos(rz) - y * math.sin(rz), x * math.sin(rz) + y * math.cos(rz)
            y2, z2 = y1 * math.cos(rx) - z * math.sin(rx), y1 * math.sin(rx) + z * math.cos(rx)
            x3, z3 = x1 * math.cos(ry) + z2 * math.sin(ry), -x1 * math.sin(ry) + z2 * math.cos(ry)
            points.append(QPointF(cx + (x3 - z3) * 0.866 * scale, cy + (y2 * 0.82 - (x3 + z3) * 0.5) * scale))
        faces = [
            ([0, 1, 2, 3], QColor("#131A23")),
            ([0, 1, 5, 4], QColor("#17232E")),
            ([1, 2, 6, 5], QColor("#20303D")),
            ([2, 3, 7, 6], QColor("#1A2632")),
            ([3, 0, 4, 7], QColor("#14202B")),
            ([4, 5, 6, 7], QColor("#182631")),
        ]
        for indices, fill in faces:
            polygon = QPolygonF([points[i] for i in indices])
            painter.setBrush(fill)
            painter.setPen(QPen(QColor("#4CC9F0"), 1.3))
            painter.drawPolygon(polygon)
        painter.end()


class Compass(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.yaw = 0.0
        self.setMinimumSize(160, 160)
        self.setMaximumSize(240, 240)

    def set_yaw(self, yaw: float) -> None:
        self.yaw = yaw
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = min(self.width(), self.height())
        cx, cy, r = self.width() / 2, self.height() / 2, s * 0.38
        p.setPen(QPen(QColor("#253342"), 8))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(cx, cy), r, r)
        p.setPen(QPen(QColor("#4CC9F0"), 1))
        p.drawEllipse(QPointF(cx, cy), r + 4, r + 4)
        for i in range(36):
            a = math.radians(i * 10 - 90)
            inner = r - (10 if i % 9 == 0 else 5)
            p.setPen(QPen(QColor(76, 201, 240, 175 if i % 9 == 0 else 65), 1.5 if i % 9 == 0 else 0.7))
            p.drawLine(QPointF(cx + math.cos(a) * inner, cy + math.sin(a) * inner),
                       QPointF(cx + math.cos(a) * r, cy + math.sin(a) * r))
        for label, deg in (("N", -90), ("E", 0), ("S", 90), ("W", 180)):
            a = math.radians(deg)
            p.setPen(QColor("#EF4444" if label == "N" else "#94A3B8"))
            p.drawText(int(cx + math.cos(a) * (r - 20) - 6), int(cy + math.sin(a) * (r - 20) + 4), label)
        p.save()
        p.translate(cx, cy)
        p.rotate(self.yaw)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#EF4444"))
        p.drawPolygon(QPolygonF([QPointF(0, -r + 17), QPointF(-6, 9), QPointF(6, 9)]))
        p.setBrush(CYAN)
        p.drawPolygon(QPolygonF([QPointF(0, r - 17), QPointF(-5, -9), QPointF(5, -9)]))
        p.restore()
        p.setBrush(QColor("#0B0F14"))
        p.setPen(QPen(CYAN, 2))
        p.drawEllipse(QPointF(cx, cy), 4, 4)
        p.end()


class CursorPreview(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.x_ratio = self.y_ratio = 0.5
        self.trail: list[QPointF] = []
        self.setMinimumSize(330, 270)

    def set_position(self, x_ratio: float, y_ratio: float) -> None:
        self.x_ratio = max(0.03, min(0.97, x_ratio))
        self.y_ratio = max(0.04, min(0.96, y_ratio))
        self.trail.append(QPointF(self.x_ratio, self.y_ratio))
        self.trail = self.trail[-18:]
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self.rect().adjusted(12, 12, -12, -12)
        p.setBrush(QColor("#0D131A"))
        p.setPen(QPen(GRID, 1))
        p.drawRoundedRect(r, 12, 12)
        p.setPen(QPen(QColor(76, 201, 240, 30), 1, Qt.PenStyle.DotLine))
        p.drawLine(r.center().x(), r.top(), r.center().x(), r.bottom())
        p.drawLine(r.left(), r.center().y(), r.right(), r.center().y())
        for i, point in enumerate(self.trail):
            alpha = 18 + int(130 * (i + 1) / len(self.trail))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(76, 201, 240, alpha))
            p.drawEllipse(QPointF(r.left() + point.x() * r.width(), r.top() + point.y() * r.height()), 3 + i * 0.2, 3 + i * 0.2)
        x, y = r.left() + self.x_ratio * r.width(), r.top() + self.y_ratio * r.height()
        p.setPen(QPen(QColor(76, 201, 240, 120), 1))
        p.setBrush(QColor(76, 201, 240, 35))
        p.drawEllipse(QPointF(x, y), 13, 13)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(CYAN)
        p.drawEllipse(QPointF(x, y), 4.5, 4.5)
        p.end()


class DrawingCanvas(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(420, 350)
        self.setStyleSheet("background:#0D131A;")
        self.active = False
        self.tool = "Pencil"
        self.color = QColor("#4CC9F0")
        self.size = 4
        self.opacity = 100
        self.cursor = QPointF(0.5, 0.5)
        self.strokes: list[tuple[QColor, float, list[QPointF]]] = []
        self._last_paint = 0

    def clear(self) -> None:
        self.strokes.clear()
        self.update()

    def set_config(self, tool: str, color: QColor, size: int, opacity: int) -> None:
        self.tool, self.color, self.size, self.opacity = tool, color, size, opacity

    def set_motion(self, roll: float, pitch: float, active: bool) -> None:
        self.active = active
        w, h = max(1, self.width()), max(1, self.height())
        x = max(0.03, min(0.97, 0.5 + roll / 45))
        y = max(0.04, min(0.96, 0.5 + pitch / 45))
        self.cursor = QPointF(x, y)
        if active:
            color = QColor("#131A23") if self.tool == "Eraser" else QColor(self.color)
            color.setAlpha(self.opacity)
            point = QPointF(x * w, y * h)
            width = max(2, self.size * 3) if self.tool == "Brush" else max(2, self.size)
            if not self.strokes or self.strokes[-1][0] != color or self.strokes[-1][1] != width:
                self.strokes.append((color, width, [point]))
            else:
                self.strokes[-1][2].append(point)
                self.strokes[-1][2][:] = self.strokes[-1][2][-1000:]
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#0D131A"))
        p.setPen(QPen(QColor("#1E2935"), 1))
        step = 32
        for x in range(0, self.width(), step):
            p.drawLine(x, 0, x, self.height())
        for y in range(0, self.height(), step):
            p.drawLine(0, y, self.width(), y)
        for color, width, points in self.strokes:
            p.setPen(QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            if len(points) == 1:
                p.drawPoint(points[0])
            else:
                path = QPainterPath(points[0])
                for point in points[1:]:
                    path.lineTo(point)
                p.drawPath(path)
        x, y = self.cursor.x() * self.width(), self.cursor.y() * self.height()
        p.setBrush(QColor(76, 201, 240, 34))
        p.setPen(QPen(QColor(76, 201, 240, 180), 1))
        p.drawEllipse(QPointF(x, y), 11, 11)
        p.setBrush(CYAN if self.active else MUTED)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(x, y), 3, 3)
        p.end()

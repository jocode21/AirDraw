from __future__ import annotations

import platform
import sys
import time
from datetime import datetime

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QMouseEvent
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QColorDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizeGrip,
    QSlider,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
    QHeaderView,
)

from .animations import fade_in
from .battery_manager import BatteryManager
from .cursor_controller import CursorController
from .drawing_controller import DrawingController
from .gesture_processor import GestureProcessor
from .os_control import OsController
from .presentation_controller import PresentationController
from .settings_manager import SettingsManager
from .simulator import SensorSimulator, SensorSnapshot
from .theme import APP_STYLE
from .widgets import (
    AMBER,
    CYAN,
    GREEN,
    MUTED,
    PURPLE,
    RED,
    BatteryRing,
    Card,
    Compass,
    CursorPreview,
    DrawingCanvas,
    OrientationCube,
    Sparkline,
    WireframeHand,
)


NAV_ITEMS = [
    ("Home", "⌂"),
    ("Device", "⌁"),
    ("Cursor", "⌖"),
    ("Drawing", "✎"),
    ("Gestures", "◇"),
    ("Presentation", "▣"),
    ("Calibration", "⊙"),
    ("Battery", "▤"),
    ("Settings", "⚙"),
    ("About", "ⓘ"),
]

ACCENTS = {
    "Cyan": "#4CC9F0",
    "Purple": "#7B61FF",
    "Green": "#22C55E",
    "Amber": "#F59E0B",
    "Pink": "#EC4899",
}


def label(text: str, color: str | None = None, size: int | None = None, bold: bool = False) -> QLabel:
    result = QLabel(text)
    styles = []
    if color:
        styles.append(f"color:{color}")
    if size:
        styles.append(f"font-size:{size}px")
    if bold:
        styles.append("font-weight:700")
    if styles:
        result.setStyleSheet(";".join(styles))
    return result


def eyebrow(text: str) -> QLabel:
    return label(text.upper(), "#94A3B8", 10, True)


def card(title: str | None = None) -> tuple[Card, QVBoxLayout]:
    panel = Card()
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(18, 16, 18, 16)
    layout.setSpacing(12)
    if title:
        layout.addWidget(eyebrow(title))
    return panel, layout


class TitleBar(QFrame):
    def __init__(self, window: QMainWindow) -> None:
        super().__init__()
        self.window = window
        self.setObjectName("titlebar")
        self.setFixedHeight(42)
        self._drag_position: QPoint | None = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(15, 0, 10, 0)
        layout.setSpacing(10)

        mark = QLabel("A")
        mark.setFixedSize(22, 22)
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setStyleSheet("color:#07151B;background:#4CC9F0;border-radius:7px;font-weight:900;font-size:14px")
        layout.addWidget(mark)
        wordmark = label("AIRDRAW", "#E6F7FB", 13, True)
        wordmark.setStyleSheet("letter-spacing:2px;color:#E6F7FB;font-weight:800")
        layout.addWidget(wordmark)
        badge = label("SIMULATION MODE", "#4CC9F0", 9, True)
        badge.setStyleSheet("color:#4CC9F0;background:#10242D;border:1px solid #254857;border-radius:5px;padding:3px 7px;letter-spacing:1px")
        layout.addWidget(badge)
        layout.addStretch(1)
        self.clock = label("", "#708095", 10)
        layout.addWidget(self.clock)

        for text, tip, callback in [
            ("—", "Minimize", self.window.showMinimized),
            ("□", "Maximize / restore", self._toggle_maximize),
            ("×", "Close", self.window.close),
        ]:
            button = QToolButton()
            button.setText(text)
            button.setToolTip(tip)
            button.setFixedSize(27, 25)
            button.clicked.connect(callback)
            button.setStyleSheet(
                "QToolButton{color:#94A3B8;background:transparent;border:0;border-radius:5px;font-size:15px}"
                "QToolButton:hover{color:#F8FAFC;background:#1A2230}"
            )
            layout.addWidget(button)

    def _toggle_maximize(self) -> None:
        self.window.showNormal() if self.window.isMaximized() else self.window.showMaximized()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_position = event.globalPosition().toPoint() - self.window.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._drag_position and event.buttons() & Qt.MouseButton.LeftButton and not self.window.isMaximized():
            self.window.move(event.globalPosition().toPoint() - self._drag_position)
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        self._drag_position = None
        event.accept()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._toggle_maximize()
            event.accept()


class AirDrawWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("AirDraw")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setMinimumSize(980, 650)
        self.resize(1370, 860)

        self.simulator = SensorSimulator(self)
        self.hardware_receiver = None
        self.hardware_timer = None
        self.os_controller = OsController()
        self._os_mouse_down = False
        # Gesture state machine (see _handle_gesture). Level data comes
        # from every snapshot; actions fire only on edges / held tilts.
        self._gesture_prev_buttons: dict[str, bool] = {"Click": False, "Mode": False, "Next": False, "Pause": False}
        self._gesture_paused = False
        self._gesture_drawing = False
        self._tilt_hold_start: float | None = None
        self._tilt_fired = False
        self._tilt_armed = True
        self.cursor_controller = CursorController()
        self.drawing_controller = DrawingController()
        self.gesture_processor = GestureProcessor()
        self.presentation = PresentationController()
        self.settings = SettingsManager()
        self.history: dict[str, list[float]] = {
            "roll": [], "pitch": [], "yaw": [], "accel_x": [], "accel_y": [], "accel_z": [], "battery": []
        }
        self._sample_counter = 0
        self._activity_rows: list[str] = []
        self._accent = str(self.settings.get("accent", "#4CC9F0"))
        self._theme = str(self.settings.get("theme", "Dark"))
        self._collapsed = False

        root = QWidget()
        root.setStyleSheet("background:#0B0F14;border:1px solid #202B38;border-radius:11px")
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        self.title_bar = TitleBar(self)
        root_layout.addWidget(self.title_bar)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        root_layout.addLayout(body, 1)

        self.sidebar = QFrame()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setMinimumWidth(218)
        self.sidebar.setMaximumWidth(218)
        side_layout = QVBoxLayout(self.sidebar)
        side_layout.setContentsMargins(9, 14, 9, 12)
        side_layout.setSpacing(5)
        self.collapse_button = QPushButton("‹   Collapse")
        self.collapse_button.setObjectName("nav")
        self.collapse_button.clicked.connect(self.toggle_sidebar)
        side_layout.addWidget(self.collapse_button)
        self.nav_buttons: dict[str, QPushButton] = {}
        for page_name, glyph in NAV_ITEMS:
            button = QPushButton(f"{glyph}    {page_name}")
            button.setObjectName("nav")
            button.setMinimumHeight(40)
            button.clicked.connect(lambda checked=False, name=page_name: self.navigate(name))
            self.nav_buttons[page_name] = button
            side_layout.addWidget(button)
        side_layout.addStretch(1)
        side_footer = QFrame()
        side_footer.setStyleSheet("background:#101720;border:1px solid #1E2935;border-radius:10px")
        sf_layout = QHBoxLayout(side_footer)
        sf_layout.setContentsMargins(10, 9, 10, 9)
        dot = QLabel("●")
        dot.setStyleSheet("color:#22C55E;font-size:9px")
        sf_layout.addWidget(dot)
        sf_layout.addWidget(label("Simulator online", "#94A3B8", 10))
        side_layout.addWidget(side_footer)
        body.addWidget(self.sidebar)

        self.page_stack = QStackedWidget()
        self.page_stack.setStyleSheet("background:#0B0F14;border:0")
        body.addWidget(self.page_stack, 1)
        resize_row = QHBoxLayout()
        resize_row.setContentsMargins(0, 0, 2, 0)
        resize_row.addStretch(1)
        resize_row.addWidget(QSizeGrip(root))
        root_layout.addLayout(resize_row)
        self.setCentralWidget(root)

        self._page_names = [entry[0] for entry in NAV_ITEMS]
        self._build_all_pages()
        self.navigate("Home")
        self.simulator.updated.connect(self.refresh)
        self.simulator.activity.connect(self.add_activity)
        import time
        self.add_activity("Connected to AirDraw Alpha-1", "green", time.time())
        self.add_activity("Simulation started", "cyan", time.time())
        self.title_bar.clock.setText(datetime.now().strftime("%a  %H:%M"))
        self._apply_palette()

    # ---------- Shared page composition ----------
    def _new_page(self, title: str, description: str) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(18)
        header = QHBoxLayout()
        heading = QVBoxLayout()
        heading.setSpacing(4)
        title_label = label(title, "#F8FAFC", 26, True)
        heading.addWidget(title_label)
        heading.addWidget(label(description, "#8190A2", 12))
        header.addLayout(heading)
        header.addStretch(1)
        header.addWidget(label("LIVE SIMULATION", "#4CC9F0", 9, True))
        layout.addLayout(header)
        return page, layout

    def _wrap_page(self, page: QWidget) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(page)
        return scroll

    def _build_all_pages(self) -> None:
        self._build_home()
        self._build_device()
        self._build_cursor()
        self._build_drawing()
        self._build_gestures()
        self._build_presentation()
        self._build_calibration()
        self._build_battery()
        self._build_settings()
        self._build_about()

    def _add_page(self, page: QWidget) -> None:
        self.page_stack.addWidget(self._wrap_page(page))

    def navigate(self, name: str) -> None:
        if name not in self._page_names:
            return
        index = self._page_names.index(name)
        self.page_stack.setCurrentIndex(index)
        for page_name, button in self.nav_buttons.items():
            button.setProperty("active", page_name == name)
            button.style().unpolish(button)
            button.style().polish(button)
        self._page_animation = fade_in(self.page_stack.currentWidget())

    def toggle_sidebar(self) -> None:
        self._collapsed = not self._collapsed
        target = 62 if self._collapsed else 218
        self.sidebar.setMinimumWidth(min(62, self.sidebar.width(), target))
        self.sidebar.setMaximumWidth(max(218, self.sidebar.width(), target))
        animation = QPropertyAnimation(self.sidebar, b"maximumWidth", self)
        animation.setDuration(220)
        animation.setStartValue(self.sidebar.width())
        animation.setEndValue(target)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.finished.connect(lambda: self.sidebar.setMinimumWidth(target))
        animation.start()
        self._sidebar_animation = animation
        self.collapse_button.setText("›" if self._collapsed else "‹   Collapse")
        for page_name, glyph in NAV_ITEMS:
            self.nav_buttons[page_name].setText(glyph if self._collapsed else f"{glyph}    {page_name}")
            self.nav_buttons[page_name].setToolTip(page_name if self._collapsed else "")

    def _slider_row(self, parent_layout: QVBoxLayout, name: str, low: int, high: int, value: int, callback) -> QSlider:
        row = QHBoxLayout()
        row.addWidget(label(name, "#CBD5E1", 12))
        row.addStretch(1)
        value_label = label(str(value), "#4CC9F0", 11, True)
        row.addWidget(value_label)
        parent_layout.addLayout(row)
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(low, high)
        slider.setValue(value)
        slider.valueChanged.connect(lambda v: (value_label.setText(str(v)), callback(v)))
        parent_layout.addWidget(slider)
        return slider

    def _small_stat(self, title: str, value: str, color: str = "#F8FAFC") -> Card:
        panel, layout = card()
        layout.addWidget(eyebrow(title))
        value_label = label(value, color, 18, True)
        layout.addWidget(value_label)
        panel.value_label = value_label
        return panel

    # ---------- Home ----------
    def _build_home(self) -> None:
        page, layout = self._new_page("Control center", "Live telemetry and wearable status at a glance")
        top = QGridLayout()
        top.setHorizontalSpacing(14)
        top.setVerticalSpacing(14)

        conn, conn_l = card()
        conn_head = QHBoxLayout()
        self.home_connection_dot = label("●", "#22C55E", 20)
        conn_head.addWidget(self.home_connection_dot)
        conn_title_box = QVBoxLayout()
        conn_title_box.addWidget(label("Connected", "#F8FAFC", 19, True))
        conn_title_box.addWidget(label("Simulation mode · AirDraw Alpha-1", "#94A3B8", 11))
        conn_head.addLayout(conn_title_box)
        conn_head.addStretch(1)
        conn_head.addWidget(label("BLE LINK", "#4CC9F0", 9, True))
        conn_l.addLayout(conn_head)
        conn_meta = QGridLayout()
        self.home_mac = label("00:1A:7D:DA:71:13", "#D5DEE8", 12)
        self.home_firmware = label("v2.4.1", "#D5DEE8", 12)
        conn_meta.addWidget(eyebrow("DEVICE ADDRESS"), 0, 0)
        conn_meta.addWidget(eyebrow("FIRMWARE"), 0, 1)
        conn_meta.addWidget(self.home_mac, 1, 0)
        conn_meta.addWidget(self.home_firmware, 1, 1)
        conn_l.addLayout(conn_meta)
        conn_l.addWidget(eyebrow("CONNECTION QUALITY"))
        self.home_quality = QProgressBar()
        self.home_quality.setFixedHeight(8)
        self.home_quality.setTextVisible(False)
        conn_l.addWidget(self.home_quality)
        top.addWidget(conn, 0, 0, 1, 2)

        hand, hand_l = card("LIVE HAND POSE")
        self.home_hand = WireframeHand()
        hand_l.addWidget(self.home_hand, 1, Qt.AlignmentFlag.AlignCenter)
        self.home_hand.setMaximumHeight(240)
        top.addWidget(hand, 0, 2)

        bat, bat_l = card("BATTERY")
        self.home_battery = BatteryRing(compact=True)
        bat_l.addWidget(self.home_battery, 1, Qt.AlignmentFlag.AlignCenter)
        self.home_runtime = label("4h 12m remaining", "#94A3B8", 11)
        self.home_runtime.setAlignment(Qt.AlignmentFlag.AlignCenter)
        bat_l.addWidget(self.home_runtime)
        self.home_voltage = label("3.91 V", "#CBD5E1", 11, True)
        self.home_voltage.setAlignment(Qt.AlignmentFlag.AlignCenter)
        bat_l.addWidget(self.home_voltage)
        top.addWidget(bat, 0, 3)
        top.setColumnStretch(0, 1)
        top.setColumnStretch(1, 1)
        top.setColumnStretch(2, 1)
        top.setColumnStretch(3, 1)
        layout.addLayout(top)

        sensor_row = QHBoxLayout()
        self.home_sensor_values: dict[str, QLabel] = {}
        self.home_sparklines: dict[str, Sparkline] = {}
        for title, color in (("ROLL", CYAN), ("PITCH", PURPLE), ("YAW", CYAN)):
            panel, box = card()
            box.addWidget(eyebrow(title))
            value = label("0.0°", "#F8FAFC", 22, True)
            box.addWidget(value)
            spark = Sparkline(color)
            box.addWidget(spark)
            self.home_sensor_values[title.lower()] = value
            self.home_sparklines[title.lower()] = spark
            sensor_row.addWidget(panel)
        layout.addLayout(sensor_row)

        status_row = QHBoxLayout()
        self.status_values: dict[str, QLabel] = {}
        for title in ("Current tool", "Current mode", "Link quality", "Battery health"):
            panel, box = card()
            box.addWidget(eyebrow(title))
            val = label("—", "#F8FAFC", 16, True)
            box.addWidget(val)
            self.status_values[title] = val
            status_row.addWidget(panel)
        layout.addLayout(status_row)

        lower = QHBoxLayout()
        graph_card, graph_l = card("MOTION TELEMETRY · ACCELEROMETER")
        self.home_accel_spark = Sparkline(GREEN)
        self.home_accel_spark.setMinimumHeight(110)
        graph_l.addWidget(self.home_accel_spark)
        graph_legend = label("X  cyan       Y  violet       Z  green", "#8B9AAC", 10)
        graph_l.addWidget(graph_legend)
        lower.addWidget(graph_card, 2)

        feed_card, feed_l = card("RECENT ACTIVITY")
        self.home_feed = QListWidget()
        self.home_feed.setMinimumHeight(180)
        self.home_feed.setStyleSheet("QListWidget{background:transparent;border:0;color:#CBD5E1}QListWidget::item{padding:5px;border-bottom:1px solid #202B38}")
        feed_l.addWidget(self.home_feed)
        lower.addWidget(feed_card, 1)
        layout.addLayout(lower)
        self._add_page(page)

    # ---------- Device ----------
    def _build_device(self) -> None:
        page, layout = self._new_page("Device", "Manage the AirDraw glove connection")
        row = QHBoxLayout()
        link, link_l = card("BLUETOOTH LINK")
        link_l.addWidget(label("AirDraw Alpha-1", "#F8FAFC", 22, True))
        self.device_status = label("Connected · Simulation mode", "#22C55E", 13, True)
        link_l.addWidget(self.device_status)
        link_l.addSpacing(6)
        self.device_connect_button = QPushButton("Reconnect device")
        self.device_connect_button.setObjectName("primary")
        self.device_connect_button.clicked.connect(self.simulator.reconnect)
        link_l.addWidget(self.device_connect_button)
        self.device_search = label("Ready to receive simulated sensor data", "#94A3B8", 11)
        link_l.addWidget(self.device_search)
        link_l.addSpacing(10)
        link_l.addWidget(label("HARDWARE CONNECTION (REAL GLOVE)", "#94A3B8", 10, True))
        self.hardware_transport = QComboBox()
        self.hardware_transport.addItems(["Serial", "BLE"])
        link_l.addWidget(self.hardware_transport)
        self.hardware_port = QLineEdit("COM3" if platform.system() == "Windows" else "/dev/ttyUSB0")
        self.hardware_port.setPlaceholderText("Serial port, e.g. COM3 or /dev/ttyUSB0 (ignored for BLE)")
        link_l.addWidget(self.hardware_port)
        hw_row = QHBoxLayout()
        self.hardware_connect_button = QPushButton("Connect hardware")
        self.hardware_connect_button.clicked.connect(self.connect_hardware)
        self.hardware_disconnect_button = QPushButton("Disconnect")
        self.hardware_disconnect_button.clicked.connect(self.disconnect_hardware)
        hw_row.addWidget(self.hardware_connect_button)
        hw_row.addWidget(self.hardware_disconnect_button)
        link_l.addLayout(hw_row)
        self.hardware_status = label("Hardware not connected · simulation running", "#94A3B8", 11)
        link_l.addWidget(self.hardware_status)
        link_l.addStretch(1)
        row.addWidget(link, 1)

        info, info_l = card("DEVICE INFORMATION")
        self.device_info: dict[str, QLabel] = {}
        for title, key in (
            ("Device name", "device_name"), ("MAC address", "mac_address"),
            ("Firmware", "firmware"), ("Signal strength", "rssi"),
        ):
            info_l.addWidget(eyebrow(title))
            val = label("—", "#D8E1EA", 12, True)
            info_l.addWidget(val)
            self.device_info[key] = val
        info_l.addWidget(eyebrow("LINK QUALITY"))
        self.device_quality = QProgressBar()
        self.device_quality.setFixedHeight(9)
        self.device_quality.setTextVisible(False)
        info_l.addWidget(self.device_quality)
        row.addWidget(info, 1)
        layout.addLayout(row)

        signal_card, signal_l = card("SIGNAL STRENGTH")
        signal_row = QHBoxLayout()
        self.rssi_bars: list[QFrame] = []
        for i in range(4):
            bar = QFrame()
            bar.setFixedSize(34, 12 + i * 13)
            bar.setStyleSheet("background:#253342;border-radius:3px")
            self.rssi_bars.append(bar)
            signal_row.addWidget(bar, 0, Qt.AlignmentFlag.AlignBottom)
        signal_row.addStretch(1)
        self.device_rssi_value = label("−46 dBm", "#4CC9F0", 19, True)
        signal_row.addWidget(self.device_rssi_value)
        signal_l.addLayout(signal_row)
        signal_l.addWidget(label("Signal quality fluctuates naturally in simulation.", "#94A3B8", 11))
        layout.addWidget(signal_card)

        log_card, log_l = card("CONNECTION LOG")
        self.device_log = QListWidget()
        self.device_log.setMaximumHeight(185)
        self.device_log.setStyleSheet("QListWidget{background:transparent;border:0;color:#CBD5E1}QListWidget::item{padding:5px;border-bottom:1px solid #202B38}")
        log_l.addWidget(self.device_log)
        layout.addWidget(log_card)
        layout.addStretch(1)
        self._add_page(page)

    # ---------- Hardware receiver (real glove) ----------
    def connect_hardware(self) -> None:
        """Start a Serial/BLE receiver. UI thread only drains its queue."""
        from .receiver import ReceiverError, create_receiver

        self.disconnect_hardware()
        transport = self.hardware_transport.currentText().lower()
        try:
            kwargs = {"port": self.hardware_port.text().strip()} if transport == "serial" else {}
            self.hardware_receiver = create_receiver(transport, **kwargs)
        except ReceiverError as exc:
            self.hardware_status.setText(str(exc))
            self.hardware_receiver = None
            return
        self.hardware_receiver.start()
        self.hardware_timer = QTimer(self)
        self.hardware_timer.setInterval(50)
        self.hardware_timer.timeout.connect(self._drain_hardware)
        self.hardware_timer.start()
        self.hardware_status.setText("Connecting hardware… (check the log below)")

    def _drain_hardware(self) -> None:
        if self.hardware_receiver is None:
            return
        if self.hardware_receiver.error:
            error = self.hardware_receiver.error
            self.disconnect_hardware()
            self.hardware_status.setText(error)
            return
        count = self.hardware_receiver.drain(self.simulator.update_from_packet)
        if count and self.simulator.hardware_mode:
            self.hardware_status.setText("Hardware connected · live data (simulator paused)")

    def disconnect_hardware(self) -> None:
        if self.hardware_timer is not None:
            self.hardware_timer.stop()
            self.hardware_timer = None
        if self.hardware_receiver is not None:
            self.hardware_receiver.stop()
            self.hardware_receiver = None

    def closeEvent(self, event) -> None:  # noqa: N802
        self.disconnect_hardware()
        super().closeEvent(event)

    # ---------- Cursor ----------
    def _build_cursor(self) -> None:
        page, layout = self._new_page("Cursor control", "Tune how hand orientation moves the desktop cursor")
        row = QHBoxLayout()
        controls, controls_l = card("MOVEMENT PROFILE")
        controls.setMinimumWidth(310)
        self.cursor_sliders = {}
        for key, title, low, high, value in (
            ("sensitivity", "Sensitivity", 1, 100, 62),
            ("speed", "Speed", 1, 100, 54),
            ("acceleration", "Acceleration", 1, 100, 38),
            ("dead_zone", "Dead zone", 0, 20, 4),
            ("smoothing", "Smoothing", 0, 100, 42),
        ):
            slider = self._slider_row(
                controls_l, title, low, high, value,
                lambda v, k=key: setattr(self.cursor_controller.settings, k, v),
            )
            self.cursor_sliders[key] = slider
        self.invert_x = QCheckBox("Invert horizontal axis")
        self.invert_y = QCheckBox("Invert vertical axis")
        self.invert_x.toggled.connect(lambda v: setattr(self.cursor_controller.settings, "invert_x", v))
        self.invert_y.toggled.connect(lambda v: setattr(self.cursor_controller.settings, "invert_y", v))
        controls_l.addSpacing(8)
        controls_l.addWidget(self.invert_x)
        controls_l.addWidget(self.invert_y)
        controls_l.addSpacing(8)
        self.os_control_checkbox = QCheckBox("Control the real Windows cursor")
        self.os_control_checkbox.toggled.connect(lambda v: setattr(self.os_controller, "enabled", v))
        controls_l.addWidget(self.os_control_checkbox)
        controls_l.addWidget(label("Windows only. Only active with a real glove connected — simulation never moves the real cursor.", "#94A3B8", 11))
        row.addWidget(controls)

        preview, preview_l = card("LIVE CURSOR PREVIEW")
        preview_l.addWidget(label("Cursor position follows the simulated IMU orientation.", "#94A3B8", 11))
        self.cursor_preview = CursorPreview()
        preview_l.addWidget(self.cursor_preview, 1)
        self.cursor_coordinates = label("X  50%     Y  50%", "#4CC9F0", 11, True)
        preview_l.addWidget(self.cursor_coordinates)
        row.addWidget(preview, 2)
        layout.addLayout(row)
        layout.addStretch(1)
        self._add_page(page)

    # ---------- Drawing ----------
    def _build_drawing(self) -> None:
        page, layout = self._new_page("Drawing studio", "A responsive canvas controlled by simulated hand motion")
        row = QHBoxLayout()
        tools, tools_l = card("TOOL & BRUSH")
        tools.setMinimumWidth(245)
        self.tool_buttons: dict[str, QPushButton] = {}
        for tool in ("Pencil", "Brush", "Marker", "Eraser"):
            button = QPushButton(tool)
            button.setCheckable(True)
            button.setChecked(tool == "Pencil")
            button.clicked.connect(lambda checked=False, name=tool: self.select_tool(name))
            tools_l.addWidget(button)
            self.tool_buttons[tool] = button
        tools_l.addSpacing(4)
        tools_l.addWidget(eyebrow("COLOR"))
        self.draw_color = QColor(self.drawing_controller.color)
        swatches = QHBoxLayout()
        self.color_buttons: list[QPushButton] = []
        for value in ("#4CC9F0", "#F8FAFC", "#7B61FF", "#22C55E", "#F59E0B", "#EF4444", "#EC4899", "#111827"):
            swatch = QPushButton()
            swatch.setFixedSize(25, 25)
            swatch.setStyleSheet(f"background:{value};border:1px solid #536273;border-radius:12px;padding:0")
            swatch.clicked.connect(lambda checked=False, color=value: self.set_draw_color(color))
            self.color_buttons.append(swatch)
            swatches.addWidget(swatch)
        tools_l.addLayout(swatches)
        custom_color = QPushButton("Custom color…")
        custom_color.clicked.connect(self.choose_draw_color)
        tools_l.addWidget(custom_color)
        self.brush_size_slider = self._slider_row(tools_l, "Brush size", 1, 20, 4, self.set_brush_size)
        self.opacity_slider = self._slider_row(tools_l, "Opacity", 10, 100, 100, self.set_draw_opacity)
        self.draw_toggle = QPushButton("Start drawing")
        self.draw_toggle.setObjectName("primary")
        self.draw_toggle.setCheckable(True)
        self.draw_toggle.toggled.connect(self.toggle_drawing)
        tools_l.addSpacing(8)
        tools_l.addWidget(self.draw_toggle)
        clear = QPushButton("Clear canvas")
        clear.clicked.connect(lambda: self.draw_canvas.clear())
        tools_l.addWidget(clear)
        tools_l.addStretch(1)
        row.addWidget(tools)

        canvas_panel, canvas_l = card("CANVAS PREVIEW")
        self.draw_canvas = DrawingCanvas()
        canvas_l.addWidget(self.draw_canvas, 1)
        self.draw_status = label("Drawing paused · move your hand to position the cursor", "#94A3B8", 11)
        canvas_l.addWidget(self.draw_status)
        row.addWidget(canvas_panel, 1)
        layout.addLayout(row, 1)
        self._add_page(page)

    def select_tool(self, tool: str) -> None:
        self.simulator.set_tool(tool)
        self.drawing_controller.tool = tool
        for name, button in self.tool_buttons.items():
            button.setChecked(name == tool)
            button.setStyleSheet("QPushButton{border:1px solid #4CC9F0;color:#4CC9F0;background:#13232C}" if name == tool else "")
        self.draw_canvas.set_config(tool, self.draw_color, self.brush_size_slider.value(), self.opacity_slider.value())

    def set_draw_color(self, color: str) -> None:
        self.draw_color = QColor(color)
        self.drawing_controller.color = color
        self.draw_canvas.set_config(self.drawing_controller.tool, self.draw_color, self.brush_size_slider.value(), self.opacity_slider.value())

    def choose_draw_color(self) -> None:
        color = QColorDialog.getColor(self.draw_color, self, "Choose drawing color")
        if color.isValid():
            self.set_draw_color(color.name())

    def set_brush_size(self, size: int) -> None:
        if hasattr(self, "draw_canvas"):
            self.drawing_controller.size = size
            self.draw_canvas.set_config(self.drawing_controller.tool, self.draw_color, size, self.opacity_slider.value())

    def set_draw_opacity(self, value: int) -> None:
        if hasattr(self, "draw_canvas"):
            self.drawing_controller.opacity = value
            self.draw_canvas.set_config(self.drawing_controller.tool, self.draw_color, self.brush_size_slider.value(), value)

    def toggle_drawing(self, active: bool) -> None:
        self.drawing_controller.active = active
        self.draw_toggle.setText("Stop drawing" if active else "Start drawing")
        self.draw_status.setText("Drawing active · simulated motion is writing to canvas" if active else "Drawing paused · move your hand to position the cursor")
        self.draw_status.setStyleSheet(f"color:{'#22C55E' if active else '#94A3B8'}")
        self.simulator.log("Drawing started" if active else "Drawing paused", "green" if active else "cyan")

    # ---------- Gestures ----------
    def _build_gestures(self) -> None:
        page, layout = self._new_page("Gesture mapping", "IMU + button gestures — no flex sensors in this glove")
        row = QHBoxLayout()
        hand_card, hand_l = card("LIVE HAND FEED")
        self.gesture_hand = WireframeHand()
        hand_l.addWidget(self.gesture_hand, 1, Qt.AlignmentFlag.AlignCenter)
        hand_l.addWidget(label("Hand rotates with BNO055 roll/pitch. Button dots light up when pressed.", "#94A3B8", 11))
        # Demo / test buttons: press these to simulate the real glove buttons.
        self.gesture_buttons: dict[str, QPushButton] = {}
        btn_row = QHBoxLayout()
        for name in ("Click", "Mode", "Next", "Pause"):
            btn = QPushButton(f"Press {name}")
            btn.setCheckable(True)
            btn.toggled.connect(lambda checked, n=name: self.simulator.set_button(n, checked))
            self.gesture_buttons[name] = btn
            btn_row.addWidget(btn)
        hand_l.addLayout(btn_row)
        row.addWidget(hand_card, 1)

        mapping_card, mapping_l = card("GESTURE MAPPINGS")
        toolbar = QHBoxLayout()
        toolbar.addWidget(label("Gesture → action", "#CBD5E1", 13, True))
        toolbar.addStretch(1)
        add_button = QPushButton("+ Add gesture")
        add_button.clicked.connect(self.add_gesture)
        toolbar.addWidget(add_button)
        mapping_l.addLayout(toolbar)
        self.mapping_table = QTableWidget(0, 3)
        self.mapping_table.setHorizontalHeaderLabels(["GESTURE", "TRIGGER", "ACTION"])
        self.mapping_table.verticalHeader().setVisible(False)
        self.mapping_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.mapping_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.mapping_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.mapping_table.setAlternatingRowColors(False)
        self.mapping_table.setStyleSheet(
            "QTableWidget{background:transparent;gridline-color:#25313F;border:0}"
            "QHeaderView::section{background:#101720;color:#8190A2;border:0;padding:8px;font-size:10px;font-weight:700}"
            "QTableWidget::item{padding:7px;border-bottom:1px solid #202B38}"
        )
        mapping_l.addWidget(self.mapping_table, 1)
        self._populate_mappings()
        row.addWidget(mapping_card, 1)
        layout.addLayout(row, 1)
        self._add_page(page)

    def _populate_mappings(self) -> None:
        self.mapping_table.setRowCount(0)
        actions = ["Pencil", "Eraser", "Brush", "Marker", "Undo", "Redo", "Presentation mode", "Pause cursor", "Next slide", "Previous slide", "Next slide / Next track", "Previous slide / Previous track", "Click / Play-Pause", "Draw", "Cycle mode"]
        for mapping in self.gesture_processor.mappings:
            row = self.mapping_table.rowCount()
            self.mapping_table.insertRow(row)
            self.mapping_table.setItem(row, 0, QTableWidgetItem(mapping["gesture"]))
            self.mapping_table.setItem(row, 1, QTableWidgetItem(mapping["trigger"]))
            combo = QComboBox()
            combo.addItems(actions)
            combo.setCurrentText(mapping["action"])
            combo.currentTextChanged.connect(lambda value, r=row: self._set_mapping_action(r, value))
            self.mapping_table.setCellWidget(row, 2, combo)
            self.mapping_table.setRowHeight(row, 42)

    def _set_mapping_action(self, row: int, value: str) -> None:
        self.gesture_processor.set_action(row, value)

    def add_gesture(self) -> None:
        self.gesture_processor.mappings.append({
            "gesture": "New gesture",
            "trigger": "Edit trigger (IMU/button)",
            "action": "Pencil",
        })
        self._populate_mappings()
        row = self.mapping_table.rowCount() - 1
        self.mapping_table.editItem(self.mapping_table.item(row, 0))

    # ---------- Presentation ----------
    def _build_presentation(self) -> None:
        page, layout = self._new_page("Presentation", "Use AirDraw gestures to move through a deck")
        controls = QHBoxLayout()
        previous = QPushButton("‹  Previous slide")
        previous.clicked.connect(self.previous_slide)
        next_button = QPushButton("Next slide  ›")
        next_button.setObjectName("primary")
        next_button.clicked.connect(self.next_slide)
        self.laser_button = QPushButton("Laser pointer: off")
        self.laser_button.setCheckable(True)
        self.laser_button.toggled.connect(self.toggle_laser)
        self.start_presentation = QPushButton("Start presentation")
        self.start_presentation.setObjectName("primary")
        self.start_presentation.clicked.connect(self.start_slides)
        self.end_presentation = QPushButton("End presentation")
        self.end_presentation.clicked.connect(self.end_slides)
        for button in (previous, next_button, self.laser_button, self.start_presentation, self.end_presentation):
            controls.addWidget(button)
        layout.addLayout(controls)

        row = QHBoxLayout()
        preview, preview_l = card("PRESENTATION PREVIEW")
        self.slide_preview = QFrame()
        self.slide_preview.setMinimumHeight(340)
        self.slide_preview.setStyleSheet("background:#070B10;border:1px solid #283646;border-radius:10px")
        preview_inner = QVBoxLayout(self.slide_preview)
        preview_inner.addStretch(1)
        self.slide_number = label("03", "#4CC9F0", 52, True)
        self.slide_number.setAlignment(Qt.AlignmentFlag.AlignCenter)
        preview_inner.addWidget(self.slide_number)
        self.slide_caption = label("PRECISION IN EVERY GESTURE", "#CBD5E1", 12, True)
        self.slide_caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        preview_inner.addWidget(self.slide_caption)
        preview_inner.addStretch(1)
        preview_l.addWidget(self.slide_preview)
        self.slide_count = label("Slide 3 of 12", "#94A3B8", 12)
        preview_l.addWidget(self.slide_count, 0, Qt.AlignmentFlag.AlignHCenter)
        row.addWidget(preview, 2)

        shortcuts, shortcuts_l = card("GESTURE SHORTCUTS")
        for gesture, action in (
            ("Swipe right", "Next slide"),
            ("Swipe left", "Previous slide"),
            ("Index extended", "Laser pointer"),
            ("Closed fist", "Pause cursor"),
        ):
            line = QHBoxLayout()
            line.addWidget(label(gesture, "#CBD5E1", 12))
            line.addStretch(1)
            line.addWidget(label(action, "#4CC9F0", 11, True))
            shortcuts_l.addLayout(line)
            separator = QFrame()
            separator.setFixedHeight(1)
            separator.setStyleSheet("background:#202B38")
            shortcuts_l.addWidget(separator)
        row.addWidget(shortcuts, 1)
        layout.addLayout(row, 1)
        self._add_page(page)

    def _refresh_slide(self) -> None:
        self.slide_number.setText(f"{self.presentation.slide:02d}")
        self.slide_count.setText(f"Slide {self.presentation.slide} of {self.presentation.total_slides}")

    def previous_slide(self) -> None:
        self.presentation.previous_slide()
        self._refresh_slide()
        self.simulator.log("Previous slide", "cyan")

    def next_slide(self) -> None:
        self.presentation.next_slide()
        self._refresh_slide()
        self.simulator.log("Next slide", "cyan")

    def toggle_laser(self, enabled: bool) -> None:
        self.presentation.laser_enabled = enabled
        self.laser_button.setText(f"Laser pointer: {'on' if enabled else 'off'}")
        self.laser_button.setStyleSheet("border:1px solid #4CC9F0;color:#4CC9F0" if enabled else "")

    def start_slides(self) -> None:
        self.presentation.active = True
        self.simulator.set_mode("Presentation")
        self.start_presentation.setText("Presentation active")

    def end_slides(self) -> None:
        self.presentation.active = False
        self.simulator.set_mode("Drawing")
        self.start_presentation.setText("Start presentation")

    # ---------- Calibration ----------
    def _build_calibration(self) -> None:
        page, layout = self._new_page("Calibration", "Orient the simulated IMU and check gyroscope drift")
        row = QHBoxLayout()
        orientation, orientation_l = card("SPATIAL ORIENTATION")
        self.orientation_cube = OrientationCube()
        orientation_l.addWidget(self.orientation_cube, 1)
        self.orientation_values: dict[str, QLabel] = {}
        vals = QHBoxLayout()
        for key in ("roll", "pitch", "yaw"):
            box = QVBoxLayout()
            box.addWidget(eyebrow(key))
            val = label("0.0°", "#F8FAFC", 14, True)
            self.orientation_values[key] = val
            box.addWidget(val)
            vals.addLayout(box)
        orientation_l.addLayout(vals)
        row.addWidget(orientation, 1)

        compass_card, compass_l = card("COMPASS HEADING")
        self.compass = Compass()
        compass_l.addWidget(self.compass, 1, Qt.AlignmentFlag.AlignCenter)
        self.heading_value = label("000°", "#4CC9F0", 24, True)
        self.heading_value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        compass_l.addWidget(self.heading_value)
        row.addWidget(compass_card, 1)

        gyro, gyro_l = card("GYROSCOPE")
        self.gyro_values: dict[str, QLabel] = {}
        self.gyro_sparks: dict[str, Sparkline] = {}
        for key, color in (("X", CYAN), ("Y", PURPLE), ("Z", GREEN)):
            line = QHBoxLayout()
            line.addWidget(label(f"AXIS {key}", "#94A3B8", 10, True))
            value = label("0°/s", "#F8FAFC", 13, True)
            line.addStretch(1)
            line.addWidget(value)
            gyro_l.addLayout(line)
            spark = Sparkline(color)
            spark.setMaximumHeight(40)
            gyro_l.addWidget(spark)
            self.gyro_values[key] = value
            self.gyro_sparks[key] = spark
        row.addWidget(gyro, 1)
        layout.addLayout(row, 1)

        actions, action_l = card("CALIBRATION ROUTINE")
        self.calibration_status = label("Sensors aligned · simulation ready", "#22C55E", 13, True)
        action_l.addWidget(self.calibration_status)
        self.calibration_progress = QProgressBar()
        self.calibration_progress.setRange(0, 100)
        self.calibration_progress.setValue(100)
        self.calibration_progress.setFixedHeight(12)
        action_l.addWidget(self.calibration_progress)
        action_row = QHBoxLayout()
        calibrate = QPushButton("Calibrate")
        calibrate.setObjectName("primary")
        calibrate.clicked.connect(self.start_calibration)
        reset = QPushButton("Reset orientation")
        reset.clicked.connect(self.reset_calibration)
        save = QPushButton("Save calibration")
        save.clicked.connect(self.save_calibration)
        action_row.addWidget(calibrate)
        action_row.addWidget(reset)
        action_row.addWidget(save)
        action_l.addLayout(action_row)
        layout.addWidget(actions)
        self._add_page(page)

    def start_calibration(self) -> None:
        self.calibration_status.setText("Calibrating · hold the glove steady")
        self.calibration_status.setStyleSheet("color:#F59E0B;font-weight:700")
        self.calibration_progress.setValue(0)
        self.calibration_timer_value = 0
        self.calibration_timer = __import__("PySide6.QtCore", fromlist=["QTimer"]).QTimer(self)
        self.calibration_timer.setInterval(45)
        self.calibration_timer.timeout.connect(self._advance_calibration)
        self.calibration_timer.start()

    def _advance_calibration(self) -> None:
        self.calibration_timer_value = min(100, self.calibration_timer_value + 2)
        self.calibration_progress.setValue(self.calibration_timer_value)
        if self.calibration_timer_value >= 100:
            self.calibration_timer.stop()
            self.calibration_status.setText("Calibration complete · drift compensation active")
            self.calibration_status.setStyleSheet("color:#22C55E;font-weight:700")
            self.simulator.log("Calibration completed", "green")

    def reset_calibration(self) -> None:
        self.calibration_progress.setValue(0)
        self.calibration_status.setText("Calibration reset · ready to recalibrate")
        self.calibration_status.setStyleSheet("color:#94A3B8")

    def save_calibration(self) -> None:
        self.settings.set("calibration_saved", True)
        self.settings.sync()
        self.calibration_status.setText("Calibration profile saved")
        self.calibration_status.setStyleSheet("color:#22C55E;font-weight:700")
        self.simulator.log("Calibration profile saved", "green")

    # ---------- Battery ----------
    def _build_battery(self) -> None:
        page, layout = self._new_page("Battery", "Simulated pack health, voltage, and runtime estimate")
        row = QHBoxLayout()
        main, main_l = card("BATTERY LEVEL")
        self.battery_page_ring = BatteryRing()
        main_l.addWidget(self.battery_page_ring, 1, Qt.AlignmentFlag.AlignCenter)
        self.battery_page_runtime = label("Estimated runtime · 4h 12m", "#CBD5E1", 13)
        self.battery_page_runtime.setAlignment(Qt.AlignmentFlag.AlignCenter)
        main_l.addWidget(self.battery_page_runtime)
        row.addWidget(main, 1)

        stats, stats_l = card("POWER STATUS")
        self.battery_voltage_label = label("3.91 V", "#F8FAFC", 24, True)
        stats_l.addWidget(eyebrow("PACK VOLTAGE"))
        stats_l.addWidget(self.battery_voltage_label)
        stats_l.addSpacing(8)
        self.battery_health_label = label("98%", "#22C55E", 24, True)
        stats_l.addWidget(eyebrow("BATTERY HEALTH"))
        stats_l.addWidget(self.battery_health_label)
        stats_l.addSpacing(8)
        self.charging_status = label("Discharging · simulated", "#94A3B8", 12)
        stats_l.addWidget(self.charging_status)
        stats_l.addStretch(1)
        row.addWidget(stats, 1)
        layout.addLayout(row)

        chart, chart_l = card("BATTERY HISTORY")
        self.battery_spark = Sparkline(GREEN)
        self.battery_spark.setMinimumHeight(140)
        chart_l.addWidget(self.battery_spark)
        chart_l.addWidget(label("Recent simulated charge history", "#94A3B8", 11))
        layout.addWidget(chart)
        layout.addStretch(1)
        self._add_page(page)

    # ---------- Settings ----------
    def _build_settings(self) -> None:
        page, layout = self._new_page("Settings", "Personalize the AirDraw desktop companion")
        appearance, appearance_l = card("APPEARANCE")
        theme_line = QHBoxLayout()
        self.theme_buttons: dict[str, QPushButton] = {}
        for theme in ("Dark", "Midnight", "OLED"):
            button = QPushButton(theme)
            button.setCheckable(True)
            button.setChecked(theme == self._theme)
            button.clicked.connect(lambda checked=False, name=theme: self.set_theme(name))
            theme_line.addWidget(button)
            self.theme_buttons[theme] = button
        appearance_l.addWidget(label("Choose the base surface used throughout the app.", "#94A3B8", 11))
        appearance_l.addLayout(theme_line)
        appearance_l.addSpacing(8)
        appearance_l.addWidget(eyebrow("ACCENT COLOR"))
        accent_line = QHBoxLayout()
        self.accent_buttons: dict[str, QPushButton] = {}
        for name, color in ACCENTS.items():
            button = QPushButton(name)
            button.setCheckable(True)
            button.setChecked(color == self._accent)
            button.setStyleSheet(f"QPushButton{{border:1px solid {color};color:{color};padding:7px 13px}}QPushButton:checked{{background:{color};color:#08131A;font-weight:700}}")
            button.clicked.connect(lambda checked=False, key=name: self.set_accent(ACCENTS[key]))
            self.accent_buttons[name] = button
            accent_line.addWidget(button)
        appearance_l.addLayout(accent_line)
        layout.addWidget(appearance)

        prefs, prefs_l = card("PREFERENCES")
        self.setting_boxes: dict[str, QCheckBox] = {}
        for key, title, default in (
            ("auto_connect", "Auto-connect to last device", True),
            ("animations", "Enable interface animations", True),
            ("startup", "Start AirDraw when I sign in", False),
            ("notifications", "Show connection notifications", True),
        ):
            box = QCheckBox(title)
            box.setChecked(bool(self.settings.get(key, default)))
            box.toggled.connect(lambda value, setting=key: self.settings.set(setting, value))
            prefs_l.addWidget(box)
            self.setting_boxes[key] = box
        lang_row = QHBoxLayout()
        lang_row.addWidget(label("Language", "#CBD5E1", 12))
        lang_row.addStretch(1)
        self.language_select = QComboBox()
        self.language_select.addItems(["English", "Español", "Français", "Deutsch", "日本語"])
        self.language_select.setCurrentText(str(self.settings.get("language", "English")))
        self.language_select.currentTextChanged.connect(lambda value: self.settings.set("language", value))
        lang_row.addWidget(self.language_select)
        prefs_l.addSpacing(6)
        prefs_l.addLayout(lang_row)
        layout.addWidget(prefs)
        save = QPushButton("Save preferences")
        save.setObjectName("primary")
        save.clicked.connect(self.save_settings)
        layout.addWidget(save, 0, Qt.AlignmentFlag.AlignRight)
        layout.addStretch(1)
        self._add_page(page)

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        for name, button in self.theme_buttons.items():
            button.setChecked(name == theme)
        self.settings.set("theme", theme)
        self._apply_palette()

    def set_accent(self, accent: str) -> None:
        self._accent = accent
        for name, button in self.accent_buttons.items():
            button.setChecked(ACCENTS[name] == accent)
        self.settings.set("accent", accent)
        self._apply_palette()

    def _apply_palette(self) -> None:
        bg, surface = {
            "Dark": ("#0B0F14", "#131A23"),
            "Midnight": ("#080C12", "#101722"),
            "OLED": ("#000000", "#0A0A0A"),
        }.get(self._theme, ("#0B0F14", "#131A23"))
        style = APP_STYLE.replace("#4CC9F0", self._accent)
        style = style.replace("#0B0F14", bg).replace("#131A23", surface)
        app = QApplication.instance()
        if app:
            app.setStyleSheet(style)

    def save_settings(self) -> None:
        self.settings.sync()
        self.simulator.log("Settings saved", "green")

    # ---------- About ----------
    def _build_about(self) -> None:
        page, layout = self._new_page("About AirDraw", "Precision gesture control for creatives")
        hero, hero_l = card()
        title = label("AIRDRAW", "#4CC9F0", 30, True)
        title.setStyleSheet("color:#4CC9F0;font-weight:900;letter-spacing:5px")
        hero_l.addWidget(title)
        hero_l.addWidget(label("Precision Gesture Control for Creatives", "#F8FAFC", 16, True))
        hero_l.addWidget(label(
            "AirDraw turns natural hand movement into a precise, expressive control surface. "
            "This desktop preview runs in simulation mode while the wearable hardware is being developed.",
            "#94A3B8", 12,
        ))
        hero_l.addWidget(label("SIMULATION MODE", "#4CC9F0", 10, True))
        layout.addWidget(hero)

        row = QHBoxLayout()
        version, version_l = card("VERSION")
        version_l.addWidget(label("v1.0.0-simulation", "#F8FAFC", 18, True))
        version_l.addWidget(label("Native desktop preview · Build 2026.10", "#94A3B8", 11))
        row.addWidget(version)

        system, system_l = card("SYSTEM INFORMATION")
        system_l.addWidget(label(f"Platform   {platform.system()} {platform.release()}", "#CBD5E1", 11))
        system_l.addWidget(label(f"Python       {sys.version.split()[0]}", "#CBD5E1", 11))
        screen = QApplication.primaryScreen()
        resolution = screen.size() if screen else None
        resolution_text = f"{resolution.width()} × {resolution.height()}" if resolution else "Unavailable"
        system_l.addWidget(label(f"Display      {resolution_text}", "#CBD5E1", 11))
        row.addWidget(system)

        credits, credits_l = card("PROJECT")
        credits_l.addWidget(label("Designed for a future ESP32 + BNO055 glove.", "#CBD5E1", 12))
        credits_l.addWidget(label("Sensor values, battery status, and Bluetooth readings are simulated.", "#94A3B8", 11))
        credits_l.addWidget(label("© 2026 AirDraw", "#94A3B8", 11))
        row.addWidget(credits)
        layout.addLayout(row)
        layout.addStretch(1)
        self._add_page(page)

    # ---------- Device data, activity, and simulator updates ----------
    def add_activity(self, message: str, level: str, timestamp: float) -> None:
        time_text = datetime.fromtimestamp(timestamp).strftime("%H:%M:%S")
        line = f"●  {message}     {time_text}"
        self.home_feed.insertItem(0, line)
        self.home_feed.setCurrentRow(-1)
        if self.home_feed.count() > 30:
            self.home_feed.takeItem(self.home_feed.count() - 1)
        self.device_log.insertItem(0, f"{time_text}   {message}")
        if self.device_log.count() > 8:
            self.device_log.takeItem(self.device_log.count() - 1)
        color = {"green": "#22C55E", "amber": "#F59E0B", "cyan": "#4CC9F0"}.get(level, "#4CC9F0")
        item = self.home_feed.item(0)
        if item:
            item.setForeground(QColor(color))


    def _handle_gesture(self, state: SensorSnapshot) -> None:
        """Turn snapshot data into in-app gesture actions.

        detect() in gesture_processor is the single-sample classifier;
        this is the state machine around it: rising edges for buttons,
        a 0.3 s hold + hysteresis (re-arm below 15 deg) for tilts, so
        one tilt fires exactly once. Actions stay inside this app only:
        they do NOT yet move the real Windows cursor or send keys to
        PowerPoint/Paint. Mode is deliberately NOT handled here: the
        firmware packet (mode field) and simulator.set_button() already
        cycle the mode, and handling it here would double-cycle.
        """
        from .hardware import TILT_DEGREES

        buttons = {name: bool(state.buttons.get(name)) for name in self._gesture_prev_buttons}
        prev = self._gesture_prev_buttons
        rising = {k: buttons[k] and not prev[k] for k in buttons}
        now = time.monotonic()
        mode = state.mode

        if rising["Pause"]:
            if self._os_mouse_down:
                self.os_controller.mouse_up()
                self._os_mouse_down = False
            self._gesture_paused = not self._gesture_paused
            self.simulator.log(
                "Cursor paused (gesture)" if self._gesture_paused else "Cursor resumed (gesture)",
                "amber" if self._gesture_paused else "green",
            )

        if rising["Next"]:
            if mode == "Presentation":
                self.next_slide()
                if self._os_active():
                    self.os_controller.press_key("next")
            elif mode == "Media":
                self.simulator.log("Next track (gesture) · no media page yet", "cyan")
                if self._os_active():
                    self.os_controller.press_key("next_track")
            elif mode == "Shortcuts" and self._os_active():
                self.os_controller.press_key("next")
            else:
                self.simulator.log("Next button ignored outside Presentation/Media mode", "cyan")

        if mode == "Drawing":
            if buttons["Click"] and not self._gesture_drawing:
                if hasattr(self, "draw_toggle"):
                    self.draw_toggle.setChecked(True)
                self._gesture_drawing = True
                if self._os_active():
                    self.os_controller.mouse_down()
                    self._os_mouse_down = True
            elif not buttons["Click"] and self._gesture_drawing:
                if hasattr(self, "draw_toggle"):
                    self.draw_toggle.setChecked(False)
                self._gesture_drawing = False
                if self._os_mouse_down:
                    self.os_controller.mouse_up()
                    self._os_mouse_down = False
        else:
            if self._gesture_drawing:
                if hasattr(self, "draw_toggle"):
                    self.draw_toggle.setChecked(False)
                self._gesture_drawing = False
                if self._os_mouse_down:
                    self.os_controller.mouse_up()
                    self._os_mouse_down = False
            if rising["Click"]:
                if mode == "Media":
                    self.simulator.log("Play/Pause (gesture) · no media page yet", "cyan")
                    if self._os_active():
                        self.os_controller.press_key("play_pause")
                elif mode == "Cursor":
                    if self._os_active():
                        self.os_controller.click()
                    else:
                        self.simulator.log("Click (gesture) · no OS click yet", "cyan")
                elif mode == "Shortcuts" and self._os_active():
                    self.os_controller.press_key("enter")

        # Tilt: Presentation only, held 0.3 s, fire once, re-arm below 15 deg.
        if mode == "Presentation" and abs(state.roll) > TILT_DEGREES:
            if self._tilt_hold_start is None:
                self._tilt_hold_start = now
            elif not self._tilt_fired and self._tilt_armed and now - self._tilt_hold_start >= 0.3:
                if state.roll > 0:
                    self.next_slide()
                    if self._os_active():
                        self.os_controller.press_key("next")
                else:
                    self.previous_slide()
                    if self._os_active():
                        self.os_controller.press_key("previous")
                self._tilt_fired = True
                self._tilt_armed = False
        else:
            self._tilt_hold_start = None
            self._tilt_fired = False
            if abs(state.roll) < 15:
                self._tilt_armed = True

        self._gesture_prev_buttons = buttons

    def _os_active(self) -> bool:
        """OS control is on only with user opt-in AND a real glove."""
        return self.os_controller.active and self.simulator.hardware_mode

    def refresh(self, state: SensorSnapshot) -> None:
        self._handle_gesture(state)
        self._sample_counter += 1
        if self._sample_counter % 4 == 0:
            for key in ("roll", "pitch", "yaw", "accel_x", "accel_y", "accel_z"):
                values = self.history[key]
                values.append(float(getattr(state, key)))
                self.history[key] = values[-48:]
            self.history["battery"].append(state.battery_percent)
            self.history["battery"] = self.history["battery"][-20:]
            for key in ("roll", "pitch", "yaw"):
                self.home_sparklines[key].set_values(self.history[key])
            self.home_accel_spark.set_values(self.history["accel_z"])
            self.battery_spark.set_values(self.history["battery"])
            for key, value in zip(("X", "Y", "Z"), (state.gyro_x, state.gyro_y, state.gyro_z)):
                values = self.history[f"gyro_{key.lower()}"] if f"gyro_{key.lower()}" in self.history else []
                values.append(value)
                self.history[f"gyro_{key.lower()}"] = values[-48:]
                if key in self.gyro_sparks:
                    self.gyro_sparks[key].set_values(values)

        self.home_sensor_values["roll"].setText(f"{state.roll:+.1f}°")
        self.home_sensor_values["pitch"].setText(f"{state.pitch:+.1f}°")
        self.home_sensor_values["yaw"].setText(f"{state.yaw:.1f}°")
        self.home_battery.set_percent(state.battery_percent)
        runtime = BatteryManager.estimate_runtime(state.battery_percent)
        self.home_runtime.setText(f"{runtime} remaining")
        self.home_voltage.setText(f"{state.battery_voltage:.2f} V")
        self.home_quality.setValue(state.quality)
        self.home_mac.setText(state.mac_address)
        self.home_firmware.setText(state.firmware)
        self.home_connection_dot.setStyleSheet(f"color:{'#22C55E' if state.connected else '#EF4444'}")
        self.status_values["Current tool"].setText(state.tool)
        self.status_values["Current mode"].setText(state.mode)
        self.status_values["Link quality"].setText(f"{state.quality}%")
        self.status_values["Battery health"].setText(f"{state.battery_health:.0f}%" if state.battery_health is not None else "— (not measured)")
        self.home_hand.set_state(state.roll, state.pitch, state.buttons, state.mode)
        self.gesture_hand.set_state(state.roll, state.pitch, state.buttons, state.mode)
        for name, btn in self.gesture_buttons.items():
            btn.blockSignals(True)
            btn.setChecked(bool(state.buttons.get(name)))
            btn.blockSignals(False)

        self.device_status.setText(
            "Connected · Simulation mode" if state.connected else "Searching for AirDraw device…"
        )
        self.device_status.setStyleSheet(f"color:{'#22C55E' if state.connected else '#F59E0B'};font-weight:700")
        self.device_search.setText("Connected and streaming telemetry" if state.connected else "Searching nearby devices…")
        self.device_connect_button.setText("Reconnect device" if state.connected else "Searching…")
        self.device_connect_button.setEnabled(state.connected)
        for key in ("device_name", "mac_address", "firmware"):
            self.device_info[key].setText(str(getattr(state, key)))
        self.device_info["rssi"].setText(f"{state.rssi} dBm")
        self.device_quality.setValue(state.quality)
        self.device_rssi_value.setText(f"{state.rssi} dBm")
        bar_count = max(1, min(4, round(state.quality / 25)))
        for index, bar in enumerate(self.rssi_bars):
            bar.setStyleSheet(f"background:{'#4CC9F0' if index < bar_count else '#253342'};border-radius:3px")

        if hasattr(self, "cursor_preview") and not self._gesture_paused:
            cx, cy = self.cursor_controller.position(state.roll, state.pitch, self.cursor_preview.width(), self.cursor_preview.height())
            self.cursor_preview.set_position(cx / max(1, self.cursor_preview.width()), cy / max(1, self.cursor_preview.height()))
            self.cursor_coordinates.setText(f"X  {round(cx / max(1, self.cursor_preview.width()) * 100)}%     Y  {round(cy / max(1, self.cursor_preview.height()) * 100)}%")
            if self._os_active() and state.mode in ("Cursor", "Drawing"):
                self.os_controller.move_to_ratio(cx / max(1, self.cursor_preview.width()), cy / max(1, self.cursor_preview.height()))
        if hasattr(self, "draw_canvas") and not self._gesture_paused:
            self.draw_canvas.set_motion(state.roll, state.pitch, self.drawing_controller.active)

        if hasattr(self, "orientation_cube"):
            self.orientation_cube.set_orientation(state.roll, state.pitch, state.yaw)
            self.compass.set_yaw(state.yaw)
            self.heading_value.setText(f"{round(state.yaw % 360):03d}°")
            for key, value in zip(("roll", "pitch", "yaw"), (state.roll, state.pitch, state.yaw)):
                self.orientation_values[key].setText(f"{value:+.1f}°")
            for key, value in zip(("X", "Y", "Z"), (state.gyro_x, state.gyro_y, state.gyro_z)):
                self.gyro_values[key].setText(f"{value:+.0f}°/s")
        if hasattr(self, "battery_page_ring"):
            self.battery_page_ring.set_percent(state.battery_percent)
            self.battery_page_runtime.setText(f"Estimated runtime · {runtime}")
            self.battery_voltage_label.setText(f"{state.battery_voltage:.2f} V")
            self.battery_health_label.setText(f"{state.battery_health:.0f}%" if state.battery_health is not None else "— (not measured)")


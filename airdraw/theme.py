APP_STYLE = """
* { font-family: "Inter", "Segoe UI", sans-serif; }
QWidget { color: #F8FAFC; background: #0B0F14; font-size: 13px; }
QMainWindow { background: #0B0F14; }
QFrame#sidebar { background: #090D12; border-right: 1px solid #1C2530; }
QFrame#titlebar { background: #0D1219; border-bottom: 1px solid #1C2530; }
QFrame#card, QFrame.card { background: #131A23; border: 1px solid #202B38; border-radius: 14px; }
QFrame#panel { background: #1A2230; border: 1px solid #253344; border-radius: 12px; }
QLabel { background: transparent; }
QLabel.muted { color: #94A3B8; }
QLabel.eyebrow { color: #94A3B8; font-size: 10px; font-weight: 700; letter-spacing: 1.5px; }
QLabel.value { font-family: "Cascadia Code", "Consolas", monospace; font-size: 24px; font-weight: 600; }
QPushButton { color: #E5EDF5; background: #1A2230; border: 1px solid #263445; border-radius: 9px; padding: 9px 14px; }
QPushButton:hover { color: #4CC9F0; border-color: #4CC9F0; background: #192733; }
QPushButton:pressed { background: #223645; }
QPushButton#primary { color: #07151B; font-weight: 700; background: #4CC9F0; border: 0; }
QPushButton#primary:hover { background: #69D8F5; }
QPushButton#nav { text-align: left; background: transparent; border: 0; padding: 11px 14px; color: #94A3B8; }
QPushButton#nav:hover { color: #E8F8FC; background: #131C25; }
QPushButton#nav[active="true"] { color: #4CC9F0; background: #13232C; border-left: 3px solid #4CC9F0; }
QLineEdit, QComboBox, QSpinBox { color: #F8FAFC; background: #0D131A; border: 1px solid #293747; border-radius: 8px; padding: 8px; }
QComboBox QAbstractItemView { background: #131A23; selection-background-color: #1A3542; }
QSlider::groove:horizontal { height: 4px; background: #283442; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #4CC9F0; border-radius: 2px; }
QSlider::handle:horizontal { width: 14px; margin: -5px 0; border-radius: 7px; background: #F8FAFC; border: 2px solid #4CC9F0; }
QCheckBox { spacing: 8px; color: #CBD5E1; }
QCheckBox::indicator { width: 17px; height: 17px; border: 1px solid #425164; border-radius: 5px; background: #101720; }
QCheckBox::indicator:checked { background: #4CC9F0; border-color: #4CC9F0; }
QScrollArea { border: 0; background: transparent; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 2px; }
QScrollBar::handle:vertical { background: #334155; border-radius: 4px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QProgressBar { border: 0; border-radius: 4px; background: #222D39; text-align: center; color: #F8FAFC; }
QProgressBar::chunk { border-radius: 4px; background: #4CC9F0; }
"""

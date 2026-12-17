from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from airdraw.main_window import AirDrawWindow
from airdraw.theme import APP_STYLE


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("AirDraw")
    app.setOrganizationName("AirDraw")
    app.setStyleSheet(APP_STYLE)

    window = AirDrawWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

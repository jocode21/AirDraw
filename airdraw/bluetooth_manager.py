from __future__ import annotations

from PySide6.QtCore import QObject, Signal


class BluetoothManager(QObject):
    """Future BLE adapter contract. The hardware is not built yet.

    Keep the `updated` / `activity` signal contract compatible with
    `SensorSimulator` so the UI can switch data sources without being rewritten.
    """

    updated = Signal(object)
    activity = Signal(str, str, float)

    def connect_device(self) -> None:
        raise NotImplementedError("BLE hardware transport will be implemented when the glove is available.")

    def disconnect_device(self) -> None:
        raise NotImplementedError("BLE hardware transport will be implemented when the glove is available.")

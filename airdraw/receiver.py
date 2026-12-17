"""Desktop receiver for the real AirDraw glove — Serial and BLE UART.

This module has NO Qt dependency, so it can be tested without PySide6.
It is deliberately Qt-safe by design: receiver threads never touch the
UI. They only put raw JSON lines into a queue. The UI (main_window.py)
drains that queue on a QTimer in the main thread and calls
``simulator.update_from_packet(line)`` there.

Transports (both send the SAME JSON as firmware/AirDraw_Glove.ino):
  Serial — USB cable. Easiest first test. Needs: pip install pyserial
  BLE    — BLE UART (Nordic UUIDs). Needs: pip install bleak
           (Windows: use the desktop .exe built after installing
           requirements-hardware.txt, see README.)

Install only what you use:
  pip install pyserial        # Serial only
  pip install bleak           # BLE only

If the optional library is missing, creating that receiver raises a
clear ReceiverError instead of crashing the app at import time.
"""

from __future__ import annotations

import queue
import threading

# BLE UART (Nordic) UUIDs — must match firmware/AirDraw_Glove.ino.
BLE_SERVICE_UUID = "6E400001-B5A3-F393-E0A9-E50E24DCCA9E"
BLE_TX_UUID = "6E400003-B5A3-F393-E0A9-E50E24DCCA9E"  # glove -> PC (notify)
BLE_RX_UUID = "6E400002-B5A3-F393-E0A9-E50E24DCCA9E"  # PC -> glove (unused)
BLE_DEVICE_NAME = "AirDraw"


class ReceiverError(Exception):
    """Raised when a receiver cannot start (missing library, bad port, no device)."""


class _BaseReceiver:
    """Queue-based receiver. Subclasses only implement _run()."""

    def __init__(self) -> None:
        self.lines: queue.Queue[str] = queue.Queue()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.error: str | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=3)

    def _run(self) -> None:  # pragma: no cover - implemented by subclasses
        raise NotImplementedError

    def drain(self, callback) -> int:
        """Call callback(line) for every queued line. Returns count.

        Call this from the UI thread (e.g. a QTimer), never from the
        receiver thread, so update_from_packet runs on the main thread.
        Bad lines are skipped here; the hardware parser in hardware.py
        validates the rest and raises ValueError for bad JSON.
        """
        count = 0
        while True:
            try:
                line = self.lines.get_nowait()
            except queue.Empty:
                return count
            line = line.strip()
            if line.startswith("{"):
                try:
                    callback(line)
                except ValueError:
                    pass  # Bad packet: skip it, keep the stream alive.
                count += 1


def _split_buffer(buffer: bytearray) -> list[str]:
    """Extract complete lines from a byte buffer, in place.

    Also handles BLE notifications that arrive as one complete JSON
    packet with no trailing newline (firmware notify path).
    """
    out: list[str] = []
    while b"\n" in buffer:
        line, _, rest = buffer.partition(b"\n")
        del buffer[: len(buffer) - len(rest)]
        text = line.decode("utf-8", errors="ignore").strip()
        if text:
            out.append(text)
    text = bytes(buffer).decode("utf-8", errors="ignore").strip()
    if text.startswith("{") and text.endswith("}"):
        out.append(text)
        buffer.clear()
    return out


class SerialReceiver(_BaseReceiver):
    """USB Serial receiver. `serial_obj` is for tests only."""

    def __init__(self, port: str, baud: int = 115200, serial_obj=None) -> None:
        super().__init__()
        self.port = port
        self.baud = baud
        self._serial_obj = serial_obj

    def _run(self) -> None:
        try:
            if self._serial_obj is not None:
                ser = self._serial_obj
            else:
                try:
                    import serial  # pyserial, lazy so import never fails without it
                except ImportError as exc:
                    raise ReceiverError(
                        "pyserial is not installed. Run: pip install pyserial"
                    ) from exc
                ser = serial.Serial(self.port, self.baud, timeout=0.2)
        except ReceiverError:
            self.error = "pyserial is not installed. Run: pip install pyserial"
            return
        except Exception as exc:  # bad port, permission, unplugged
            self.error = f"Could not open serial port {self.port}: {exc}"
            return
        try:
            while not self._stop.is_set():
                try:
                    raw = ser.readline()
                except Exception:
                    break
                if not raw:
                    continue
                text = raw.decode("utf-8", errors="ignore").strip()
                if text.startswith("{"):
                    self.lines.put(text)
        finally:
            try:
                ser.close()
            except Exception:
                pass


class BleReceiver(_BaseReceiver):
    """BLE UART receiver via bleak. `address` overrides name scan."""

    def __init__(self, address: str | None = None) -> None:
        super().__init__()
        self.address = address

    def _run(self) -> None:
        try:
            import asyncio

            from bleak import BleakClient, BleakScanner
        except ImportError:
            self.error = "bleak is not installed. Run: pip install bleak"
            return
        try:
            asyncio.run(self._connect_and_stream(BleakClient, BleakScanner))
        except Exception as exc:
            if not self.error:
                self.error = f"BLE connection failed: {exc}"

    async def _connect_and_stream(self, BleakClient, BleakScanner) -> None:
        device = None
        if self.address:
            device = await BleakScanner.find_device_by_address(self.address)
        else:
            device = await BleakScanner.find_device_by_name(BLE_DEVICE_NAME)
        if device is None:
            self.error = (
                f"BLE device '{BLE_DEVICE_NAME}' not found. "
                "Check the glove is powered, advertising, and in range."
            )
            return
        buffer = bytearray()

        def _on_notify(_sender, data: bytes) -> None:
            buffer.extend(data)
            for line in _split_buffer(buffer):
                self.lines.put(line)

        async with BleakClient(device) as client:
            await client.start_notify(BLE_TX_UUID, _on_notify)
            while not self._stop.is_set():
                import asyncio as _asyncio

                await _asyncio.sleep(0.1)
            await client.stop_notify(BLE_TX_UUID)


def create_receiver(transport: str, **kwargs) -> _BaseReceiver:
    """Create (but do not start) a receiver. transport: 'serial' or 'ble'."""
    transport = transport.lower()
    if transport == "serial":
        if "port" not in kwargs:
            raise ReceiverError("Serial receiver needs a port, e.g. COM3 or /dev/ttyUSB0")
        return SerialReceiver(**kwargs)
    if transport == "ble":
        return BleReceiver(**kwargs)
    raise ReceiverError(f"Unknown transport '{transport}'. Use 'serial' or 'ble'.")

from __future__ import annotations


class BatteryManager:
    @staticmethod
    def estimate_runtime(percent: float) -> str:
        minutes = round(max(0, percent) * 2.95)
        return f"{minutes // 60}h {minutes % 60:02d}m"

    @staticmethod
    def voltage_for_level(percent: float) -> float:
        return 3.35 + max(0, min(100, percent)) / 100 * 0.75

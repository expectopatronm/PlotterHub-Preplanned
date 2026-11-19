"""Lightweight Raspberry Pi CPU and memory telemetry."""

import threading
from pathlib import Path

_PROC_STAT = Path("/proc/stat")
_PROC_MEMINFO = Path("/proc/meminfo")
_lock = threading.Lock()
_last_cpu: tuple[int, int] | None = None


def _cpu_times() -> tuple[int, int]:
    values = [int(value) for value in _PROC_STAT.read_text().splitlines()[0].split()[1:]]
    return sum(values), values[3] + (values[4] if len(values) > 4 else 0)


def _memory() -> dict[str, float]:
    values = {}
    for line in _PROC_MEMINFO.read_text().splitlines():
        key, raw = line.split(":", 1)
        values[key] = int(raw.split()[0])
    total = values["MemTotal"]
    available = values.get("MemAvailable", values.get("MemFree", 0))
    swap_total = values.get("SwapTotal", 0)
    swap_free = values.get("SwapFree", 0)
    return {
        "memory_percent": round((total - available) / total * 100, 1),
        "swap_percent": round((swap_total - swap_free) / swap_total * 100, 1)
        if swap_total else 0.0,
    }


def snapshot() -> dict[str, float | None]:
    """Return whole-system CPU, memory, and swap utilization percentages."""
    global _last_cpu
    try:
        current = _cpu_times()
        with _lock:
            previous, _last_cpu = _last_cpu, current
        cpu = None
        if previous is not None:
            total_delta = current[0] - previous[0]
            idle_delta = current[1] - previous[1]
            if total_delta > 0:
                cpu = round((total_delta - idle_delta) / total_delta * 100, 1)
        return {"cpu_percent": cpu, **_memory()}
    except (OSError, ValueError, IndexError, KeyError, ZeroDivisionError):
        return {"cpu_percent": None, "memory_percent": None, "swap_percent": None}

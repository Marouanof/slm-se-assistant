"""Resource guard for a CPU-only, low-RAM host.

The documented runtime envelope is: one model at a time, sequential requests,
`num_ctx=8192`, a 3.0 GiB free-RAM floor (docs/implementation.md §1.6, §5.8).
This module enforces the free-RAM floor and serialises generation.
"""

from __future__ import annotations

import asyncio
import os
from datetime import datetime, timezone
from pathlib import Path

import psutil

from errors import LLMError

RAM_GUARD_GIB = float(os.environ.get("RAM_GUARD_GIB", "3.0"))

# One generation at a time — the 3B Q4_K_M needs ≈2.6 GiB resident.
_single_flight = asyncio.Lock()


def single_flight() -> asyncio.Lock:
    return _single_flight


def free_ram_gib() -> float:
    return psutil.virtual_memory().available / 2**30


def check_ram() -> None:
    """Raise MODEL_OVERLOADED when free RAM is below the guard (§5.7, §5.8)."""
    if free_ram_gib() < RAM_GUARD_GIB:
        raise LLMError("MODEL_OVERLOADED", "free RAM below guard", 503, retry_after_ms=3000)


def _read_temp_c() -> float:
    """Best-effort CPU temperature from `/sys/class/thermal` (0 when unavailable)."""
    try:
        for zone in sorted(Path("/sys/class/thermal").glob("thermal_zone*")):
            raw = (zone / "temp").read_text().strip()
            value = float(raw)
            return round(value / 1000.0, 1) if value > 1000 else round(value, 1)
    except (OSError, ValueError):
        pass
    return 0.0


def _read_power_w() -> float:
    """No GPU and no calibrated power sensor: report 0 (the documented fallback, §5.4)."""
    return 0.0


def cpu_stats() -> dict:
    """CPU/RAM telemetry reported under the frozen GPU-stat keys (§5.4)."""
    vm = psutil.virtual_memory()
    total_gib = vm.total / 2**30
    return {
        "vramUsed": round(vm.used / 2**30, 1),
        "vramTotal": round(total_gib, 1),
        "utilPct": int(psutil.cpu_percent(interval=0.1)),
        "tempC": _read_temp_c(),
        "powerW": _read_power_w(),
        "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }

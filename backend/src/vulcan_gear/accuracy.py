"""Flank tolerances of ISO 1328-1:2013 in micrometres."""

from __future__ import annotations

import math


def _rounded(v: float) -> float:
    """To whole micrometres, below 10 to halves and below 5 to tenths; halves go up."""
    steps = 1 if v > 10 else 2 if v > 5 else 10
    return math.floor(v * steps + 0.5 + 1e-9) / steps


def tolerances(d: float, b: float, mn: float, grade: int) -> dict[str, float]:
    """Single pitch, total pitch, profile (total, form, slope), helix (total, form, slope), runout."""
    step = math.sqrt(2) ** (grade - 5)
    pitch = 0.002 * d + 0.55 * math.sqrt(d) + 0.7 * mn + 12
    ff, fh = 0.55 * mn + 5, 0.4 * mn + 0.001 * d + 4
    hf = 0.07 * math.sqrt(d) + 0.45 * math.sqrt(b) + 4
    hh = 0.05 * math.sqrt(d) + 0.35 * math.sqrt(b) + 4
    raw = {
        "fpt": 0.001 * d + 0.4 * mn + 5, "Fp": pitch, "Fa": math.hypot(ff, fh), "ffa": ff, "fHa": fh,
        "Fb": math.hypot(hf, hh), "ffb": hf, "fHb": hh, "Fr": 0.9 * pitch,
    }  # fmt: skip
    return {k: _rounded(v * step) for k, v in raw.items()}

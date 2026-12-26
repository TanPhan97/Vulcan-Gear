"""What the measurements of a made gear say about it.

A printed or milled part differs from the drawing in two ways that add up: every surface lies a little further out
(`offset`, mm, measured across the axis; positive: too much material), and the whole part is a little too large
(`scale`). Two different measurements separate them, one alone is taken as an offset.
"""

from __future__ import annotations

import math
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .design import Design, design, gear_values
from .drives import Sprocket
from .gear import Gear, over_pins
from .model import Project
from .tooth import GearError

ROUND = ("external", "internal", "pulley", "sprocket")
MOST = 0.25  # of the module: a larger difference is a slip of the pen or another gear
STEP = 1e-4


class Measured(BaseModel):
    """Millimetres, 0: not measured."""

    model_config = ConfigDict(allow_inf_nan=False)

    span: float = Field(0.0, ge=0, le=5000)
    over_pins: float = Field(0.0, ge=0, le=5000)
    da: float = Field(0.0, ge=0, le=5000)
    bore: float = Field(0.0, ge=0, le=5000)  # of a ring gear: its outside diameter


def nominal(d: Design, g: Gear) -> dict[str, float]:
    """What can be measured on this gear, and what it should be."""
    if g.shape not in ROUND or g.worm or g.bevel or d.project.kind == "worm":
        return {}
    v = gear_values(g, d.project)
    out = {k: v[k] for k in ("span", "over_pins", "da") if v.get(k)}
    if g.shape == "internal":
        return out | ({"bore": v["outer"]} if v.get("outer") else {})
    # a D-shaped bore or one with a keyway still has its round part
    return out | ({"bore": g.spec.bore} if g.bore else {})


def _size(d: Design, g: Gear, key: str, target: float, offset: float, scale: float) -> float:
    """The measurement of a gear with these errors. `target`: without them."""
    ring, grown = g.shape == "internal", target * (1 + scale)
    if key == "da":
        return grown + (-2 if ring else 2) * offset
    if key == "bore":
        return grown + (2 if ring else -2) * offset
    if key == "span":
        return grown + 2 * offset * math.cos(math.asin(math.sin(g.beta) * math.cos(g.alpha)))
    if isinstance(g, Sprocket):  # the rollers lie on the bottom of their seats
        return grown + 2 * offset - scale * g.chain.roller
    # the pin keeps its size
    pin = gear_values(g, d.project)["pin"] / (1 + scale)
    thicker = 2 * offset / math.cos(g.alpha_t) * math.cos(g.beta) / (1 + scale)  # normal, at the pitch circle
    m = over_pins(g, pin, thicker)
    if not m:
        raise GearError("The measuring pin does not touch the flanks: choose another one")
    return m[1] * (1 + scale)


def check(p: Project, n: int, m: Measured) -> dict[str, Any]:
    d = design(p)
    g = d.gears[min(max(n, 1), len(d.gears)) - 1]
    want = nominal(d, g)
    module = g.pitch / math.pi
    rows = []
    for key, target in want.items():
        got = getattr(m, key)
        if not got:
            continue
        if abs(got - target) > max(MOST * module, 0.03 * target):
            raise GearError("The measurement {got} mm is too far from {want} mm: check it", got=got,
                            want=round(target, 3))
        rows.append((key, target, got))
    v = gear_values(g, d.project)
    limits = {k: [v[low], v[high]] for k, low, high in
              (("span", "span_min", "span_max"), ("over_pins", "pins_min", "pins_max")) if low in v and high in v}
    out: dict[str, Any] = {"nominal": want, "limits": {k: sorted(q) for k, q in limits.items()},
                           "deviation": {k: got - target for k, target, got in rows}}
    if not rows:
        return out
    offset = scale = 0.0
    both = len(rows) > 1
    for _ in range(6):
        # least squares; the scale counts in units of the radius, so that both unknowns are lengths
        at = [_size(d, g, k, t, offset, scale) for k, t, _ in rows]
        by = [((_size(d, g, k, t, offset + STEP, scale) - now) / STEP,
               (_size(d, g, k, t, offset, scale + STEP / g.ra) - now) / STEP)
              for (k, t, _), now in zip(rows, at, strict=True)]
        off = [got - now for (*_, got), now in zip(rows, at, strict=True)]
        a11, a12, a22 = (sum(q[i] * q[k] for q in by) for i, k in ((0, 0), (0, 1), (1, 1)))
        b1, b2 = (sum(e * q[i] for e, q in zip(off, by, strict=True)) for i in (0, 1))
        det = a11 * a22 - a12**2
        both = both and det > 0.02 * a11 * a22
        if both:
            offset, scale = offset + (b1 * a22 - b2 * a12) / det, scale + (b2 * a11 - b1 * a12) / det / g.ra
        else:
            offset += b1 / a11
    misfit = max(abs(got - _size(d, g, k, t, offset, scale)) for k, t, got in rows)
    out |= {"offset": offset, "scale": scale, "separated": both, "misfit": misfit}
    return out | _backlash(d, g, offset, scale)


def _backlash(d: Design, g: Gear, offset: float, scale: float) -> dict[str, float]:
    """Circumferential backlash with a gear that is as calculated, and with one that has the same errors."""
    for mesh in d.meshes:
        parts = [d.placed[mesh.a].part, d.placed[mesh.b].part]
        if g.index not in parts or mesh.kind not in ("external", "internal") or "alpha_w" not in mesh.values:
            continue
        aw = math.radians(mesh.values["alpha_w"])

        def lost(q: Gear, aw: float = aw) -> float:
            """Of the play along the line of action."""
            # the flank of a scaled gear moves by its radius of curvature at the pitch point
            r = q.rb / math.cos(aw) * math.sin(aw)
            return 2 * (offset + (-r if q.shape == "internal" else r) * scale)

        a, b = (d.gears[i - 1] for i in parts)
        own, both = lost(g), lost(a) + lost(b)
        k = math.cos(g.alpha_t)
        jt = mesh.values["jt"]
        return {"jt": jt, "jt_one": jt - own / k, "jt_both": jt - both / k}
    return {}

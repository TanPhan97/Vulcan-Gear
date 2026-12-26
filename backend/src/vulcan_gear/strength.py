"""Strength of the teeth after ISO 6336 (method B for the stresses, C for the dynamic factor; factors that only
a test can give are left at 1).

`cylinder` keeps every intermediate value: the Word report shows them (report.py). Not a proof for a
safety-relevant drive: loads, mesh misalignment and material data are what the user typed.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any

from .curves import Arc
from .design import Design, Mesh, design
from .drives import CHAINS, bore_reach
from .model import GearSpec, LoadStep, Project
from .tooth import GearError, inv, inverse_inv


@dataclass(frozen=True)
class Curve:
    """Life factor: (cycles / N) ** steep up to these cycles and ** flat beyond, never above `most`.
    Beyond it falls to 0.85 at 10 billion cycles; 1.0 would need the best lubrication and manufacture."""

    cycles: float
    steep: float
    most: float
    flat: float
    least: float = 0.85

    def at(self, n: float) -> float:
        v = (self.cycles / n) ** (self.steep if n <= self.cycles else self.flat)
        return min(max(v, self.least), self.most)

    def cycles_at(self, y: float) -> float:
        """The other way round: how many cycles are allowed when the stress needs this life factor."""
        if y > self.most:
            return 0.0
        if y <= self.least:
            return math.inf
        return self.cycles * y ** (-1 / (self.steep if y >= 1 else self.flat))


_MILD = Curve(3e6, 0.0587, 1.6, 0.02)
_FLANK = Curve(5e7, 0.0756, 1.6, 0.0307)
_PLASTIC = Curve(1e7, 0.1, 2.0, 0.1, 0.0)  # limits for 10 million cycles, no endurance limit
# flank ZN and root YN after ISO 6336-2 and -3
LIFE = {
    "hard": (_FLANK, Curve(3e6, 0.115, 2.5, 0.02)),  # case-hardened
    "soft": (_FLANK, Curve(3e6, 0.16, 2.5, 0.02)),  # quenched and tempered
    "nitrided": (Curve(2e6, 0.0876, 1.3, 0.0191), _MILD),
    "mild": (_FLANK, _MILD),  # steel below 800 MPa
    "plastic": (_PLASTIC, _PLASTIC),
}


@dataclass(frozen=True)
class Material:
    name: str
    e: float  # MPa
    nu: float
    sh: float  # sigma H lim, MPa
    sf: float  # sigma F lim, MPa (nominal, without the stress correction factor 2 of the test gear)
    life: str  # key of LIFE
    estimate: bool = False  # no standard gives these numbers


MATERIALS = {
    "c45": Material("C45, quenched and tempered", 206000, 0.3, 555, 215, "soft"),
    "42crmo4": Material("42CrMo4, quenched and tempered", 206000, 0.3, 770, 310, "soft"),
    "42crmo4n": Material("42CrMo4, nitrided", 206000, 0.3, 1000, 370, "nitrided"),
    "16mncr5": Material("16MnCr5, case-hardened", 206000, 0.3, 1500, 430, "hard"),
    "18crnimo7": Material("18CrNiMo7-6, case-hardened", 206000, 0.3, 1500, 500, "hard"),
    "304": Material("Stainless steel 304", 193000, 0.3, 380, 140, "mild", True),
    "cusn12": Material("Bronze CuSn12", 95000, 0.35, 350, 100, "soft", True),
    "7075": Material("Aluminium 7075-T6", 71000, 0.33, 250, 80, "soft", True),
    "pom": Material("POM", 2800, 0.35, 50, 25, "plastic", True),
    "pa66": Material("PA66, conditioned", 1700, 0.4, 45, 22, "plastic", True),
    "pa12": Material("PA12, SLS or MJF print", 1650, 0.4, 25, 12, "plastic", True),
    "pacf": Material("PA-CF, FDM print", 6000, 0.38, 30, 15, "plastic", True),
    "pla": Material("PLA, FDM print", 3000, 0.36, 20, 10, "plastic", True),
    "petg": Material("PETG, FDM print", 1900, 0.38, 18, 9, "plastic", True),
    "abs": Material("ABS, FDM print", 2100, 0.37, 18, 9, "plastic", True),
}


def material(s: GearSpec) -> Material:
    if s.material == "custom":
        return Material("Custom", s.modulus or 206000, 0.33, s.sigma_h, s.sigma_f, "soft", True)
    return MATERIALS.get(s.material, MATERIALS["c45"])


@dataclass(frozen=True)
class Wheel:
    z: float
    x: float
    da: float
    d: float
    k: float = 0.0


# ISO 6336-1 method C: K1 by accuracy grade, for spur and for helical gears
K1 = {3: (2.1, 1.9), 4: (3.9, 3.5), 5: (7.5, 6.7), 6: (14.9, 13.3), 7: (26.8, 23.9), 8: (39.1, 34.8),
      9: (52.8, 47.0), 10: (76.6, 68.2), 11: (102.6, 91.4)}  # fmt: skip


def root(w: Wheel, mn: float, al: float, be: float, eps_a: float, hfp: float, rho: float) -> dict[str, float]:
    """Form factor YF and stress correction factor YS, load at the outer point of single contact.
    Lengths as multiples of the module, angles in degrees."""
    bb = math.asin(math.sin(be) * math.cos(al))
    zn = w.z / (math.cos(bb) ** 2 * math.cos(be))
    ean = max(eps_a / math.cos(bb) ** 2, 1.0)
    e = math.pi / 4 - hfp * math.tan(al) - (1 - math.sin(al)) * rho / math.cos(al)
    g = rho - hfp + w.x
    h = 2 / zn * (math.pi / 2 - e) - math.pi / 3
    t = math.pi / 6
    for _ in range(100):
        t = t - (t - 2 * g / zn * math.tan(t) + h) / (1 - 2 * g / zn / math.cos(t) ** 2)
    sfn = zn * math.sin(math.pi / 3 - t) + math.sqrt(3) * (g / math.cos(t) - rho)
    rf = rho + 2 * g * g / (math.cos(t) * (zn * math.cos(t) ** 2 - 2 * g))
    dn = zn
    dbn, dan = dn * math.cos(al), dn + (w.da - w.d) / mn
    inner = math.sqrt((dan / 2) ** 2 - (dbn / 2) ** 2) - math.pi * math.cos(al) * (ean - 1)
    den = 2 * math.hypot(inner, dbn / 2)
    aen = math.acos(dbn / den)
    ge = (math.pi / 2 + 2 * w.x * math.tan(al)) / zn + inv(al) - inv(aen)
    afe = aen - ge
    hfe = ((math.cos(ge) - math.sin(ge) * math.tan(afe)) * den - zn * math.cos(math.pi / 3 - t)
           - (g / math.cos(t) - rho)) / 2
    if min(hfe, rf, sfn) <= 0:
        raise ValueError("no tooth root as the method means it")
    yf = 6 * hfe * math.cos(afe) / (sfn**2 * math.cos(al))
    arm, qs = sfn / hfe, sfn / (2 * rf)
    ys = (1.2 + 0.13 * arm) * qs ** (1 / (1.21 + 2.3 / arm))
    return {"zn": zn, "ean": ean, "sfn": sfn, "hfe": hfe, "rf": rf, "afe": math.degrees(afe), "yf": yf, "ys": ys,
            "e": e, "g": g, "h": h, "theta": math.degrees(t), "den": den, "aen": math.degrees(aen),
            "ge": math.degrees(ge), "rho": rho, "dan": dan}


def ring_root(w: Wheel, mn: float, al: float, be: float, eps_a: float, df: float, rho: float) -> dict[str, float]:
    """The same for the teeth of a ring gear, whose root is the rounding `rho` between flank and root circle `df`.
    Critical section where the tangent of the rounding makes 60 degrees with the middle of the tooth."""
    bb = math.asin(math.sin(be) * math.cos(al))
    zn = w.z / (math.cos(bb) ** 2 * math.cos(be))
    ean = max(eps_a / math.cos(bb) ** 2, 1.0)
    dbn, dan, dfn = zn * math.cos(al), zn + (w.da - w.d) / mn, zn + (df - w.d) / mn
    psi = (math.pi / 2 - 2 * w.x * math.tan(al)) / zn - inv(al)  # half a tooth at the base circle
    dc = dfn - 2 * rho  # centre of the rounding: on the flank's involute, moved by rho
    ac = math.acos(dbn / dc)
    psc = psi + inv(ac) + 2 * rho / dbn
    sfn = dc * math.sin(psc) - rho
    out = math.sqrt((dan / 2) ** 2 - (dbn / 2) ** 2) + math.pi * math.cos(al) * (ean - 1)
    den = 2 * math.hypot(out, dbn / 2)
    aen = math.acos(dbn / den)
    afe = psi + math.tan(aen)
    hfe = (dc * math.cos(psc) + math.sqrt(3) * rho - dbn / math.cos(afe)) / 2
    if min(hfe, rho, sfn) <= 0 or math.degrees(afe) > 60 or den > dfn:
        raise ValueError("no tooth root as the method means it")
    yf = 6 * hfe * math.cos(afe) / (sfn**2 * math.cos(al))
    arm, qs = sfn / hfe, sfn / (2 * rho)
    ys = (1.2 + 0.13 * arm) * qs ** (1 / (1.21 + 2.3 / arm))
    return {"zn": zn, "ean": ean, "sfn": sfn, "hfe": hfe, "rf": rho, "afe": math.degrees(afe), "yf": yf, "ys": ys,
            "den": den, "aen": math.degrees(aen), "rho": rho, "dan": dan, "dfn": dfn, "psi": math.degrees(psi),
            "dc": dc, "ac": math.degrees(ac), "psc": math.degrees(psc)}


def rim_factor(back: float, h: float, mn: float, ring: bool) -> float:
    """YB. `back`: material behind the teeth, `h`: tooth height."""
    if ring:
        return 1.0 if back >= 3.5 * mn else 1.15 * math.log(8.324 * mn / max(back, 0.01 * mn))
    return 1.0 if back >= 1.2 * h else 1.6 * math.log(2.242 * h / max(back, 0.01 * h))


THIN = {False: 0.5, True: 1.75}  # below: sR / h, for a ring sR / mn, that the factor does not cover


def _life(m: Material, cycles: float) -> tuple[float, float]:
    """ZN and YN. The report shows the same formulas."""
    n = max(cycles, 1.0)
    flank, foot = LIFE[m.life]
    return flank.at(n), foot.at(n)


TABLE, SPUR_LIMIT, HELICAL_LIMIT = 0, 1, 2


def _sharing(helical: bool, hard: bool, grade: int, line: float, eps_an: float, zeps: float,
             ye: float) -> tuple[float, float, int]:
    """KH alpha and KF alpha by method C (ISO 6336-1:1996/Cor.1:1998, table 7), and where they come from."""
    if line > 100 or grade <= 5:
        n = grade - (0 if hard else 1)  # without hardening one grade may be coarser
        rows = {7: 1.1, 8: 1.2, 9: 1.4} if helical else {8: 1.1, 9: 1.2}
        if n <= 9:
            return rows.get(n, 1.0), rows.get(n, 1.0), TABLE
    if helical:
        k = max(eps_an, 1.4)
        return k, k, HELICAL_LIMIT
    return max(1 / zeps**2, 1.2), max(1 / ye, 1.2), SPUR_LIMIT


def _single(w1: Wheel, w2: Wheel, at: float, aw: float, eps_a: float, eps_b: float,
            ring: bool) -> tuple[float, float, float, float]:
    """M1 and M2, ZB and ZD: the flank stress at the inner point of single contact of each gear, compared with
    the one at the pitch point."""
    t1, t2 = (math.sqrt((w.da / (w.d * math.cos(at))) ** 2 - 1) for w in (w1, w2))
    s1, s2 = 2 * math.pi / w1.z, 2 * math.pi / w2.z * (-1 if ring else 1)
    more = max(eps_a, 1.0) - 1
    m1 = math.tan(aw) / math.sqrt((t1 - s1) * (t2 - more * s2))
    m2 = 1.0 if ring else math.tan(aw) / math.sqrt((t2 - s2) * (t1 - more * s1))
    e = min(eps_b, 1.0)
    return m1, m2, max(m1 - e * (m1 - 1), 1.0), 1.0 if ring else max(m2 - e * (m2 - 1), 1.0)


def cylinder(p: Project, w1: Wheel, w2: Wheel, b: float, ft: float, v: float, eps_a: float, eps_b: float,
             aw: float, mats: tuple[Material, Material], cycles: tuple[float, float], ring: bool,
             mn: float, kg: float = 1.0, both_ways: tuple[bool, bool] = (False, False),
             heights: tuple[float, float] = (0.0, 0.0), backs: tuple[float, float] = (math.inf, math.inf),
             ring_form: tuple[float, float] = (0.0, 0.0)) -> dict[str, float]:
    """One pair. `ft` N at the reference circle of gear 1, `v` m/s; angles in radians. `kg`: load sharing of
    planets; `both_ways`: the teeth of this gear are bent to both sides in turn. `heights` of the teeth (0: KF beta
    = KH beta), `backs`: material behind them, `ring_form`: root diameter and rounding of a ring gear."""
    al, be = math.radians(p.pressure_angle), math.radians(p.helix_angle)
    at = math.atan(math.tan(al) / math.cos(be))
    bb = math.asin(math.sin(be) * math.cos(al))
    u = w2.z / w1.z
    load = p.load
    line = max(load.ka * kg * ft / b, 100.0)
    spur, helical = K1[min(max(p.quality, 3), 11)]
    e = min(eps_b, 1.0)
    k1, k2 = spur + (helical - spur) * e, 0.0193 + (0.0087 - 0.0193) * e
    m1, m2 = mats
    speed = v * w1.z / 100 * math.sqrt(u * u / (1 + u * u))
    k3 = 2.0 if speed <= 0.2 else max(2.071 - 0.357 * speed, 1.0)
    kv = 1 + (k1 / line + k2) * speed * k3
    ze = math.sqrt(1 / (math.pi * ((1 - m1.nu**2) / m1.e + (1 - m2.nu**2) / m2.e)))
    zh = math.sqrt(2 * math.cos(bb) * math.cos(aw) / (math.cos(at) ** 2 * math.sin(aw)))
    ea = max(eps_a, 1.0)
    zeps = math.sqrt((4 - ea) / 3 * (1 - e) + e / ea)
    zb = 1 / math.sqrt(math.cos(be))
    ean = max(eps_a / math.cos(bb) ** 2, 1.0)
    ye = 0.25 + 0.75 / ean
    yb = max(1 - e * min(math.degrees(be), 30) / 120, 0.75)
    hard = any(m.life in ("hard", "nitrided") for m in mats)
    kha, kfa, how = _sharing(be > 1e-9, hard, p.quality, load.ka * kg * ft / b, ean, zeps, ye)
    slim = max(b / max(heights), 3.0) if min(heights) > 0 and not load.crowned else 0.0
    nf = slim**2 / (1 + slim + slim**2) if slim else 1.0
    kfb = load.kb**nf
    sign = -1 if ring else 1
    d1 = w1.d
    s0 = zh * ze * zeps * zb * math.sqrt(ft / (d1 * b) * (u + sign) / u)
    big1, big2, inner1, inner2 = _single(w1, w2, at, aw, eps_a, eps_b, ring)
    pitch = s0 * math.sqrt(load.ka * kg * kv * load.kb * kha)
    sh = pitch * max(inner1, inner2)
    out = {"ft": ft, "v": v, "b": b, "u": u, "d1": d1, "mn": mn, "k1": k1, "k2": k2, "k3": k3, "kv": kv, "ze": ze,
           "zh": zh, "zeps": zeps, "zbeta": zb, "kha": kha, "kfa": kfa, "sh0": s0, "sh": sh, "yeps": ye,
           "ybeta": yb, "eps_a": eps_a, "eps_b": eps_b, "alpha_w": math.degrees(aw), "beta_b": math.degrees(bb),
           "alpha_t": math.degrees(at), "line": line, "speed": speed, "da1": w1.da, "da2": w2.da,
           "z1": w1.z, "z2": w2.z, "x1": w1.x, "x2": w2.x, "d2": w2.d,
           "kg": kg, "share": how, "kfb": kfb, "nf": nf, "slim": slim, "tall": max(heights),
           "m1": big1, "m2": big2, "zb1": inner1, "zb2": inner2}
    for i, (w, m, n, inner, both) in enumerate(((w1, m1, cycles[0], inner1, both_ways[0]),
                                                (w2, m2, cycles[1], inner2, both_ways[1])), 1):
        zn, yn = _life(m, n)
        yd = BOTH_WAYS if both else 1.0
        out |= {f"n{i}": n, f"zn{i}": zn, f"yn{i}": yn, f"shlim{i}": m.sh, f"sflim{i}": m.sf, f"e{i}": m.e,
                f"yd{i}": yd, f"sh{i}": pitch * inner, f"SH{i}": m.sh * zn / (pitch * inner) if sh else math.inf}
        if ring and i == 2:
            try:
                r = ring_root(w, mn, al, be, eps_a, ring_form[0], ring_form[1] / mn)
            except ValueError:
                continue  # sharp corner in the root: the flanks can still be judged
        else:
            r = root(w, mn, al, be, eps_a, p.dedendum, min(p.fillet, _largest_tip(p)))
        h, back = heights[i - 1], backs[i - 1]
        rim = rim_factor(back, h, mn, ring and i == 2) if h else 1.0
        if rim != 1:
            out |= {f"back{i}": back, f"h{i}": h}
        out[f"yb{i}"] = rim
        # no contact ratio factor: the form factor already has the load at the outer point of single contact
        sf = ft / (b * mn) * r["yf"] * r["ys"] * yb * rim * load.ka * kg * kv * kfb * kfa
        out |= {f"{k}_{i}": x for k, x in r.items()}
        out |= {f"sf{i}": sf, f"SF{i}": 2 * m.sf * yd * yn / sf if sf else math.inf}
    return out


BOTH_WAYS = 0.7  # of the root limit, for idlers and planets


def _uneven(planets: int) -> float:
    """More than three planets do not share the load by themselves (class rules based on ISO 6336)."""
    return {4: 1.2, 5: 1.3}.get(planets, 1.0 if planets < 4 else 1.4)


def _both_ways(d: Design, i: int) -> bool:
    """Is gear i driven by one gear and does it drive another one? Its teeth are then bent to both sides."""
    if d.project.kind == "planetary":
        return d.placed[i].part == 2
    if d.project.kind != "train":
        return False
    near: dict[int, list[int]] = {}
    for m in d.meshes:
        near.setdefault(m.a, []).append(m.b)
        near.setdefault(m.b, []).append(m.a)
    # the power comes in at gear 1 and runs outwards
    shafts = [(k, n.to - 1) for k, n in enumerate(d.project.train) if n.link == "shaft"]
    reached, todo, driven = {0}, [0], set()
    while todo:
        k = todo.pop()
        for q in near.get(k, []):
            if q not in reached:
                reached.add(q)
                driven.add(q)
                todo.append(q)
        for a, b in shafts:
            for q in ((b,) if a == k else (a,) if b == k else ()):
                if q not in reached:
                    reached.add(q)
                    todo.append(q)
    return i in driven and len(near.get(i, [])) > 1


def _largest_tip(p: Project) -> float:
    al = math.radians(p.pressure_angle)
    flat = math.pi / 4 - p.dedendum * math.tan(al)
    return max(flat / (1 / math.cos(al) - math.tan(al)), 0.01)


def _force(d: Design, m: Mesh) -> tuple[float, float, float, float]:
    """Tangential force (N) at the reference circle of the pinion of a mesh, pitch line speed (m/s)
    and load cycles of both gears."""
    p, load = d.project, d.project.load
    g1, g2, a, b = d.gear(m.a), d.gear(m.b), d.placed[m.a], d.placed[m.b]
    n, share = load.speed, 1.0
    if p.kind == "planetary":
        share = p.planets
        torque = load.torque / share
        first = d.placed[0]
        drive = d.gears[0] if first.spin else d.gears[2]
        ft = 2000 * torque / (2 * drive.r)
        carrier = d.placed[1].orbit
        w1, w2 = abs(a.spin - carrier), abs(b.spin - carrier)
        c1 = share if a.part == 1 else 1
        c2 = share if b.part == 3 else 1
    else:
        w1, w2 = abs(a.spin), abs(b.spin) if m.kind != "rack" else 0.0
        torque = load.torque / w1 if w1 else 0.0
        ft = 2000 * torque / (2 * g1.r)
        c1 = c2 = 1
    v = math.pi * 2 * g1.r * w1 * n / 60000
    per_hour = 60 * n * load.hours
    second = w2 * c2 if m.kind != "rack" else w1 / max(g2.z, 1)
    return ft, v, w1 * c1 * per_hour, second * per_hour


LOOSE = ("belt", "chain", "spline")  # no teeth in rolling contact: other methods
CHAIN_SAFETY = 7.0  # usual static safety against the breaking load


def _verdict(kind: str, v: dict[str, float]) -> bool | None:
    """None: there is a number, but only the maker of belt or shaft knows its limit."""
    return v["chain_s"] >= CHAIN_SAFETY if kind == "chain" else None


def _loose(d: Design, m: Mesh) -> dict[str, float]:
    load, g1 = d.project.load, d.gear(m.a)
    ft = 2000 * load.torque / (2 * g1.r)
    out = {"ft": ft, "v": math.pi * 2 * g1.r * load.speed / 60000}
    if m.kind == "spline":
        g2, v = d.gear(m.b), m.values
        dm = g1.ra + g2.ra
        # three quarters of the teeth carry
        area = 0.75 * g1.z * v["bearing_h"] * v["bearing_l"]
        return {"ft": 2000 * load.torque / dm, "dm": dm,
                "pressure": 2000 * load.torque * load.ka / (dm * area)}
    out["t2"] = load.torque * m.values["ratio"]
    if m.kind == "chain":
        return out | {"chain_s": CHAINS[d.project.chain].breaking / (ft * load.ka) if ft else math.inf}
    return out | {"force_w": ft * load.ka / m.values["belt_width"]}


def check(d: Design) -> list[dict[str, Any]]:
    """One entry for every different pair of parts in mesh."""
    out, seen = [], set()
    for m in d.meshes:
        g1, g2 = d.gear(m.a), d.gear(m.b)
        key = (g1.index, g2.index)
        if key in seen:
            continue
        seen.add(key)
        entry = {"parts": list(key), "kind": m.kind, "values": {}, "ok": None}
        with_error = False
        try:
            values, steps = rated(d, m)
        except (ValueError, ZeroDivisionError, GearError, OverflowError):
            values, steps, with_error = {}, [], True  # tooth proportions far outside of what the method covers
        load = d.project.load
        entry["values"] = {k: (round(v, 6) if math.isfinite(v) else 1e9) for k, v in values.items()}
        entry["failed"] = with_error
        entry["steps"] = [{k: round(v, 6) for k, v in s.items()} for s in steps]
        entry["thin"] = any(f"back{i}" in values and values[f"back{i}"] < THIN[ring] * (
            values["mn"] if ring else values[f"h{i}"]) for i, ring in ((1, False), (2, m.kind == "internal")))
        if values:
            entry["ok"] = _verdict(m.kind, values) if m.kind in LOOSE else all(
                v >= (load.safety_h if k.startswith("SH") else load.safety_f)
                              for k, v in values.items() if k in ("SH1", "SH2", "SF1", "SF2"))
        out.append(entry)
    return out


SPECTRUM = ("ft", "v", "n1", "n2", "sh1", "sh2", "sf1", "sf2")


def levels(d: Design) -> list[tuple[LoadStep, Design]]:
    """The levels of the load spectrum that wear the teeth: the share in % of the life, and the set under the load of
    this level alone."""
    load = d.project.load
    total = sum(s.share for s in load.spectrum)
    out = []
    for s in load.spectrum:
        if s.share > 0 and s.torque > 0 and s.speed > 0:
            part = load.model_copy(update={"torque": load.torque * s.torque / 100, "speed": load.speed * s.speed / 100,
                                           "hours": load.hours * s.share / total, "spectrum": []})
            out.append((s.model_copy(update={"share": s.share / total * 100}),
                        replace(d, project=d.project.model_copy(update={"load": part}))))
    return out


def heaviest(every: list[dict[str, float]]) -> int:
    return max(range(len(every)), key=lambda k: max(every[k].get("sf1", 0.0), every[k].get("sf2", 0.0)))


def rated(d: Design, m: Mesh) -> tuple[dict[str, float], list[dict[str, float]]]:
    """Stresses and safeties of a pair, and the levels of its load spectrum, if it has one.

    With a spectrum the stresses are those of the heaviest level. The safety S is the number that all stresses can
    be multiplied with until the damage n / N of all levels adds up to 1 (Palmgren and Miner, as in ISO 6336-6);
    the life factor that belongs to it takes the place of the one from the cycles."""
    parts = levels(d)
    if not parts or m.kind in LOOSE:
        return _one(d, m), []
    every = [_one(at, m) for _, at in parts]
    out = dict(every[heaviest(every)])
    for i, g in ((1, d.gear(m.a)), (2, d.gear(m.b))):
        curves = dict(zip(("h", "f"), LIFE[material(g.spec).life], strict=True))
        for k, curve in curves.items():
            stress, limit = f"s{k}{i}", f"s{k}lim{i}"
            if stress not in out or not out[stress]:
                continue
            allowed = out[limit] * ((2 * out.get(f"yd{i}", 1.0)) if k == "f" else 1.0)
            big = max(v[stress] for v in every)
            out[stress] = big
            low, high = 0.0, curve.most * allowed / big
            for _ in range(80):
                s = (low + high) / 2
                need = [(v[f"n{i}"], curve.cycles_at(s * v[stress] / allowed)) for v in every]
                damage = sum(n / most if most else math.inf for n, most in need if n)
                low, high = (s, high) if damage <= 1 else (low, s)
            out[f"S{k.upper()}{i}"] = low
            out[f"{'z' if k == 'h' else 'y'}n{i}"] = low * big / allowed
        if f"n{i}" in out:
            out[f"n{i}"] = sum(v[f"n{i}"] for v in every)
    if "sh1" in out:
        out["sh"] = max(out["sh1"], out["sh2"])
    steps = [{"torque": s.torque, "speed": s.speed, "share": s.share}
             | {k: v[k] for k in SPECTRUM if k in v} for (s, _), v in zip(parts, every, strict=True)]
    return out, steps


def _backs(g: Any) -> tuple[float, float]:
    """Tooth height, and the material behind the teeth."""
    h = abs(g.ra - g.rf)
    if g.shape in ("internal", "rack"):
        return h, g.spec.rim
    inner = max([bore_reach(g.spec), *(math.hypot(*o.c) + o.r for o in g.holes if isinstance(o, Arc))])
    return h, g.rf - inner


def _one(d: Design, m: Mesh) -> dict[str, float]:
    g1, g2 = d.gear(m.a), d.gear(m.b)
    if m.kind in LOOSE:
        return _loose(d, m)
    mats = material(g1.spec), material(g2.spec)
    ft, v, n1, n2 = _force(d, m)
    q = m.system
    if m.kind == "worm":
        return _worm(d, m, mats[1], n2)
    if m.kind == "bevel":  # virtual spur gears at the middle of the face width
        b1, b2 = g1.bevel, g2.bevel
        assert b1 and b2
        mid = 1 - b1.face / 2 / b1.cone
        mm = b1.m * mid * math.cos(g1.beta)
        wheels = [Wheel(b.z / math.cos(b.delta), g.x, 2 * b.tip * mid, 2 * b.rv * mid) for g, b in ((g1, b1), (g2, b2))]
        return cylinder(q, wheels[0], wheels[1], 0.85 * b1.face, ft / mid, v * mid, m.values["eps_a"],
                        0.85 * m.values["eps_b"], g1.alpha_t, mats, (n1, n2), False, mm)
    b = min(g1.spec.width, g2.spec.width)
    at = g1.alpha_t
    w1 = Wheel(g1.z, g1.x, 2 * g1.ra, 2 * g1.r)
    if m.kind == "rack":
        z = 1e5
        dd = z * g1.mn / math.cos(g1.beta)
        w2 = Wheel(z, 0.0, dd + 2 * g2.ra, dd)
        aw = at
    else:
        w2 = Wheel(g2.z, g2.x, 2 * g2.ra, 2 * g2.r)
        aw = math.radians(m.values["alpha_w"])
    (h1, back1), (h2, back2) = _backs(g1), _backs(g2)
    form = (0.0, 0.0)
    if m.kind == "internal":
        assert g2.space
        rounding = g2.space.root[0]
        assert isinstance(rounding, Arc)
        form = 2 * g2.rf, rounding.r if len(g2.space.root) > 1 else 0.0
    return cylinder(q, w1, w2, b, ft, v, m.values["eps_a"], m.values["eps_b"], aw, mats, (n1, n2),
                    m.kind == "internal", g1.mn, _uneven(d.project.planets) if d.project.kind == "planetary" else 1.0,
                    (_both_ways(d, m.a), _both_ways(d, m.b)), (h1, h2), (back1, back2), form)


def _worm(d: Design, m: Mesh, wheel: Material, cycles: float) -> dict[str, float]:
    """Root of the wheel teeth, power loss and self-locking; the wear of the flanks is not covered."""
    p, g1, g2 = d.project, d.gear(m.a), d.gear(m.b)
    load = p.load
    eff = m.values["efficiency"] / 100
    i = m.values["ratio"]
    t2 = load.torque * i * eff
    ft2 = 2000 * t2 / (2 * g2.r)
    lead = math.radians(m.values["lead_angle"])
    slide = math.pi * 2 * g1.r * load.speed / 60000 / math.cos(lead)
    r = root(Wheel(g2.z, g2.x, 2 * g2.ra, 2 * g2.r), g2.mn, g2.alpha, g2.beta, 1.0, m.system.dedendum,
             min(m.system.fillet, _largest_tip(m.system)))
    b = min(g2.spec.width, 2 * math.sqrt(max(g1.ra**2 - g1.r**2, 0.0)))  # what the worm covers
    sf = ft2 / (b * g2.mn) * r["yf"] * r["ys"] * load.ka
    yn = _life(wheel, cycles)[1]
    power = 2 * math.pi * load.speed / 60 * load.torque
    return {"ft": ft2, "t2": t2, "v": slide, "b": b, "sf2": sf, "SF2": 2 * wheel.sf * yn / sf if sf else math.inf,
            "efficiency": eff * 100, "loss": power * (1 - eff), "n2": cycles, "yn2": yn, "sflim2": wheel.sf,
            "mn": g2.mn, "locking": float(math.tan(lead) <= load.friction / math.cos(math.radians(p.pressure_angle)))
            } | {f"{k}_2": x for k, x in r.items()}  # fmt: skip


MODULES = [0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 1, 1.25, 1.5, 1.75, 2, 2.25, 2.5, 2.75, 3, 3.5, 4, 4.5, 5, 6, 7, 8,
           9, 10, 12, 14, 16, 20, 25]


def smallest_module(p: Project) -> float | None:
    """The first standard module that passes, with the tooth numbers and widths as they are."""
    if p.kind in LOOSE:
        return None
    p = p.model_copy(update={"center_mode": "auto", "load": p.load.model_copy(update={"on": True})})
    for m in MODULES:
        try:
            d = design(p.model_copy(update={"module": m}))
        except GearError:
            continue
        results = check(d)
        if results and all(r["ok"] for r in results) and not any(i.to_dict()["level"] == "error" for i in d.issues):
            return m
    return None


__all__ = ["CHAIN_SAFETY", "LIFE", "LOOSE", "MATERIALS", "check", "inverse_inv", "smallest_module"]

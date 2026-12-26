"""Random projects through every calculation and export, on several cores: finds crashes and endless ones.

    uv run python tools/fuzz.py [seconds] [first seed]

A GearError is an answer. Anything else, a number that is not finite, or more than SLOW seconds is reported."""

import json
import math
import os
import random
import sys
import tempfile
import time
import traceback
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from pathlib import Path

from vulcan_gear.drives import BELTS, CHAINS

SLOW = 6.0


def project(seed: int) -> dict:
    r = random.Random(seed)
    wild = r.random() < 0.35  # the limits of the fields, else what somebody would type

    def pick(usual: list, low: float, high: float) -> float:
        if not wild or r.random() < 0.6:
            return r.choice(usual)
        return r.choice([low, high, round(math.exp(r.uniform(math.log(max(low, 1e-3)), math.log(max(high, 1e-2)))), 3)])

    def gear(teeth: list) -> dict:
        return {
            "teeth": int(max(1, pick(teeth, 1, 1000))), "shift": r.choice([0, 0, 0, 0.3, -0.3, 0.5, 1.2, -1]),
            "width": max(pick([2, 5, 10, 10, 20, 40], 0.01, 2000), 0.01),
            "bore_type": r.choice(["none", "round", "round", "keyway", "dcut"]),
            "bore": pick([0, 3, 6, 8, 12], 0, 5000),
            "key": r.random() < 0.4, "hub_diameter": r.choice([0, 0, 10, 14, 25]), "hub_length": r.choice([0, 3, 8]),
            "rim": pick([2, 5, 8], 0.01, 2000), "chamfer": r.choice([0, 0, 0.2, 0.5, 3]),
            "holes": r.choice([0, 0, 0, 4, 6, 60]), "hole_diameter": r.choice([0, 2, 4]),
            "material": r.choice(["c45", "42crmo4", "pom", "custom", "nothing"]),
            "flange": r.choice(["none", "front", "back", "both"]), "flange_width": r.choice([0, 0, 1, 200]),
            "flange_diameter": r.choice([0, 0, 0, 30, 5000]), "color": r.choice(["", "#3388cc"]),
        }

    kind = r.choice(["single", "external", "internal", "rack", "planetary", "train", "worm", "bevel", "belt", "chain",
                     "spline"])
    small, large = [10, 14, 17, 20, 25], [30, 40, 52, 80]
    p = {
        "kind": kind, "module": max(pick([0.3, 0.5, 1, 1, 2, 3], 0.05, 100), 0.05),
        "pressure_angle": r.choice([20, 20, 14.5, 25, 10, 35]),
        "helix_angle": r.choice([0, 0, 15, 30, 45, 60]), "hand": r.choice(["left", "right"]),
        "herringbone": r.random() < 0.2, "addendum": r.choice([1, 1, 1, 0.8, 1.5, 0.3]),
        "dedendum": r.choice([1.25, 1.25, 1.4, 0.4, 2]), "fillet": r.choice([0.38, 0.25, 0, 0.6]),
        "backlash": r.choice([0, 0, 0.05, 5]), "tip_shortening": r.random() < 0.7,
        "center_mode": r.choice(["auto", "auto", "fixed"]), "center": r.choice([0, 30, 31, 10000]),
        "gear1": gear([1, 2, 3, 4] if kind == "worm" else small),
        "gear2": gear(large if kind != "planetary" else [12, 15, 18, 24]),
        "gear3": gear(large), "planets": r.choice([1, 2, 3, 3, 4, 12]), "ring_teeth": r.choice([0, 0, 0, 60, 1000]),
        "fixed": r.choice(["ring", "sun", "carrier"]), "worm_diameter": r.choice([0, 0, 12, 2000]),
        "quality": r.randint(1, 11), "thick_upper": r.choice([0, -20, -5000]), "thick_lower": r.choice([0, -50, -5000]),
        "pin": r.choice([0, 0, 2, 200]),
        "gear4": gear(small), "carrier": r.random() < 0.5, "throated": r.random() < 0.5,
        "belt": r.choice(list(BELTS)), "chain": r.choice(list(CHAINS)), "loop": r.choice([0, 0, 0, 80, 121, 5000]),
        "wished": r.choice([0, 0, 100, 400, 10000]), "belt_width": r.choice([0, 0, 6, 1000]),
        "spline_diameter": pick([12, 20, 30, 50], 0.1, 2000), "spline_teeth": r.choice([0, 0, 0, 18, 500]),
        "load": {"on": r.random() < 0.7, "torque": pick([0.1, 1, 10], 0, 1e7),
                 "speed": pick([10, 100, 1500], 0, 200000), "crowned": r.random() < 0.3, "spectrum": [
                     {"torque": pick([20, 100, 160], 0, 500), "speed": pick([50, 100], 0, 500),
                      "share": pick([1, 10, 50], 0, 1e6)} for _ in range(r.choice([0, 0, 1, 3, 12]))]},
    }  # fmt: skip
    if kind == "train":
        n = r.choice([1, 2, 3, 5, 24 if wild else 6])
        p["train"] = [gear(small + large) | {
            "link": "free" if i == 0 else r.choice(["mesh", "mesh", "mesh", "shaft", "free"]),
            "to": r.randint(1, max(i, 1)),
            "shape": r.choice(["external"] * 5 + ["internal"]), "angle": r.choice([0, 45, -90, 180]),
            "x": r.choice([0, 50]), "z": r.choice([0, 12]), "module": r.choice([0, 0, 0.8])} for i in range(n)]
    return p


def finite(x: object, at: str = "") -> str:
    if isinstance(x, float):
        return "" if math.isfinite(x) else at
    items = x.items() if isinstance(x, dict) else enumerate(x) if isinstance(x, list | tuple) else ()
    return next((found for k, v in items if (found := finite(v, f"{at}.{k}"))), "")


def run(seed: int) -> tuple[int, str, str, float]:
    from vulcan_gear import datasheet, export, report, strength
    from vulcan_gear.design import design, to_dict
    from vulcan_gear.drawing import write_dxf
    from vulcan_gear.model import Project
    from vulcan_gear.tooth import GearError

    p = Project(**project(seed))
    r = random.Random(seed)
    lang = r.choice(["en", "vi"])
    options = export.DrawingOptions(
        views=r.sample(["front", "back", "left", "right", "top", "bottom", "section"], r.randint(1, 7)),
        gear=r.choice([0, 0, 1, 2, 4]), teeth=r.choice(["true", "simple"]), angle=r.choice(["first", "third"]),
    )
    step, start, slowest, answer = "design", time.perf_counter(), ("", 0.0), "ok"
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder)
        steps = [
            ("design", lambda: design(p)),
            ("to_dict", lambda: to_dict(design(p))),
            ("preview", lambda: export.preview(p, options, lang)),
            ("dxf", lambda: write_dxf(export.sheet(p, options.options(p, lang)), out / "a.dxf")),
            ("suggest", lambda: strength.smallest_module(p)),
            ("report", lambda: report.build(p, lang, ["note"], None)),
            ("docx", lambda: report.write_docx(report.build(p, lang, [], None), p, out / "a.docx")),
            ("xlsx", lambda: datasheet.write_xlsx(p, lang, out / "a.xlsx")),
            ("pdf", lambda: datasheet.write_pdf(p, lang, out / "a.pdf")),
        ]
        for step, f in steps:
            t = time.perf_counter()
            try:
                result = f()
                if step == "to_dict":
                    json.dumps(result)
                    if bad := finite(result):
                        return seed, f"{step}: not finite {''.join(c for c in bad if not c.isdigit())}", p.kind, 0
            except GearError as e:
                answer = f"GearError {e.text}"
                if step in ("design", "to_dict"):
                    break
                if step != "suggest":
                    return seed, f"{step}: {answer}", p.kind, 0
            except Exception as e:  # noqa: BLE001 - that is what is looked for
                last = traceback.extract_tb(e.__traceback__)[-1]
                own = [f for f in traceback.extract_tb(e.__traceback__) if "vulcan_gear" in f.filename][-1]
                return (seed, f"{step}: {type(e).__name__} {str(e)[:90]} @ {Path(own.filename).name}:{own.lineno} "
                              f"({Path(last.filename).name})", p.kind, 0)  # fmt: skip
            took = time.perf_counter() - t
            if took > slowest[1]:
                slowest = (step, took)
            if took > SLOW:
                return seed, f"SLOW {step}", p.kind, took
    return seed, answer, p.kind, time.perf_counter() - start


def main() -> None:
    seconds, seed = float(sys.argv[1]) if len(sys.argv) > 1 else 40.0, int(sys.argv[2]) if len(sys.argv) > 2 else 0
    workers = max((os.cpu_count() or 4) - 4, 1)
    end, seen, first = time.time() + seconds, Counter(), {}
    with ProcessPoolExecutor(workers) as pool:
        waiting = set()
        while waiting or time.time() < end:
            while time.time() < end and len(waiting) < 2 * workers:
                waiting.add(pool.submit(run, seed))
                seed += 1
            done, waiting = wait(waiting, return_when=FIRST_COMPLETED)
            for f in done:
                s, what, kind, took = f.result()
                key = what if what.startswith(("ok", "GearError")) else f"!! {what}"
                seen[key] += 1
                first.setdefault(key, (s, kind, round(took, 1)))
    for key, n in seen.most_common():
        print(f"{n:6} {key}   e.g. {first[key]}")
    print("projects", sum(seen.values()), "next seed", seed)


if __name__ == "__main__":
    main()

r"""Calculation report for Word: every number of a design with the formula it comes from.

A formula is written once, in LaTeX (omml.py). The report shows the formula, the same formula with the
numbers in it, and the result, as native Word equations. The formula is also evaluated and compared
with what the design itself calculated: `Report.mismatches` lists differences, the tests want none.
"""

from __future__ import annotations

import io
import logging
import math
import os
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from copy import copy
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from . import __version__
from .accuracy import _rounded, tolerances
from .design import Design, Gear, Mesh, design, gear_values, system_of, tip_thickness
from .drawing import Options, sheet
from .drives import BELTS, CHAINS, Carrier, Pulley, Sprocket
from .gear import over_pins, span
from .model import Project
from .omml import Node, Value, Values, equation, evaluate, filled, number, parse
from .strength import (
    CHAIN_SAFETY,
    LIFE,
    LOOSE,
    SPUR_LIMIT,
    TABLE,
    THIN,
    Curve,
    _force,
    _one,
    heaviest,
    levels,
    material,
    rated,
)
from .throat import ThroatedWheel
from .words import Lang, fmt, gear_name, kind_name, w

log = logging.getLogger(__name__)


# --- content -------------------------------------------------------------------------------------

@dataclass
class Head:
    level: int
    text: str
    new_page: bool = False


@dataclass
class Para:
    text: str
    style: str = ""  # "", note, bullet, good, bad


@dataclass
class Formula:
    lines: list[list[Node]]
    number: int | str = 0  # 0: without a number


@dataclass(frozen=True)
class Link:
    text: str
    url: str


@dataclass
class Table:
    header: list[str]
    rows: list[list[str | Node | Link]]
    widths: list[float] = field(default_factory=list)  # cm


@dataclass
class Picture:
    image: Any  # PNG, or the Sheet of a drawing
    width: float  # cm
    text: str


Block = Head | Para | Formula | Table | Picture

# Symbols inside of sentences and table cells: the letters after the first one go below the line
_SYMBOL = re.compile(r"""(?<![^\W_])(?:
    ([zxdnTiatbqN])([1-4]|12|34) | (d)([abfwBm][12]?) | (h)([af]P?|Fe) | (c)(P)
    | ([αρ])(fP|[Pntz]|wt|Fen) | ([mp])([nxtz]) | (F)([tarpαβ]|bt) | (f)(p) | (K)(A|V|γ|[HF][αβ])
    | (Z)([HEBDWβε]|NT) | (Y)([FSBβ]|NT) | (S)([HF][12]?) | (σ)([HF](?:lim|0)?) | (ε)([αβγ]) | (β)(b)
    | (W)(k) | (M)(dK) | (E)(sn[si][12]?) | (j)([bw]?[nt]) | (s)(R|Fn) | (z)([ev])
    )(?![^\W_]|\.\d)""", re.X)


def pieces(text: str) -> list[tuple[str, bool]]:
    """"tip diameter da1" -> [("tip diameter d", False), ("a1", True)]."""
    text = re.sub(r"(?<![^\s(/])-(?=\d)", "−", text)
    out, at = [], 0
    for m in _SYMBOL.finditer(text):
        n = next(i for i in range(1, len(m.groups()) + 1, 2) if m[i])
        out += [(text[at:m.end(n)], False), (m[n + 1], True)]
        at = m.end()
    return [*out, (text[at:], False)] if at < len(text) or not out else out


_NUMBER = re.compile(r"[+−–-]?\d.{0,14}|[–-]?")


def numeric(rows: list[list[Any]], column: int) -> bool:
    """Numbers stand on the right, unless most of the column is text."""
    cells = [r[column] for r in rows if isinstance(r[column], str)]
    return column > 0 and 2 * sum(bool(_NUMBER.fullmatch(c)) for c in cells) > len(cells)


def _wide(n: Node | None) -> float:
    """Rough width in letters."""
    if n is None:
        return 0
    if n.kind in ("num", "id", "sign", "text"):
        return len(n.text) * (1.6 if n.kind == "sign" and n.text in "=+−·≈≤≥" else 1)
    if n.kind == "frac":
        return max(_wide(n.parts[0]), _wide(n.parts[1])) + 0.5
    if n.kind == "script":
        return _wide(n.parts[0]) + 0.7 * max(_wide(n.parts[1]), _wide(n.parts[2]))
    return sum(_wide(p) for p in n.parts) + {"paren": 1, "sqrt": 1.5}.get(n.kind, 0) + len(n.text) * (n.kind == "fn")


class Report:
    def __init__(self, lang: Lang) -> None:
        self.lang = lang
        self.blocks: list[Block] = []
        self.values = Values()
        self.mismatches: list[str] = []
        self._count: int | str = 0
        self._heads = [0, 0]

    def t(self, en: str, vi: str) -> str:
        return vi if self.lang == "vi" else en

    def head(self, en: str, vi: str, level: int = 1) -> None:
        if level == 1:
            self._heads = [self._heads[0] + 1, 0]
            n = f"{self._heads[0]}."
        else:
            self._heads[1] += 1
            n = f"{self._heads[0]}.{self._heads[1]}."
        self.blocks.append(Head(level, f"{n} {self.t(en, vi)}"))

    def say(self, en: str, vi: str, style: str = "") -> None:
        self.blocks.append(Para(self.t(en, vi), style))

    def set(self, symbol: str, v: float, unit: str = "", shown: str = "") -> None:
        self.values[symbol] = Value(v, unit, shown)

    def _result(self, v: float, unit: str) -> list[Node]:
        nodes = [parse(number(v))]
        if unit == "°":
            nodes.append(Node("sign", "°"))
        elif unit:
            nodes.append(Node("text", f"\u2009{unit}"))
        return nodes

    def known(self, *symbols: str) -> None:
        """a = 1 mm; b = 2 mm; ..."""
        line: list[Node] = []
        lines = [line]
        for i, s in enumerate(symbols):
            v = self.values[s]
            shown = [parse(v.shown)] if v.shown else self._result(v.v, v.unit)
            item = [parse(s), Node("sign", "="), *shown]
            if i:
                line.append(Node("sign", ";\u2003"))
                if sum(map(_wide, [*line, *item])) > 60:
                    line = []
                    lines.append(line)
            line += item
        self.blocks.append(Formula(lines))

    def eq(self, symbol: str, formula: str, unit: str = "", check: float | None = None, *, en: str = "", vi: str = "",
           rounded: float | None = None, implicit: bool = False, plain: bool = False) -> float:
        """`check`: the value of the design, which has to agree. `implicit`: the symbol is on both sides.
        `plain`: the numbers are not put in."""
        if en:
            self.say(en + ":", vi + ":")
        tree = parse(formula)
        if implicit:
            assert check is not None
            self.set(symbol, check, unit)
        v = evaluate(tree, self.values)
        if unit == "°":
            v = math.degrees(v)
        if check is not None:
            if abs(v - check) > 1e-6 * max(abs(check), abs(v), 1e-3):
                self.mismatches.append(f"{symbol} = {formula}: {v} instead of {check}")
            v = check
        self.set(symbol, v, unit)
        same = Node("sign", "=")
        first = [parse(symbol), same, tree]
        inside = filled(tree, self.values)
        second = [same, inside] if inside != tree and not plain and not implicit else []
        last = [same, *self._result(v, unit)]
        if rounded is not None:
            last += [Node("sign", "≈"), *self._result(rounded, unit)]
        lines: list[list[Node]] = []
        for part in (first, second, last):
            if lines and sum(map(_wide, [*lines[-1], *part])) <= 74:
                lines[-1] += part
            elif part:
                lines.append(list(part))
        self.blocks.append(Formula(lines, self._next()))
        return v

    def _next(self) -> int | str:
        """The number of the next formula."""
        assert isinstance(self._count, int)
        self._count += 1
        return self._count

    def table(self, header: list[str], rows: list[list[Any]], widths: list[float] | None = None) -> None:
        self.blocks.append(Table(header, rows, widths or []))


# --- the calculation -----------------------------------------------------------------------------

class _Calc:
    def __init__(self, d: Design, lang: Lang) -> None:
        self.d, self.p, self.r, self.lang = d, d.project, Report(lang), lang
        self.brief = False  # without the values for measuring and the tolerances
        self.steps: list[dict[str, float]] = []  # load spectrum of the pair that is being checked
        self.whole: dict[str, float] = {}  # its safeties
        self.names = [gear_name(self.p.kind, g.shape, g.index, g.worm, lang, getattr(g.spec, "name", ""))
                      for g in d.gears]

    def name(self, i: int) -> str:
        return self.names[i - 1]

    def meshes(self) -> list[Mesh]:
        """One of each pair of parts."""
        seen, out = set(), []
        for m in self.d.meshes:
            key = (self.d.placed[m.a].part, self.d.placed[m.b].part)
            if key not in seen:
                seen.add(key)
                out.append(m)
        return out

    def pair(self, m: Mesh) -> tuple[Gear, Gear, str, str]:
        a, b = self.d.gear(m.a), self.d.gear(m.b)
        return a, b, str(a.index), str(b.index)

    # inputs

    def inputs(self) -> None:
        r, p, t = self.r, self.p, self.r.t
        r.head("Input data", "Dữ liệu đầu vào")
        rows: list[list[str | Node]] = []

        def row(symbol: str, label: str, value: str, unit: str = "") -> None:
            rows.append([label, parse(symbol) if symbol else "", value, unit])

        row("", t("Gear type", "Loại bộ truyền"), kind_name(p, self.lang))
        if p.kind in ("belt", "chain"):
            self._loop_inputs(row)
        elif p.kind == "spline":
            row("m", "Module", fmt(p.module), "mm")
            row("d_B", t("Reference diameter", "Đường kính danh nghĩa"), fmt(p.spline_diameter), "mm")
            row("\\alpha_n", t("Pressure angle", "Góc áp lực"), fmt(p.pressure_angle), "°")
            row("j_t", t("Circumferential backlash", "Khe hở cạnh răng theo chu vi"), fmt(p.backlash), "mm")
        else:
            self._gear_inputs(row)
        r.table([t("Quantity", "Đại lượng"), t("Symbol", "Ký hiệu"), t("Value", "Giá trị"), t("Unit", "Đơn vị")],
                rows, [8, 2.8, 3.8, 1.9])

        header = [t("Gear", "Bánh răng"), t("Teeth", "Số răng"), "x", t("Face width (mm)", "Bề rộng (mm)"),
                  t("Bore (mm)", "Lỗ trục (mm)"), t("Material", "Vật liệu")]
        rows = []
        for g in self.d.gears:
            s = g.spec
            bore = "–" if s.bore_type == "none" or not s.bore or g.shape in ("internal", "rack") else fmt(s.bore)
            name = f"m_{s.material}" if f"m_{s.material}" in _materials() else "m_c45"
            plain = g.shape in ("pulley", "sprocket", "carrier")
            rows.append([self.name(g.index), "–" if g.shape == "carrier" else str(g.z),
                         "–" if plain else fmt(0 if g.worm else g.x), fmt(s.width), bore, w(name, self.lang)])
        r.table(header, rows, [3.6, 1.8, 1.8, 2.7, 2.6, 4.0])

    def _loop_inputs(self, row: Callable[..., None]) -> None:
        p, t = self.p, self.r.t
        if p.kind == "belt":
            b = BELTS[p.belt]
            row("", t("Belt profile", "Loại đai"), p.belt.upper())
            row("p", t("Pitch", "Bước răng"), fmt(b.pitch), "mm")
            row("u", t("Pitch line above the tip of the pulley teeth", "Đường trung hoà cao hơn đỉnh răng puli"),
                fmt(b.pld, 4), "mm")
            depths = sorted({g.belt.depth for g in self.d.gears if isinstance(g, Pulley)})
            row("h_g", t("Depth of the groove", "Chiều sâu rãnh răng"), " / ".join(fmt(h) for h in depths), "mm")
        else:
            c = CHAINS[p.chain]
            row("", t("Chain ISO 606", "Loại xích ISO 606"), p.chain.upper())
            row("p", t("Pitch", "Bước xích"), fmt(c.pitch), "mm")
            row("d_r", t("Roller diameter", "Đường kính con lăn"), fmt(c.roller), "mm")
            row("b_1", t("Width between the inner plates", "Bề rộng giữa hai má trong"), fmt(c.inside), "mm")
            row("F_B", t("Breaking load", "Lực phá hỏng"), fmt(c.breaking), "N")
        if p.loop:
            row("n", t("Teeth of the belt, given", "Số răng đai cho trước") if p.kind == "belt" else
                t("Links, given", "Số mắt xích cho trước"), str(p.loop))
        elif p.wished:
            row("", t("Desired centre distance", "Khoảng cách trục mong muốn"), fmt(p.wished), "mm")

    def _gear_inputs(self, row: Callable[..., None]) -> None:
        p, t = self.p, self.r.t
        if p.kind == "worm":
            row("m", t("Axial module of the worm", "Module dọc trục của trục vít"), fmt(p.module), "mm")
            row("d_1", t("Reference diameter of the worm", "Đường kính vòng chia trục vít"),
                fmt(p.worm_diameter or 10 * p.module), "mm")
        else:
            row("m" if p.kind == "bevel" else "m_n", t("Module at the large end", "Module mặt mút lớn")
                if p.kind == "bevel" else t("Normal module", "Module pháp"), fmt(p.module), "mm")
        row("\\alpha_n", t("Pressure angle", "Góc áp lực"), fmt(p.pressure_angle), "°")
        if p.kind not in ("worm", "bevel"):
            row("\\beta", t("Helix angle", "Góc nghiêng răng"), fmt(p.helix_angle), "°")
        elif p.kind == "bevel" and p.helix_angle:
            row("\\beta", t("Spiral angle", "Góc xoắn răng"), fmt(p.helix_angle), "°")
        if p.kind != "worm" and p.helix_angle:
            hand = w("herringbone" if p.herringbone and p.kind != "bevel" else p.hand, self.lang)
            row("", t("Hand of gear 1", "Chiều nghiêng bánh 1"), hand)
        row("h_a^*", t("Addendum coefficient", "Hệ số chiều cao đầu răng"), fmt(p.addendum))
        row("h_f^*", t("Dedendum coefficient", "Hệ số chiều cao chân răng"), fmt(p.dedendum))
        row("\\rho^*", t("Tip radius coefficient of the tool", "Hệ số bán kính đỉnh dao"), fmt(p.fillet))
        row("j_t", t("Circumferential backlash", "Khe hở cạnh răng theo chu vi"), fmt(p.backlash), "mm")
        if p.center_mode == "fixed" and p.kind in ("external", "internal", "worm"):
            row("a", t("Centre distance, given", "Khoảng cách trục cho trước"), fmt(p.center), "mm")
        if p.kind == "planetary":
            row("N", t("Number of planets", "Số bánh hành tinh"), str(p.planets))
            fixed = {"ring": ("Ring gear", "Vành răng"), "sun": ("Sun gear", "Bánh mặt trời"),
                     "carrier": ("Carrier", "Cần dẫn")}[p.fixed]
            row("", t("Fixed member", "Khâu cố định"), t(*fixed))
        row("A", t("Tolerance class ISO 1328-1", "Cấp chính xác ISO 1328-1"), str(p.quality))

    # tooth systems

    def begin(self, q: Project) -> None:
        """The values that all formulas of one tooth system share."""
        r = self.r
        r.set("m_n", q.module, "mm")
        r.set("\\alpha_n", q.pressure_angle, "°")
        r.set("\\beta", q.helix_angle, "°")
        r.set("h_a^*", q.addendum)
        r.set("h_f^*", q.dedendum)
        r.set("\\rho^*", q.fillet)
        r.set("j_t", q.backlash, "mm")
        al, be = math.radians(q.pressure_angle), math.radians(q.helix_angle)
        r.set("\\alpha_t", math.degrees(math.atan(math.tan(al) / math.cos(be))), "°")
        r.set("\\beta_b", math.degrees(math.asin(math.sin(be) * math.cos(al))), "°")
        r.set("m_t", q.module / math.cos(be), "mm")

    def systems(self) -> None:
        r, done = self.r, set()
        r.head("Tooth system", "Thông số răng cơ bản")
        if self.p.kind == "spline":
            r.say("Involute spline to DIN 5480: pressure angle 30°, addendum 0.45·m, dedendum 0.55·m, centred on "
                  "the flanks.",
                  "Then hoa thân khai theo DIN 5480: góc áp lực 30°, chiều cao đầu răng 0.45·m, chân răng 0.55·m, "
                  "định tâm theo mặt răng.")
        else:
            r.say("Involute teeth according to ISO 53 and ISO 21771-1. Lengths are in millimetres.",
                  "Răng thân khai theo ISO 53 và ISO 21771-1. Chiều dài tính bằng milimét.")
        for q in [m.system for m in self.d.meshes] or [self.p]:
            key = (q.module, q.helix_angle)
            if key in done:
                continue
            done.add(key)
            self.begin(q)
            if len({(m.system.module, m.system.helix_angle) for m in self.d.meshes}) > 1:
                r.known("m_n", "\\beta")
            r.eq("m_t", "\\frac{m_n}{\\cos\\beta}", "mm", en="Transverse module", vi="Module mặt mút")
            r.eq("\\alpha_t", "\\arctan\\left(\\frac{\\tan\\alpha_n}{\\cos\\beta}\\right)", "°",
                 en="Transverse pressure angle", vi="Góc áp lực mặt mút")
            r.eq("\\beta_b", "\\arcsin\\left(\\sin\\beta \\cdot \\cos\\alpha_n\\right)", "°",
                 en="Base helix angle", vi="Góc nghiêng trên trụ cơ sở")
            r.eq("p_{bt}", "\\pi \\cdot m_t \\cdot \\cos\\alpha_t", "mm", en="Transverse base pitch",
                 vi="Bước răng cơ sở mặt mút")
            r.eq("\\inv\\alpha_t", "\\tan\\alpha_t - \\alpha_t", en="Involute function of αt (angle in radians)",
                 vi="Hàm thân khai của αt (góc tính bằng radian)")

    # centre distance

    def centre(self, m: Mesh) -> None:
        g1, g2, i, j = self.pair(m)
        r, q = self.r, m.system
        ring = m.kind == "internal"
        op, un = ("-", "+") if ring else ("+", "-")
        self.begin(q)
        for g, k in ((g1, i), (g2, j)):
            r.set(f"z_{{{k}}}", g.z)
            r.set(f"x_{{{k}}}", g.x)
        title = f"{self.name(g1.index)} - {self.name(g2.index)}"
        r.head(title, title, 2)
        zs = f"z_{{{j}}} {op} z_{{{i}}}"
        r.eq("a_d", f"\\frac{{m_n \\cdot \\left({zs}\\right)}}{{2 \\cdot \\cos\\beta}}", "mm", m.values["a0"],
             en="Reference centre distance", vi="Khoảng cách trục chuẩn")
        fixed = (self.p.center_mode == "fixed" and self.p.kind in ("external", "internal")) or \
            (self.p.kind == "planetary" and ring)
        if fixed:
            r.set("a", m.values["a"], "mm")
            if self.p.kind == "planetary":
                r.say("The planets run on the circle that the sun gear gives; the profile shift of the ring gear "
                      "follows from it.",
                      "Bánh hành tinh chạy trên đường tròn do cặp mặt trời – hành tinh xác định; hệ số dịch chỉnh "
                      "của vành răng được tính ngược từ đó.")
            r.known("a")
            r.eq("\\alpha_{wt}", "\\arccos\\left(\\frac{a_d \\cdot \\cos\\alpha_t}{a}\\right)", "°",
                 m.values["alpha_w"], en="Operating pressure angle", vi="Góc ăn khớp")
            r.eq("\\inv\\alpha_{wt}", "\\tan\\alpha_{wt} - \\alpha_{wt}")
            x1 = f"{un} x_{{{i}}}"
            r.eq(f"x_{{{j}}}", f"\\frac{{\\left({zs}\\right) \\cdot \\left(\\inv\\alpha_{{wt}} - "
                 f"\\inv\\alpha_t\\right)}}{{2 \\cdot \\tan\\alpha_n}} {x1}", "", g2.x,
                 en="Profile shift of the second gear", vi="Hệ số dịch chỉnh của bánh thứ hai")
        else:
            r.eq("\\inv\\alpha_{wt}", f"\\inv\\alpha_t + \\frac{{2 \\cdot \\tan\\alpha_n \\cdot \\left(x_{{{j}}} {op} "
                 f"x_{{{i}}}\\right)}}{{{zs}}}", en="Operating pressure angle", vi="Góc ăn khớp")
            self.inverse("\\alpha_{wt}", m.values["alpha_w"])
            r.eq("a", "a_d \\cdot \\frac{\\cos\\alpha_t}{\\cos\\alpha_{wt}}", "mm", m.values["a"],
                 en="Centre distance", vi="Khoảng cách trục")
        if not ring:
            if q.tip_shortening:
                r.eq("k", f"\\min\\left(\\frac{{a - a_d}}{{m_n}} - \\left(x_{{{i}}} + x_{{{j}}}\\right); 0\\right)",
                     en="Change of the addendum that keeps the tip clearance",
                     vi="Hệ số cắt đỉnh răng để giữ khe hở đỉnh")
            else:
                r.set("k", 0)

    def inverse(self, symbol: str, degrees: float) -> None:
        """arc inv, solved by iteration."""
        r = self.r
        v = r.values[f"\\inv{symbol}"].v
        a = math.radians(degrees)
        if abs(math.tan(a) - a - v) > 1e-7:
            r.mismatches.append(f"{symbol}: inv {degrees} is not {v}")
        r.set(symbol, degrees, "°")
        nodes = [parse(f"\\inv{symbol} = {number(v)} \\Rightarrow {symbol} = {number(degrees)}"), Node("sign", "°")]
        r.blocks.append(Formula([nodes]))

    # one gear

    def gear(self, g: Gear) -> None:
        r, i = self.r, str(g.index)
        q = system_of(self.d, g)
        if isinstance(g, Carrier):
            return self.carrier(g)
        if g.shape != "bevel" and not g.worm and self.p.kind != "worm":
            q = q.model_copy(update={"helix_angle": math.degrees(g.beta)})
            self.begin(q)
        r.head(self.name(g.index), self.name(g.index), 2)
        if g.shape == "rack":
            r.eq("p_t", "\\pi \\cdot m_t", "mm", g.pitch, en="Transverse pitch", vi="Bước răng mặt mút")
            r.set(f"z_{{{i}}}", g.z)
            r.eq(f"L_{{{i}}}", f"z_{{{i}}} \\cdot p_t", "mm", gear_values(g, q)["length"], en="Length", vi="Chiều dài")
            r.eq(f"h_{{{i}}}", "\\left(h_a^* + h_f^*\\right) \\cdot m_n", "mm", g.ra - g.rf, en="Tooth height",
                 vi="Chiều cao răng")
            return
        ring = g.shape == "internal"
        z, x, d, da, df, db = (f"{s}{i}}}" for s in ("z_{", "x_{", "d_{", "d_{a", "d_{f", "d_{b"))
        r.set(z, g.z)
        r.set(x, g.x)
        k = (g.ra - g.r) / g.mn - q.addendum - g.x if not ring else 0.0
        if self.p.kind == "worm":
            k = 0.0
        r.set("k", 0.0 if abs(k) < 1e-12 else k)
        r.known(*(s for s in (z, x, "m_n", "\\beta") if s != "\\beta" or g.beta),
                *(["k"] if not ring and abs(k) > 1e-12 else []))
        r.eq(d, f"\\frac{{{z} \\cdot m_n}}{{\\cos\\beta}}", "mm", 2 * g.r, en="Pitch diameter",
             vi="Đường kính vòng chia")
        r.eq(db, f"{d} \\cdot \\cos\\alpha_t", "mm", 2 * g.rb, en="Base diameter", vi="Đường kính vòng cơ sở")
        if ring:
            r.eq(da, f"{d} - 2 \\cdot m_n \\cdot \\left(h_a^* - {x}\\right)", "mm", 2 * g.ra, en="Tip diameter",
                 vi="Đường kính vòng đỉnh")
            r.eq(df, f"{d} + 2 \\cdot m_n \\cdot \\left(h_f^* + {x}\\right)", "mm", 2 * g.rf, en="Root diameter",
                 vi="Đường kính vòng chân")
            r.eq(f"e_{{t{i}}}", f"m_t \\cdot \\left(\\frac{{\\pi}}{{2}} + 2 \\cdot {x} \\cdot \\tan\\alpha_n\\right) + "
                 "\\frac{j_t}{2}", "mm", g.thickness, en="Width of the tooth space at the pitch circle",
                 vi="Bề rộng rãnh răng trên vòng chia")
        else:
            r.eq(da, f"{d} + 2 \\cdot m_n \\cdot \\left(h_a^* + {x}{' + k' if abs(k) > 1e-12 else ''}\\right)", "mm",
                 2 * g.ra, en="Tip diameter", vi="Đường kính vòng đỉnh")
            r.eq(df, f"{d} - 2 \\cdot m_n \\cdot \\left(h_f^* - {x}\\right)", "mm", 2 * g.rf, en="Root diameter",
                 vi="Đường kính vòng chân")
            r.eq(f"s_{{t{i}}}", f"m_t \\cdot \\left(\\frac{{\\pi}}{{2}} + 2 \\cdot {x} \\cdot \\tan\\alpha_n\\right) - "
                 "\\frac{j_t}{2}", "mm", g.thickness, en="Tooth thickness at the pitch circle",
                 vi="Bề dày răng trên vòng chia")
        self.tip(g, i)
        if self.p.kind == "spline":
            return None if self.brief else self.measures(g, i)
        if not ring:
            self.undercut(g, i, q)
        if not g.worm and not self.brief:
            self.measures(g, i)
            self.accuracy(g, i, q)

    def tip(self, g: Gear, i: str) -> None:
        r = self.r
        if g.ra <= g.rb:
            return
        r.eq(f"\\alpha_{{a{i}}}", f"\\arccos\\left(\\frac{{d_{{b{i}}}}}{{d_{{a{i}}}}}\\right)", "°",
             en="Pressure angle at the tip circle", vi="Góc áp lực trên vòng đỉnh")
        r.eq(f"\\inv\\alpha_{{a{i}}}", f"\\tan\\alpha_{{a{i}}} - \\alpha_{{a{i}}}")
        if g.shape == "internal":
            inner = (f"\\frac{{\\pi}}{{z_{{{i}}}}} - \\frac{{e_{{t{i}}}}}{{d_{{{i}}}}} - \\inv\\alpha_t + "
                     f"\\inv\\alpha_{{a{i}}}")
        else:
            inner = f"\\frac{{s_{{t{i}}}}}{{d_{{{i}}}}} + \\inv\\alpha_t - \\inv\\alpha_{{a{i}}}"
        r.eq(f"s_{{an{i}}}", f"d_{{a{i}}} \\cdot \\left({inner}\\right) \\cdot \\cos\\beta", "mm", tip_thickness(g),
             en="Tooth thickness at the tip, normal section", vi="Bề dày đỉnh răng, tiết diện pháp")

    def undercut(self, g: Gear, i: str, q: Project) -> None:
        if g.worm:
            return
        r = self.r
        v = r.eq(f"x_{{min{i}}}", f"h_f^* - \\rho^* \\cdot \\left(1 - \\sin\\alpha_n\\right) - "
                 f"\\frac{{z_{{{i}}} \\cdot \\sin^2\\alpha_t}}{{2 \\cdot \\cos\\beta}}",
                 en="Smallest profile shift without undercut", vi="Hệ số dịch chỉnh nhỏ nhất để không cắt chân răng")
        if g.x >= v - 1e-9:
            r.say(f"x = {fmt(g.x)} ≥ {fmt(v)}: no undercut.", f"x = {fmt(g.x)} ≥ {fmt(v)}: không bị cắt chân răng.",
                  "good")
        else:
            r.say(f"x = {fmt(g.x)} < {fmt(v)}: the root of the teeth is undercut.",
                  f"x = {fmt(g.x)} < {fmt(v)}: răng bị cắt chân (undercut).", "bad")

    def measures(self, g: Gear, i: str) -> None:
        r, p = self.r, self.p
        ring = g.shape == "internal"
        if p.kind != "spline" and (s := span(g)):
            r.set(f"k_{{{i}}}", s[0])
            r.say(f"Span measurement over k = {s[0]} teeth:", f"Khoảng pháp tuyến chung đo qua k = {s[0]} răng:")
            r.eq(f"W_{{k{i}}}", f"m_n \\cdot \\cos\\alpha_n \\cdot \\left(\\pi \\cdot \\left(k_{{{i}}} - 0.5\\right) + "
                 f"z_{{{i}}} \\cdot \\inv\\alpha_t\\right) + 2 \\cdot x_{{{i}}} \\cdot m_n \\cdot \\sin\\alpha_n - "
                 "\\frac{j_t}{2} \\cdot \\cos\\beta \\cdot \\cos\\alpha_n", "mm", s[1])
        if m := over_pins(g, p.pin):
            r.set("D_M", m[0], "mm")
            r.say(f"Measurement {'between' if ring else 'over'} two pins of diameter {fmt(m[0])} mm:",
                  f"Kích thước đo {'giữa' if ring else 'qua'} hai con lăn đường kính {fmt(m[0])} mm:")
            arc = f"\\frac{{D_M}}{{m_n \\cdot z_{{{i}}} \\cdot \\cos\\alpha_n}}"
            if ring:
                f = f"\\inv\\alpha_t + \\frac{{e_{{t{i}}}}}{{d_{{{i}}}}} - {arc}"
            else:
                f = f"\\inv\\alpha_t + \\frac{{s_{{t{i}}}}}{{d_{{{i}}}}} + {arc} - \\frac{{\\pi}}{{z_{{{i}}}}}"
            v = r.eq(f"\\inv\\alpha_{{K{i}}}", f)
            from .tooth import inverse_inv

            self.inverse(f"\\alpha_{{K{i}}}", math.degrees(inverse_inv(v)))
            odd = f" \\cdot \\cos\\left(\\frac{{\\pi}}{{2 \\cdot z_{{{i}}}}}\\right)" if g.z % 2 else ""
            r.eq(f"M_{{dK{i}}}", f"\\frac{{d_{{b{i}}}}}{{\\cos\\alpha_{{K{i}}}}}{odd} {'-' if ring else '+'} D_M", "mm",
                 m[1])
        if p.kind != "spline" and (p.thick_upper or p.thick_lower) and span(g):
            r.say("Allowances of the normal tooth thickness make the span measurement smaller:",
                  "Sai lệch bề dày răng pháp làm giảm khoảng pháp tuyến chung:")
            for sign, v in (("s", p.thick_upper), ("i", p.thick_lower)):
                r.set(f"E_{{sn{sign}}}", v / 1000, "mm")
                r.eq(f"W_{{k{sign}{i}}}", f"W_{{k{i}}} + E_{{sn{sign}}} \\cdot \\cos\\alpha_n", "mm",
                     span(g, v / 1000)[1])

    def accuracy(self, g: Gear, i: str, q: Project) -> None:
        r, b = self.r, g.spec.width
        r.say(f"Flank tolerances of ISO 1328-1:2013 for class {q.quality}, in µm (b = {fmt(b)} mm):",
              f"Dung sai mặt răng theo ISO 1328-1:2013, cấp {q.quality}, đơn vị µm (b = {fmt(b)} mm):")
        r.set("A", q.quality)
        r.set(f"b_{{{i}}}", b, "mm")
        t = tolerances(2 * g.r, b, g.mn, q.quality)
        d, w_, up = f"d_{{{i}}}", f"b_{{{i}}}", "\\cdot \\sqrt{2}^{A - 5}"
        for s, f, k in (
            (f"f_{{pT{i}}}", f"\\left(0.001 \\cdot {d} + 0.4 \\cdot m_n + 5\\right) {up}", "fpt"),
            (f"F_{{pT{i}}}", f"\\left(0.002 \\cdot {d} + 0.55 \\cdot \\sqrt{{{d}}} + 0.7 \\cdot m_n + 12\\right) {up}",
             "Fp"),
            (f"f_{{f\\alpha T{i}}}", f"\\left(0.55 \\cdot m_n + 5\\right) {up}", "ffa"),
            (f"f_{{H\\alpha T{i}}}", f"\\left(0.4 \\cdot m_n + 0.001 \\cdot {d} + 4\\right) {up}", "fHa"),
            (f"F_{{\\alpha T{i}}}", f"\\sqrt{{f_{{H\\alpha T{i}}}^2 + f_{{f\\alpha T{i}}}^2}}", "Fa"),
            (f"f_{{f\\beta T{i}}}", f"\\left(0.07 \\cdot \\sqrt{{{d}}} + 0.45 \\cdot \\sqrt{{{w_}}} + 4\\right) {up}",
             "ffb"),
            (f"f_{{H\\beta T{i}}}", f"\\left(0.05 \\cdot \\sqrt{{{d}}} + 0.35 \\cdot \\sqrt{{{w_}}} + 4\\right) {up}",
             "fHb"),
            (f"F_{{\\beta T{i}}}", f"\\sqrt{{f_{{H\\beta T{i}}}^2 + f_{{f\\beta T{i}}}^2}}", "Fb"),
            (f"F_{{rT{i}}}", f"0.9 \\cdot F_{{pT{i}}}", "Fr"),
        ):
            v = r.eq(s, f, "µm", rounded=t[k])
            if _rounded(v) != t[k]:
                r.mismatches.append(f"{s}: {v} is not rounded to {t[k]}")

    # contact

    def contact(self, m: Mesh) -> None:
        g1, g2, i, j = self.pair(m)
        r, v, q = self.r, m.values, m.system
        title = f"{self.name(g1.index)} - {self.name(g2.index)}"
        r.head(title, title, 2)
        self.begin(q)
        r.set("\\alpha_{wt}", v.get("alpha_w", 0), "°")
        r.set("a", v["a"], "mm")
        r.set("p_{bt}", math.pi * g1.mn / math.cos(g1.beta) * math.cos(g1.alpha_t), "mm")

        def line(k: str) -> str:
            return f"\\sqrt{{d_{{a{k}}}^2 - d_{{b{k}}}^2}}"

        limit = g2.ra <= g2.rb and m.kind == "internal"
        if m.kind == "rack":
            r.eq("\\varepsilon_\\alpha",
                 f"\\frac{{\\frac{{1}}{{2}} \\cdot \\left({line(i)} - d_{{{i}}} \\cdot \\sin\\alpha_t\\right) + "
                 f"\\frac{{\\left(h_a^* - x_{{{i}}}\\right) \\cdot m_n}}{{\\sin\\alpha_t}}}}{{p_{{bt}}}}", "",
                 v["eps_a"], en="Transverse contact ratio", vi="Hệ số trùng khớp ngang")
        elif m.kind == "internal":
            second = f" - {line(j)}" if not limit else ""
            r.eq("\\varepsilon_\\alpha", f"\\frac{{\\frac{{1}}{{2}} \\cdot \\left({line(i)}{second}\\right) + "
                 "a \\cdot \\sin\\alpha_{wt}}{p_{bt}}", "", v["eps_a"], en="Transverse contact ratio",
                 vi="Hệ số trùng khớp ngang")
        else:
            r.eq("\\varepsilon_\\alpha", f"\\frac{{\\frac{{1}}{{2}} \\cdot \\left({line(i)} + {line(j)}\\right) - "
                 "a \\cdot \\sin\\alpha_{wt}}{p_{bt}}", "", v["eps_a"], en="Transverse contact ratio",
                 vi="Hệ số trùng khớp ngang")
        if g1.beta:
            both = v["eps_b"] * math.pi * g1.mn / math.sin(g1.beta)
            r.set("b", both, "mm")
            r.say(f"Overlap ratio, with the common face width b = {fmt(both)} mm:",
                  f"Hệ số trùng khớp dọc, với bề rộng làm việc chung b = {fmt(both)} mm:")
            r.eq("\\varepsilon_\\beta", "\\frac{b \\cdot \\sin\\beta}{\\pi \\cdot m_n}", "", v["eps_b"])
        else:
            r.set("\\varepsilon_\\beta", 0)
        r.eq("\\varepsilon_\\gamma", "\\varepsilon_\\alpha + \\varepsilon_\\beta", "", v["eps"],
             en="Total contact ratio", vi="Hệ số trùng khớp tổng")
        self.judge(v["eps"] >= 1.2, f"εγ = {fmt(v['eps'], 3)}", "1.2")
        self.clearances(m, i, j)

    def judge(self, ok: bool, what: str, limit: str) -> None:
        self.r.say(f"{what} {'≥' if ok else '<'} {limit}: {'sufficient' if ok else 'not sufficient'}.",
                   f"{what} {'≥' if ok else '<'} {limit}: {'đạt' if ok else 'không đạt'}.", "good" if ok else "bad")

    def clearances(self, m: Mesh, i: str, j: str) -> None:
        r, v = self.r, m.values
        if m.kind == "rack":
            c1 = f"a - \\frac{{d_{{a{i}}}}}{{2}} + h_f^* \\cdot m_n"
            c2 = f"a - \\frac{{d_{{f{i}}}}}{{2}} - h_a^* \\cdot m_n"
        elif m.kind == "internal":
            c1 = f"\\frac{{d_{{f{j}}} - d_{{a{i}}}}}{{2}} - a"
            c2 = f"\\frac{{d_{{a{j}}} - d_{{f{i}}}}}{{2}} - a"
        else:
            c1 = f"a - \\frac{{d_{{a{i}}} + d_{{f{j}}}}}{{2}}"
            c2 = f"a - \\frac{{d_{{a{j}}} + d_{{f{i}}}}}{{2}}"
        r.eq(f"c_{{{i}}}", c1, "mm", v["c1"], en="Tip clearances", vi="Khe hở đỉnh răng")
        r.eq(f"c_{{{j}}}", c2, "mm", v["c2"])

    # planet carrier, belt, chain, spline

    def carrier(self, g: Carrier) -> None:
        r = self.r
        r.head(self.name(g.index), self.name(g.index), 2)
        r.set("a", g.r, "mm")
        r.set("d_p", 2 * g.pin_radius, "mm")
        r.set("s_r", g.spec.rim, "mm")
        r.say("The pins fill the bores of the planets; take bearings or a clearance fit into account.",
              "Chốt có đường kính bằng lỗ bánh hành tinh; cần tính thêm ổ lăn hoặc lắp ghép có khe hở.")
        r.known("a", "d_p", "s_r")
        r.eq("d_H", "2 \\cdot a + d_p + 2 \\cdot s_r", "mm", 2 * g.ra, en="Diameter of the plate",
             vi="Đường kính đĩa cần dẫn")

    def wheels(self) -> None:
        """Pulleys or sprockets."""
        r = self.r
        belt = self.p.kind == "belt"
        r.head(*(("Dimensions of the pulleys", "Kích thước puli") if belt else
                 ("Dimensions of the sprockets", "Kích thước đĩa xích")))
        for g in self.d.gears:
            i = str(g.index)
            r.head(self.name(g.index), self.name(g.index), 2)
            r.set(f"z_{i}", g.z)
            r.set("p", g.pitch, "mm")
            if isinstance(g, Pulley):
                r.set("u", g.belt.pld, "mm")
                r.set("h_g", g.belt.depth, "mm")
                r.known(f"z_{i}", "p", "u", "h_g")
                r.eq(f"d_{i}", f"\\frac{{z_{i} \\cdot p}}{{\\pi}}", "mm", 2 * g.r, en="Pitch diameter",
                     vi="Đường kính vòng chia")
                r.eq(f"d_{{a{i}}}", f"d_{i} - 2 \\cdot u", "mm", 2 * g.ra, en="Tip diameter",
                     vi="Đường kính vòng đỉnh")
                r.eq(f"d_{{f{i}}}", f"d_{{a{i}}} - 2 \\cdot h_g", "mm", 2 * g.rf, en="Root diameter",
                     vi="Đường kính vòng chân")
                continue
            assert isinstance(g, Sprocket)
            r.set("d_r", g.chain.roller, "mm")
            r.known(f"z_{i}", "p", "d_r")
            r.eq(f"d_{i}", f"\\frac{{p}}{{\\sin\\left(\\frac{{\\pi}}{{z_{i}}}\\right)}}", "mm", 2 * g.r,
                 en="Pitch diameter", vi="Đường kính vòng chia")
            r.eq(f"d_{{f{i}}}", f"d_{i} - d_r", "mm", 2 * g.rf, en="Root diameter", vi="Đường kính vòng chân")
            f = (f"d_{i} + \\frac{{1.25 \\cdot p + p \\cdot \\left(1 - \\frac{{1.6}}{{z_{i}}}\\right)}}{{2}} - d_r")
            want = 2 * g.r + (2.25 - 1.6 / g.z) * g.chain.pitch / 2 - g.chain.roller
            same = abs(want - 2 * g.ra) < 1e-9
            r.eq(f"d_{{a{i}}}", f, "mm", 2 * g.ra if same else None,
                 en="Tip diameter, halfway between the limits of the standard",
                 vi="Đường kính vòng đỉnh, lấy giữa hai giới hạn của tiêu chuẩn")
            if not same:
                r.set(f"d_{{a{i}}}", 2 * g.ra, "mm")
                r.say("The flanks of neighbouring spaces meet before that; the tip diameter is where they do:",
                      "Hai mặt răng kề nhau gặp nhau trước đường kính đó; vòng đỉnh lấy tại chỗ gặp nhau:")
                r.known(f"d_{{a{i}}}")
            r.eq(f"r_{{i{i}}}", "0.505 \\cdot d_r + \\frac{0.069 \\cdot \\sqrt[3]{d_r}}{2}", "mm",
                 en="Radius of the roller seat", vi="Bán kính ổ con lăn")
            r.eq(f"r_{{e{i}}}", f"\\frac{{0.12 \\cdot d_r \\cdot \\left(z_{i} + 2\\right) + 0.008 \\cdot d_r \\cdot "
                 f"\\left(z_{i}^2 + 180\\right)}}{{2}}", "mm", en="Radius of the tooth flank",
                 vi="Bán kính mặt răng")
            odd = f" \\cdot \\cos\\left(\\frac{{\\pi}}{{2 \\cdot z_{i}}}\\right)" if g.z % 2 else ""
            r.eq(f"M_{{R{i}}}", f"d_{i}{odd} + d_r", "mm", gear_values(g, self.p)["over_pins"],
                 en="Measurement over two pins of the roller diameter",
                 vi="Kích thước đo qua hai con lăn cùng đường kính con lăn xích")

    def loop(self) -> None:
        r, d, p = self.r, self.d, self.p
        q, v, (g1, g2) = d.loop, d.pair, d.gears
        assert q
        belt = p.kind == "belt"
        path = q.path
        r.head(*(("Belt length and centre distance", "Chiều dài đai và khoảng cách trục") if belt else
                 ("Chain length and centre distance", "Chiều dài xích và khoảng cách trục")))
        r.set("n", q.count)
        r.set("p", q.pitch, "mm")
        r.known("n", "p")
        r.eq("L", "n \\cdot p", "mm", v["loop_length"], en="Length of the loop, a whole number of pitches",
             vi="Chiều dài vòng dây, là bội nguyên của bước")
        r.set("a", path.a, "mm")
        r.say("The centre distance is the one that gives this length, found by iteration:",
              "Khoảng cách trục là giá trị cho đúng chiều dài này, tìm bằng phép lặp:")
        r.known("a")
        r.eq("\\beta", "\\arccos\\left(\\frac{d_1 - d_2}{2 \\cdot a}\\right)", "°", math.degrees(path.beta),
             en="Direction of the points where the loop leaves the wheels, from the line of centres",
             vi="Góc của điểm dây rời bánh, tính từ đường nối tâm")
        first, second = "\\frac{d_1}{2}", "\\frac{d_2}{2}"
        if not belt:
            r.say("The links bend around a sprocket as a polygon; an arc with the radius ρ has the same length:",
                  "Các mắt xích ôm đĩa theo đa giác; cung tròn bán kính ρ có cùng chiều dài:")
            for k in (1, 2):
                r.eq(f"\\rho_{k}", f"\\frac{{z_{k} \\cdot p}}{{2 \\cdot \\pi}}", "mm", (path.rho1, path.rho2)[k - 1])
            first, second = "\\rho_1", "\\rho_2"
        r.eq("L", f"2 \\cdot a \\cdot \\sin\\beta + 2 \\cdot {first} \\cdot \\left(\\pi - \\beta\\right) + "
             f"2 \\cdot {second} \\cdot \\beta", "mm", v["loop_length"], en="Check of the length",
             vi="Kiểm tra lại chiều dài")
        small = "1" if g1.z <= g2.z else "2"
        r.eq("\\varphi", "2 \\cdot \\pi - 2 \\cdot \\beta" if small == "1" else "2 \\cdot \\beta", "°", v["wrap"],
             en="Wrap angle on the small wheel", vi="Góc ôm trên bánh nhỏ")
        r.eq("z_e", f"\\frac{{z_{small} \\cdot \\varphi}}{{2 \\cdot \\pi}}", "", v["inside"],
             en="Teeth in mesh on the small wheel", vi="Số răng ăn khớp trên bánh nhỏ")
        if belt:
            self.judge(v["inside"] >= 6, f"ze = {fmt(v['inside'], 2)}", "6")
        elif q.count % 2:
            r.say("An odd number of links needs a cranked link, which is weaker.",
                  "Số mắt lẻ phải dùng mắt chuyển, yếu hơn mắt thường.", "bad")

    def spline(self) -> None:
        r, d, p = self.r, self.d, self.p
        g1, v = d.gears[0], d.pair
        r.head("Teeth and profile shift", "Số răng và hệ số dịch chỉnh")
        r.set("m", p.module, "mm")
        r.set("d_B", v["db_ref"], "mm")
        r.set("z", g1.z)
        r.say("The number of teeth is the one for which the profile shift lies between −0.05 and 0.45." if
              not p.spline_teeth else "The number of teeth was given.",
              "Số răng được chọn để hệ số dịch chỉnh nằm trong khoảng −0.05 đến 0.45." if not p.spline_teeth else
              "Số răng do người dùng nhập.")
        r.known("m", "d_B", "z")
        r.eq("x", "\\frac{\\frac{d_B}{m} - z - 1.1}{2}", "", g1.x, en="Profile shift", vi="Hệ số dịch chỉnh")
        inside = -0.0501 <= g1.x <= 0.4501
        r.say(f"x = {fmt(g1.x, 3)}: {'inside' if inside else 'outside'} of the range of the standard.",
              f"x = {fmt(g1.x, 3)}: {'trong' if inside else 'ngoài'} khoảng của tiêu chuẩn.",
              "good" if inside else "bad")

    def spline_contact(self) -> None:
        r, v = self.r, self.d.pair
        r.head("Contact and clearances", "Tiếp xúc và khe hở")
        r.eq("h_t", "\\frac{d_{a1} - d_{a2}}{2}", "mm", v["bearing_h"], en="Contact height of the teeth",
             vi="Chiều cao tiếp xúc của mặt răng")
        r.eq("c_1", "\\frac{d_{f2} - d_{a1}}{2}", "mm", v["c1"], en="Tip clearances", vi="Khe hở đỉnh răng")
        r.eq("c_2", "\\frac{d_{a2} - d_{f1}}{2}", "mm", v["c2"])

    # ratio

    def motion(self) -> None:
        r, d, p = self.r, self.d, self.p
        if p.kind == "single":
            return
        r.head("Gear ratio and positions", "Tỉ số truyền và vị trí lắp")
        if p.kind == "planetary":
            self._planetary()
        elif p.kind == "rack":
            r.eq("s", "\\pi \\cdot d_1", "mm", d.pair["travel"], en="Travel of the rack per turn",
                 vi="Hành trình thanh răng mỗi vòng quay")
        elif p.kind == "train":
            self._train()
        elif p.kind == "spline":
            r.say("Shaft and hub turn together.", "Trục và moay-ơ quay cùng nhau.")
        else:
            r.eq("i", "\\frac{z_2}{z_1}", "", d.pair["ratio"], en="Gear ratio", vi="Tỉ số truyền")
        rows: list[list[str | Node]] = []
        for n, q in enumerate(d.placed):
            speed = "–" if q.slide else f"{q.spin:+.5g}" if q.spin else "0"
            rows.append([f"{self.name(q.part)}{f' #{n}' if p.kind == 'planetary' and q.part == 2 else ''}",
                         *(fmt(v, 3) for v in q.at), fmt(math.degrees(q.phase) % 360, 3), speed])
        r.say("Positions in the assembly (mm), turn of the part about its axis for teeth in mesh, and its turns per "
              "turn of the input:",
              "Vị trí lắp trong bộ (mm), góc xoay của chi tiết quanh trục để răng ăn khớp, và số vòng quay trên một "
              "vòng của đầu vào:")
        r.table([r.t("Gear", "Bánh răng"), "X", "Y", "Z", r.t("Rotation (°)", "Góc xoay (°)"),
                 r.t("Turns", "Số vòng")], rows, [4.5, 2.4, 2.4, 2.4, 2.6, 2.2])

    def _planetary(self) -> None:
        r, d, p = self.r, self.d, self.p
        z1, z2, z3 = d.gears[0].z, d.gears[1].z, d.gears[2].z
        for k, z in ((1, z1), (2, z2), (3, z3)):
            r.set(f"z_{k}", z)
        if not p.ring_teeth:
            r.eq("z_3", "z_1 + 2 \\cdot z_2", "", z3, en="Teeth of the ring gear", vi="Số răng vành răng")
        r.set("N", p.planets)
        v = r.eq("q", "\\frac{z_1 + z_3}{N}", en="Assembly condition: q has to be a whole number for planets at equal "
                 "angles", vi="Điều kiện lắp: q phải nguyên thì các bánh hành tinh mới chia đều góc")
        whole = abs(v - round(v)) < 1e-9
        r.say("The planets sit at equal angles." if whole else "The planets sit at the nearest angles that fit.",
              "Các bánh hành tinh chia đều góc." if whole else "Các bánh hành tinh đặt ở góc lắp được gần nhất.",
              "good" if whole else "bad")
        if p.planets > 1:
            r.set("a", d.summary["a"], "mm")
            if whole:
                gap = r.eq("g", "2 \\cdot a \\cdot \\sin\\left(\\frac{\\pi}{N}\\right) - d_{a2}", "mm",
                           en="Gap between neighbouring planets", vi="Khe hở giữa hai bánh hành tinh cạnh nhau")
                self.judge(gap > 0, f"g = {fmt(gap, 3)} mm", "0")
        r.say("Willis equation, speeds relative to the carrier H:",
              "Phương trình Willis, vận tốc tương đối so với cần dẫn H:")
        r.blocks.append(Formula([[parse("\\frac{n_1 - n_H}{n_3 - n_H} = - \\frac{z_3}{z_1}")]]))
        symbol, f = {
            "ring": ("i_{1H}", "1 + \\frac{z_3}{z_1}"), "sun": ("i_{3H}", "1 + \\frac{z_1}{z_3}"),
            "carrier": ("i_{13}", "- \\frac{z_3}{z_1}"),
        }[p.fixed]
        en, vi = {"ring": ("Ring gear fixed, from the sun to the carrier",
                           "Vành răng cố định, từ mặt trời tới cần dẫn"),
                  "sun": ("Sun fixed, from the ring gear to the carrier", "Mặt trời cố định, từ vành răng tới cần dẫn"),
                  "carrier": ("Carrier fixed, from the sun to the ring gear",
                              "Cần dẫn cố định, từ mặt trời tới vành răng")}[p.fixed]
        r.eq(symbol, f, "", d.summary["total"], en=en, vi=vi)

    def _train(self) -> None:
        r, d = self.r, self.d
        last = len(d.placed) - 1
        for g in d.gears:
            r.set(f"z_{{{g.index}}}", g.z)
        path, k = [], last
        nodes = self.p.train
        while nodes[k].link != "free":
            to = nodes[k].to - 1
            if nodes[k].link == "mesh":
                ring = "internal" in (nodes[k].shape, nodes[to].shape)
                f = f"\\frac{{z_{{{k + 1}}}}}{{z_{{{to + 1}}}}}"
                path.append(f if ring else f"\\left(- {f}\\right)")
            k = to
        if "total" in d.summary and path:
            r.eq(f"i_{{{k + 1},{last + 1}}}".replace(",", ""), " \\cdot ".join(reversed(path)), "", d.summary["total"],
                 en=f"Total ratio from gear {k + 1} to gear {last + 1} (minus: opposite direction)",
                 vi=f"Tỉ số truyền tổng từ bánh {k + 1} tới bánh {last + 1} (dấu trừ: quay ngược chiều)")

    # worm and bevel gears

    def worm(self) -> None:
        r, p, m = self.r, self.p, self.d.meshes[0]
        g1, g2 = self.d.gears
        v = m.values
        r.head("Geometry of worm and wheel", "Hình học trục vít và bánh vít")
        throat = isinstance(g2, ThroatedWheel)
        if throat:
            r.say("The worm is a helical gear with an involute helicoid (type ZI). The wheel embraces the worm: its "
                  "flanks are the envelope of the worm, calculated plane by plane, so they touch along lines.",
                  "Trục vít có mặt ren thân khai (kiểu ZI). Bánh vít ôm trục vít: mặt răng là bao hình của trục vít, "
                  "tính theo từng mặt cắt, nên tiếp xúc theo đường.")
        else:
            r.say("The worm is a helical gear with an involute helicoid (type ZI). The wheel is a cylindrical helical "
                  "gear, without a throat, so the flanks touch in points.",
                  "Trục vít có mặt ren thân khai (kiểu ZI). Bánh vít là bánh răng nghiêng hình trụ, không ôm trục vít, "
                  "nên mặt răng tiếp xúc điểm.")
        r.set("m", p.module, "mm")
        r.set("z_1", g1.z)
        r.set("z_2", g2.z)
        r.set("x_2", v["x2"])
        r.set("d_1", p.worm_diameter or 10 * p.module, "mm")
        r.set("\\alpha_n", p.pressure_angle, "°")
        r.set("h_a^*", p.addendum)
        r.set("h_f^*", p.dedendum)
        r.known("m", "z_1", "z_2", "x_2", "d_1", "\\alpha_n")
        r.eq("\\gamma", "\\arctan\\left(\\frac{z_1 \\cdot m}{d_1}\\right)", "°", v["lead_angle"], en="Lead angle",
             vi="Góc nâng ren vít")
        r.eq("m_n", "m \\cdot \\cos\\gamma", "mm", g1.mn, en="Normal module", vi="Module pháp")
        r.eq("p_z", "\\pi \\cdot m \\cdot z_1", "mm", en="Lead of the worm", vi="Bước ren (bước xoắn) trục vít")
        r.eq("d_2", "m \\cdot z_2", "mm", 2 * g2.r, en="Pitch diameter of the wheel",
             vi="Đường kính vòng chia bánh vít")
        if p.center_mode == "fixed" and p.center:
            r.set("a", v["a"], "mm")
            r.known("a")
            r.eq("x_2", "\\frac{a - \\frac{d_1 + d_2}{2}}{m}", "", v["x2"], en="Profile shift of the wheel",
                 vi="Hệ số dịch chỉnh bánh vít")
        else:
            r.eq("a", "\\frac{d_1 + d_2}{2} + x_2 \\cdot m", "mm", v["a"], en="Centre distance", vi="Khoảng cách trục")
        for k, g in ((1, g1), (2, g2)):
            x = " + x_2" if k == 2 else ""
            y = " - x_2" if k == 2 else ""
            both = f"\\left(h_a^*{x}\\right)" if x else "h_a^*"
            low = f"\\left(h_f^*{y}\\right)" if y else "h_f^*"
            en, vi = (("worm", "trục vít"), ("wheel", "bánh vít"))[k - 1]
            r.eq(f"d_{{a{k}}}", f"d_{k} + 2 \\cdot m \\cdot {both}", "mm", 2 * g.ra, en=f"Tip diameter of the {en}",
                 vi=f"Đường kính vòng đỉnh {vi}")
            r.eq(f"d_{{f{k}}}", f"d_{k} - 2 \\cdot m \\cdot {low}", "mm", 2 * g.rf, en=f"Root diameter of the {en}",
                 vi=f"Đường kính vòng chân {vi}")
        if isinstance(g2, ThroatedWheel):
            r.eq("r_t", "a - \\frac{d_{a2}}{2}", "mm", g2.throat, en="Radius of the throat", vi="Bán kính phần ôm")
            r.eq("d_{e2}", "d_{a2} + 2 \\cdot m", "mm", 2 * g2.outer, en="Outside diameter of the wheel",
                 vi="Đường kính ngoài của bánh vít")
            r.eq("d_{a0}", "d_{a1} + 2 \\cdot \\left(h_f^* - h_a^*\\right) \\cdot m", "mm", 2 * g2.hob,
                 en="Diameter of the hob that cuts the wheel", vi="Đường kính dao phay lăn cắt bánh vít")
        self.clearances(m, "1", "2")
        r.set("\\mu", p.load.friction)
        r.eq("\\rho_z", "\\arctan\\left(\\frac{\\mu}{\\cos\\alpha_n}\\right)", "°",
             en=f"Friction angle, with the friction coefficient {fmt(p.load.friction)}",
             vi=f"Góc ma sát, với hệ số ma sát {fmt(p.load.friction)}")
        r.eq("\\eta", "\\frac{\\tan\\gamma}{\\tan\\left(\\gamma + \\rho_z\\right)}", "", v["efficiency"] / 100,
             en="Efficiency when the worm drives", vi="Hiệu suất khi trục vít dẫn động")
        lock = v["lead_angle"] <= r.values["\\rho_z"].v
        r.say("γ ≤ ρz: self-locking in theory." if lock else "γ > ρz: not self-locking.",
              "γ ≤ ρz: tự hãm về lý thuyết." if lock else "γ > ρz: không tự hãm.")

    def bevel(self) -> None:
        r, p, m = self.r, self.p, self.d.meshes[0]
        v = m.values
        r.head("Geometry of the bevel gears", "Hình học bánh răng côn")
        turned = bool(p.helix_angle)
        r.say(f"{'Spiral' if turned else 'Straight'} teeth, shafts at 90°. The teeth are those of the virtual "
              "cylindrical gears on the back cones (Tredgold).",
              f"Răng {'xoắn' if turned else 'thẳng'}, hai trục vuông góc. Biên dạng răng là của bánh răng trụ tương "
              "đương trên côn phụ (phương pháp Tredgold).")
        if turned:
            r.say("The spiral angle is the same along the whole tooth (logarithmic spiral). Gears from a cutter head "
                  "(Gleason, Klingelnberg) have other curves: make both gears from these models.",
                  "Góc xoắn không đổi dọc theo răng (xoắn logarit). Bánh côn cắt bằng đầu dao (Gleason, Klingelnberg) "
                  "có đường răng khác: cần gia công cả hai bánh theo mô hình này.", "note")
        mod, at = ("m_n", "\\alpha_t") if turned else ("m", "\\alpha_n")
        r.set("m", p.module, "mm")
        r.set("\\alpha_n", p.pressure_angle, "°")
        r.set("h_a^*", p.addendum)
        r.set("h_f^*", p.dedendum)
        for g in self.d.gears:
            r.set(f"z_{g.index}", g.z)
            r.set(f"x_{g.index}", g.x)
        r.set("\\beta", p.helix_angle, "°")
        r.known("m", "z_1", "z_2", "x_1", "x_2", "\\alpha_n", *(["\\beta"] if turned else []))
        if turned:
            r.eq("m_n", "m \\cdot \\cos\\beta", "mm", m.system.module, en="Normal module at the large end",
                 vi="Module pháp tại mặt mút lớn")
            r.eq("\\alpha_t", "\\arctan\\left(\\frac{\\tan\\alpha_n}{\\cos\\beta}\\right)", "°",
                 math.degrees(self.d.gears[0].alpha_t), en="Transverse pressure angle", vi="Góc áp lực mặt mút")
        r.eq("\\delta_1", "\\arctan\\left(\\frac{z_1}{z_2}\\right)", "°", v["delta1"], en="Pitch cone angles",
             vi="Góc côn chia")
        r.eq("\\delta_2", "\\frac{\\pi}{2} - \\delta_1", "°", v["delta2"])
        r.eq("R", "\\frac{m}{2} \\cdot \\sqrt{z_1^2 + z_2^2}", "mm", v["cone"], en="Cone distance", vi="Chiều dài côn")
        for g in self.d.gears:
            k, b = g.index, g.bevel
            assert b
            r.head(self.name(k), self.name(k), 2)
            r.eq(f"d_{k}", f"m \\cdot z_{k}", "mm", 2 * g.r, en="Pitch diameter at the large end",
                 vi="Đường kính vòng chia mặt mút lớn")
            r.eq(f"h_{{a{k}}}", f"\\left(h_a^* + x_{k}\\right) \\cdot {mod}", "mm", b.ha, en="Addendum and dedendum",
                 vi="Chiều cao đầu răng và chân răng")
            r.eq(f"h_{{f{k}}}", f"\\left(h_f^* - x_{k}\\right) \\cdot {mod}", "mm", b.hf)
            r.eq(f"d_{{a{k}}}", f"d_{k} + 2 \\cdot h_{{a{k}}} \\cdot \\cos\\delta_{k}", "mm", 2 * g.ra,
                 en="Tip diameter", vi="Đường kính đỉnh")
            r.eq(f"d_{{f{k}}}", f"d_{k} - 2 \\cdot h_{{f{k}}} \\cdot \\cos\\delta_{k}", "mm", 2 * g.rf,
                 en="Root diameter", vi="Đường kính chân")
            r.eq(f"\\delta_{{a{k}}}", f"\\delta_{k} + \\arctan\\left(\\frac{{h_{{a{k}}}}}{{R}}\\right)", "°",
                 gear_values(g, p)["delta_a"], en="Tip cone angle", vi="Góc côn đỉnh")
            r.eq(f"\\delta_{{f{k}}}", f"\\delta_{k} - \\arctan\\left(\\frac{{h_{{f{k}}}}}{{R}}\\right)", "°",
                 gear_values(g, p)["delta_f"], en="Root cone angle", vi="Góc côn chân")
            r.eq(f"z_{{v{k}}}", f"\\frac{{z_{k}}}{{\\cos\\delta_{k}}}", "", b.z / math.cos(b.delta),
                 en="Teeth of the virtual cylindrical gear", vi="Số răng bánh răng trụ tương đương")
            r.eq(f"d_{{v{k}}}", f"m \\cdot z_{{v{k}}}", "mm", 2 * b.rv)
            r.eq(f"d_{{va{k}}}", f"d_{{v{k}}} + 2 \\cdot h_{{a{k}}}", "mm", 2 * b.tip)
            r.eq(f"d_{{vb{k}}}", f"d_{{v{k}}} \\cdot \\cos{at}", "mm")
        r.head("Contact ratio", "Hệ số trùng khớp", 2)
        roots = " + ".join(f"\\sqrt{{d_{{va{k}}}^2 - d_{{vb{k}}}^2}}" for k in (1, 2))
        r.eq("\\varepsilon_\\alpha", f"\\frac{{{roots} - \\left(d_{{v1}} + d_{{v2}}\\right) \\cdot \\sin{at}}}"
             f"{{2 \\cdot \\pi \\cdot m \\cdot \\cos{at}}}", "", v["eps_a"], en="From the virtual cylindrical gears",
             vi="Tính từ cặp bánh răng trụ tương đương")
        if turned:
            r.set("b", self.d.gears[0].spec.width, "mm")
            r.eq("\\varepsilon_\\beta", "\\frac{b \\cdot \\sin\\beta}{\\pi \\cdot m_n \\cdot \\left(1 - "
                 "\\frac{b}{2 \\cdot R}\\right)}", "", v["eps_b"], en="Overlap ratio, in the middle of the face",
                 vi="Hệ số trùng khớp dọc, tại giữa bề rộng răng")
            r.eq("\\varepsilon_\\gamma", "\\varepsilon_\\alpha + \\varepsilon_\\beta", "", v["eps"],
                 en="Total contact ratio", vi="Hệ số trùng khớp tổng")
        self.judge(v["eps"] >= 1.2, f"{'εγ' if turned else 'εα'} = {fmt(v['eps'], 3)}", "1.2")
        r.eq("c", f"\\left(h_f^* - h_a^*\\right) \\cdot {mod}", "mm", v["c1"], en="Tip clearance",
             vi="Khe hở đỉnh răng")

    # strength

    def strength(self) -> None:
        r, p = self.r, self.p
        load = p.load
        if p.kind in LOOSE:
            return self.loose()
        r.head("Strength of the teeth", "Kiểm bền răng")
        r.say("According to ISO 6336 (method C for the dynamic factor). Factors that only tests can give, for "
              "lubrication, roughness, speed, hardness pairing and size, are taken as 1.",
              "Theo ISO 6336 (phương pháp C cho hệ số tải động). Các hệ số chỉ xác định được bằng thực nghiệm (bôi "
              "trơn, độ nhám, vận tốc, cặp độ cứng, kích thước) lấy bằng 1.")
        r.set("T_1", load.torque, "N·m")
        r.set("n_1", load.speed, "rpm")
        r.set("L_h", load.hours, "h")
        r.set("K_A", load.ka)
        r.set("K_{H\\beta}", load.kb)
        r.set("S_{Hmin}", load.safety_h)
        r.set("S_{Fmin}", load.safety_f)
        r.known("T_1", "n_1", "L_h", "K_A", "K_{H\\beta}", "S_{Hmin}", "S_{Fmin}")
        r.say("KA: application factor; KHβ: load distribution over the face width; Lh: life in hours.",
              "KA: hệ số chế độ làm việc; KHβ: hệ số phân bố tải theo bề rộng răng; Lh: tuổi thọ tính bằng giờ.",
              "note")
        spectrum = levels(self.d)
        if spectrum:
            r.say("Load spectrum: torque and speed of each level in % of T1 and n1, and its share of the life. The "
                  "formulas below are worked out for the level with the highest root stress; the damage of all levels "
                  "is added up according to Palmgren and Miner (ISO 6336-6).",
                  "Phổ tải: mô men và tốc độ mỗi mức tính theo % của T1 và n1, cùng tỉ lệ thời gian trong tuổi thọ. "
                  "Các công thức dưới đây tính cho mức có ứng suất chân răng lớn nhất; hư hại của mọi mức cộng dồn "
                  "theo Palmgren - Miner (ISO 6336-6).")
            r.table([r.t("Level", "Mức"), "T (%)", "n (%)", r.t("Share (%)", "Tỉ lệ (%)"), "T (N·m)", "n (rpm)", "h"],
                    [[str(n), fmt(s.torque), fmt(s.speed), fmt(s.share), fmt(at.project.load.torque, 2),
                      fmt(at.project.load.speed, 1), fmt(at.project.load.hours, 0)]
                     for n, (s, at) in enumerate(spectrum, 1)])
        rows: list[list[str | Node]] = []
        for g in self.d.gears:
            if g.shape == "carrier":
                continue
            m = material(g.spec)
            name = w(f"m_{g.spec.material}" if f"m_{g.spec.material}" in _materials() else "m_c45", self.lang)
            rows.append([self.name(g.index), name + (" *" if m.estimate else ""), fmt(m.e, 0), fmt(m.nu), fmt(m.sh),
                         fmt(m.sf)])
        r.table([r.t("Gear", "Bánh răng"), r.t("Material", "Vật liệu"), "E (MPa)", "ν", "σHlim (MPa)", "σFlim (MPa)"],
                rows, [3.2, 5.2, 2.1, 1.4, 2.3, 2.3])
        if any(material(g.spec).estimate for g in self.d.gears if g.shape != "carrier"):
            r.say("* Estimated limits, no standard gives them: confirm them with the data of the supplier or a test.",
                  "* Giới hạn ước lượng, không có trong tiêu chuẩn: cần xác nhận bằng số liệu nhà cung cấp hoặc thử "
                  "nghiệm.", "note")
        for m in self.meshes():
            g1, g2, i, j = self.pair(m)
            title = f"{self.name(g1.index)} - {self.name(g2.index)}"
            r.head(title, title, 2)
            try:
                self.whole, self.steps = rated(self.d, m)
                v, sub = self.whole, self
                if self.steps:
                    every = [_one(at, m) for _, at in spectrum]
                    at = heaviest(every)
                    v, sub = every[at], copy(self)
                    sub.d = spectrum[at][1]
                    sub.p = sub.d.project
            except (ValueError, ZeroDivisionError, OverflowError):
                r.say("The tooth proportions are outside what the method covers.",
                      "Kích thước răng nằm ngoài phạm vi của phương pháp.", "bad")
                continue
            if not v["ft"]:
                r.say("There is no torque: nothing to check.", "Không có mô men xoắn: không cần kiểm.", "note")
                continue
            if self.steps:
                r.say(f"Formulas for level {at + 1}:", f"Công thức tính cho mức {at + 1}:")
            if m.kind == "worm":
                sub._worm_strength(m, v)
            else:
                sub._loads(m, v)
                sub._cylinder(m, v)

    def loose(self) -> None:
        """Belt, chain and spline: their own simple checks."""
        r, p, g1 = self.r, self.p, self.d.gears[0]
        m = self.d.meshes[0]
        r.head("Loads", "Tải trọng")
        r.set("T_1", p.load.torque, "N·m")
        r.set("n_1", p.load.speed, "rpm")
        r.set("K_A", p.load.ka)
        r.known("T_1", "n_1", "K_A")
        v = _one(self.d, m)
        if not v["ft"]:
            return r.say("There is no torque: nothing to check.", "Không có mô men xoắn: không cần kiểm.", "note")
        if m.kind == "spline":
            r.set("l", m.values["bearing_l"], "mm")
            r.set("z", g1.z)
            r.eq("d_m", "\\frac{d_{a1} + d_{a2}}{2}", "mm", v["dm"], en="Mean diameter of the contact",
                 vi="Đường kính trung bình vùng tiếp xúc")
            r.eq("F_t", "\\frac{2000 \\cdot T_1}{d_m}", "N", v["ft"], en="Tangential force", vi="Lực vòng")
            r.eq("p_f", "\\frac{F_t \\cdot K_A}{0.75 \\cdot z \\cdot h_t \\cdot l}", "MPa", v["pressure"],
                 en=f"Pressure on the flanks, three quarters of the teeth carry over the length l = "
                    f"{fmt(m.values['bearing_l'])} mm",
                 vi=f"Áp suất trên mặt răng, tính 3/4 số răng chịu tải trên chiều dài l = "
                    f"{fmt(m.values['bearing_l'])} mm")
            r.say("Compare it with the pressure that shaft and hub material allow for this kind of fit (fixed, or "
                  "sliding under load). The shear of the shaft has to be checked separately.",
                  "So sánh với áp suất cho phép của vật liệu trục và moay-ơ theo kiểu lắp (cố định, hoặc trượt khi có "
                  "tải). Độ bền xoắn của trục phải kiểm riêng.", "note")
            return None
        r.eq("F_t", "\\frac{2000 \\cdot T_1}{d_1}", "N", v["ft"], en="Tangential force", vi="Lực vòng")
        r.eq("v", "\\frac{\\pi \\cdot d_1 \\cdot n_1}{60000}", "m/s", v["v"], en="Speed of the belt" if m.kind == "belt"
             else "Speed of the chain", vi="Vận tốc dây đai" if m.kind == "belt" else "Vận tốc xích")
        r.eq("T_2", "T_1 \\cdot i", "N·m", v["t2"], en="Torque of the second wheel, without losses",
             vi="Mô men trên bánh thứ hai, chưa kể tổn thất")
        if m.kind == "belt":
            r.set("b", m.values["belt_width"], "mm")
            r.known("b")
            r.eq("F_b", "\\frac{F_t \\cdot K_A}{b}", "N/mm", v["force_w"], en="Force per mm of belt width",
                 vi="Lực trên mỗi mm bề rộng đai")
            r.say("The admissible force depends on belt material, speed and teeth in mesh: take it from the data of "
                  "the belt maker, as the preload.",
                  "Lực cho phép phụ thuộc vật liệu đai, vận tốc và số răng ăn khớp: lấy theo số liệu nhà sản xuất đai, "
                  "lực căng ban đầu cũng vậy.", "note")
            return None
        r.set("F_B", CHAINS[p.chain].breaking, "N")
        r.known("F_B")
        s = r.eq("S", "\\frac{F_B}{F_t \\cdot K_A}", "", v["chain_s"], en="Static safety against the breaking load",
                 vi="Hệ số an toàn tĩnh so với lực phá hỏng")
        self.judge(s >= CHAIN_SAFETY, f"S = {fmt(s, 2)}", fmt(CHAIN_SAFETY))
        r.say("Wear, fatigue of plates and rollers and lubrication are not covered: use the power chart of the maker "
              "for the life.",
              "Chưa xét mài mòn, mỏi má xích và con lăn, và bôi trơn: dùng biểu đồ công suất của nhà sản xuất để "
              "tính tuổi thọ.", "note")
        return None

    def _loads(self, m: Mesh, v: dict[str, float]) -> None:
        g1, g2, i, j = self.pair(m)
        r, d, p = self.r, self.d, self.p
        a = d.placed[m.a]
        ft, speed, n1, n2 = _force(d, m)
        b = m.kind == "bevel"
        r.set("T_1", p.load.torque, "N·m")
        r.set("n_1", p.load.speed, "rpm")
        r.set("L_h", p.load.hours, "h")
        r.set(f"d_{{{i}}}", 2 * g1.r, "mm")
        if p.kind == "planetary":
            drive = d.gears[0] if d.placed[0].spin else d.gears[2]
            k = str(drive.index)
            r.set("N", p.planets)
            r.set(f"d_{{{k}}}", 2 * drive.r, "mm")
            r.eq("F_t", f"\\frac{{2000 \\cdot T_1}}{{N \\cdot d_{{{k}}}}}", "N", ft,
                 en="Tangential force of one of the N planets", vi="Lực vòng trên một trong N bánh hành tinh")
            rel = abs(a.spin - d.placed[1].orbit) * p.load.speed
            r.set("n_{rel}", rel, "rpm")
            r.say(f"Speed of {self.name(g1.index).lower()} against the carrier: {fmt(rel, 2)} rpm.",
                  f"Tốc độ {self.name(g1.index).lower()} so với cần dẫn: {fmt(rel, 2)} vòng/phút.")
            r.eq("v", f"\\frac{{\\pi \\cdot d_{{{i}}} \\cdot n_{{rel}}}}{{60000}}", "m/s", speed, en="Pitch line speed",
                 vi="Vận tốc vòng")
        else:
            if abs(abs(a.spin) - 1) > 1e-12:
                r.set("u_0", abs(a.spin))
                r.eq(f"n_{{{i}}}", "u_0 \\cdot n_1", "rpm", abs(a.spin) * p.load.speed,
                     en=f"Speed and torque of gear {i}, which makes {number(abs(a.spin))} turns per turn of the input",
                     vi=f"Tốc độ và mô men của bánh {i}, quay {number(abs(a.spin))} vòng khi đầu vào quay một vòng")
                r.eq(f"T_{{{i}}}", "\\frac{T_1}{u_0}", "N·m", p.load.torque / abs(a.spin))
            else:
                r.set(f"n_{{{i}}}", p.load.speed, "rpm")
                r.set(f"T_{{{i}}}", p.load.torque, "N·m")
            r.eq("F_t", f"\\frac{{2000 \\cdot T_{{{i}}}}}{{d_{{{i}}}}}", "N", ft, en="Tangential force", vi="Lực vòng")
            r.eq("v", f"\\frac{{\\pi \\cdot d_{{{i}}} \\cdot n_{{{i}}}}}{{60000}}", "m/s", speed, en="Pitch line speed",
                 vi="Vận tốc vòng")
        for k, cycles in ((i, n1), (j, n2)):
            r.set(f"N_{{L{k}}}", cycles)
        r.say("Load cycles in the whole life:", "Số chu kỳ tải trong cả tuổi thọ:")
        r.known(f"N_{{L{i}}}", f"N_{{L{j}}}")
        if b:
            b1 = g1.bevel
            assert b1
            r.say("The check uses the virtual spur gears at the middle of the face width, and 85 % of the width.",
                  "Kiểm bền theo cặp bánh răng trụ tương đương tại giữa bề rộng răng, với 85 % bề rộng làm việc.")
            r.set("b_1", b1.face, "mm")
            r.set("R", b1.cone, "mm")
            mod = "m_n" if g1.beta else "m"
            r.set(mod, g1.mn, "mm")
            r.eq("k_m", "1 - \\frac{b_1}{2 \\cdot R}", en="Size at the middle of the width",
                 vi="Tỉ lệ kích thước tại giữa bề rộng")
            r.eq("m_m", f"k_m \\cdot {mod}", "mm", v["mn"])
            r.set("F_{t0}", ft, "N")
            r.eq("F_t", "\\frac{F_{t0}}{k_m}", "N", v["ft"])
            r.set("v_0", speed, "m/s")
            r.eq("v", "k_m \\cdot v_0", "m/s", v["v"])
            r.eq("b", "0.85 \\cdot b_1", "mm", v["b"])

    def _cylinder(self, m: Mesh, v: dict[str, float]) -> None:
        g1, g2, i, j = self.pair(m)
        r, p, q = self.r, self.p, m.system
        load, ring, virtual = p.load, m.kind == "internal", m.kind == "bevel"
        self.begin(q)
        r.set("m_n", v["mn"], "mm")
        r.set("A", q.quality)
        r.set("K_A", load.ka)
        r.set("K_{H\\beta}", load.kb)
        kg = " \\cdot K_\\gamma" if v["kg"] != 1 else ""
        if kg:
            r.say("More than three planets do not share the load by themselves: Kγ.",
                  "Hơn ba bánh hành tinh thì tải không tự chia đều: hệ số Kγ.")
            r.set("K_\\gamma", v["kg"])
            r.known("K_\\gamma")
        r.set("b", v["b"], "mm")
        r.set("\\varepsilon_\\alpha", v["eps_a"])
        r.set("\\varepsilon_\\beta", v["eps_b"])
        r.set("\\alpha_{wt}", v["alpha_w"], "°")
        r.set("F_t", v["ft"], "N")
        r.set("v", v["v"], "m/s")
        sub = "v" if virtual else ""
        names = {k: (f"z_{{{sub}{n}}}", f"d_{{{sub}{n}}}", f"d_{{{sub}a{n}}}", f"x_{{{n}}}")
                 for k, n in (("1", i), ("2", j))}
        for k, (z, dd, da, x) in names.items():
            r.set(z, v[f"z{k}"])
            r.set(dd, v[f"d{k}"], "mm")
            r.set(da, v[f"da{k}"], "mm")
            r.set(x, v[f"x{k}"])
        z1, d1 = names["1"][0], names["1"][1]
        if m.kind == "rack":
            r.say("The rack counts as a gear with a very large number of teeth.",
                  "Thanh răng được coi như bánh răng có số răng rất lớn.")
        r.eq("u", f"\\frac{{{names['2'][0]}}}{{{z1}}}", "", v["u"])
        r.known(d1, "b", "m_n", "\\varepsilon_\\alpha", "\\varepsilon_\\beta")

        r.say("Dynamic factor KV (method C); K1 and K2 come from the table of the standard for this tolerance class "
              "and overlap ratio:",
              "Hệ số tải động KV (phương pháp C); K1 và K2 lấy từ bảng của tiêu chuẩn theo cấp chính xác và hệ số "
              "trùng khớp dọc:")
        r.set("K_1", v["k1"])
        r.set("K_2", v["k2"])
        r.known("K_1", "K_2")
        r.eq("w", "\\max\\left(\\frac{K_A" + kg + " \\cdot F_t}{b}; 100\\right)", "N/mm", v["line"])
        r.eq("c_v", f"\\frac{{v \\cdot {z1}}}{{100}} \\cdot \\sqrt{{\\frac{{u^2}}{{1 + u^2}}}}", "m/s", v["speed"])
        if v["speed"] <= 0.2:
            r.set("K_3", 2)
            r.known("K_3")
        else:
            r.eq("K_3", "\\max\\left(2.071 - 0.357 \\cdot c_v; 1\\right)", "", v["k3"])
        r.eq("K_V", "1 + \\left(\\frac{K_1}{w} + K_2\\right) \\cdot c_v \\cdot K_3", "", v["kv"])

        m1, m2 = material(g1.spec), material(g2.spec)
        for k, mat in ((i, m1), (j, m2)):
            r.set(f"E_{{{k}}}", mat.e, "MPa")
            r.set(f"\\nu_{{{k}}}", mat.nu)
            r.set(f"\\sigma_{{Hlim{k}}}", mat.sh, "MPa")
            r.set(f"\\sigma_{{Flim{k}}}", mat.sf, "MPa")
        r.eq("Z_E", f"\\sqrt{{\\frac{{1}}{{\\pi \\cdot \\left(\\frac{{1 - \\nu_{{{i}}}^2}}{{E_{{{i}}}}} + "
             f"\\frac{{1 - \\nu_{{{j}}}^2}}{{E_{{{j}}}}}\\right)}}}}", "", v["ze"], en="Elasticity factor (√MPa)",
             vi="Hệ số cơ tính vật liệu (√MPa)")
        r.eq("Z_H", "\\sqrt{\\frac{2 \\cdot \\cos\\beta_b \\cdot \\cos\\alpha_{wt}}{\\cos^2\\alpha_t \\cdot "
             "\\sin\\alpha_{wt}}}", "", v["zh"], en="Zone factor", vi="Hệ số hình dạng vùng tiếp xúc")
        if v["eps_a"] >= 1:
            e = v["eps_b"]
            f = "\\sqrt{\\frac{4 - \\varepsilon_\\alpha}{3} \\cdot \\left(1 - \\varepsilon_\\beta\\right) + " \
                "\\frac{\\varepsilon_\\beta}{\\varepsilon_\\alpha}}" if 0 < e < 1 else \
                "\\sqrt{\\frac{1}{\\varepsilon_\\alpha}}" if e >= 1 else "\\sqrt{\\frac{4 - \\varepsilon_\\alpha}{3}}"
            r.eq("Z_\\varepsilon", f, "", v["zeps"], en="Contact ratio factor", vi="Hệ số trùng khớp")
        else:
            r.set("Z_\\varepsilon", v["zeps"])
            r.known("Z_\\varepsilon")
        r.eq("Z_\\beta", "\\sqrt{\\frac{1}{\\cos\\beta}}", "", v["zbeta"], en="Helix angle factor",
             vi="Hệ số góc nghiêng răng")
        self._sharing("K_{H\\alpha}", "\\frac{1}{Z_\\varepsilon^2}", v["kha"], v["share"])
        s = "-" if ring else "+"
        r.eq("\\sigma_{H0}", f"Z_H \\cdot Z_E \\cdot Z_\\varepsilon \\cdot Z_\\beta \\cdot \\sqrt{{\\frac{{F_t}}"
             f"{{{d1} \\cdot b}} \\cdot \\frac{{u {s} 1}}{{u}}}}", "MPa", v["sh0"], en="Contact stress",
             vi="Ứng suất tiếp xúc")
        self._single_contact(v, names, ring)
        for k, n, g in (("1", i, g1), ("2", j, g2)):
            letter = "D" if k == "2" else "B"
            r.eq(f"\\sigma_{{H{n}}}", f"Z_{letter} \\cdot \\sigma_{{H0}} \\cdot \\sqrt{{K_A{kg} \\cdot K_V "
                 "\\cdot K_{H\\beta} \\cdot K_{H\\alpha}}", "MPa", v[f"sh{k}"])
            if self.steps:
                self._damage("H", k, n, LIFE[material(g.spec).life][0], v[f"shlim{k}"], self.name(g.index))
                continue
            r.set(f"N_{{L{n}}}", v[f"n{k}"])
            self._life_eq(f"Z_{{N{n}}}", LIFE[material(g.spec).life][0], n, v[f"zn{k}"], v[f"n{k}"])
            r.eq(f"S_{{H{n}}}", f"\\frac{{\\sigma_{{Hlim{n}}} \\cdot Z_{{N{n}}}}}{{\\sigma_{{H{n}}}}}", "", v[f"SH{k}"],
                 en=f"Pitting safety factor, {self.name(g.index).lower()}",
                 vi=f"Hệ số an toàn tiếp xúc, {self.name(g.index).lower()}")
            self.judge(v[f"SH{k}"] >= load.safety_h, f"SH = {fmt(v[f'SH{k}'], 3)}", fmt(load.safety_h))

        self._bending(m, v, names)

    def _sharing(self, symbol: str, limit: str, value: float, how: float) -> None:
        """KH alpha or KF alpha."""
        r = self.r
        if how == TABLE:
            r.say("Load sharing between the teeth, from the table of the standard:",
                  "Hệ số phân bố tải giữa các răng, theo bảng của tiêu chuẩn:")
            r.set(symbol, value)
            r.known(symbol)
            return
        f = f"\\max\\left({limit}; 1.2\\right)" if how == SPUR_LIMIT else \
            "\\max\\left(\\frac{\\varepsilon_\\alpha}{\\cos^2\\beta_b}; 1.4\\right)"
        r.eq(symbol, f, "", value, en="Load sharing between the teeth", vi="Hệ số phân bố tải giữa các răng")

    def _single_contact(self, v: dict[str, float], names: dict[str, tuple[str, ...]], ring: bool) -> None:
        """ZB and ZD."""
        r = self.r
        r.say("Contact stress at the inner points of single contact, compared with the pitch point (ZB for the first "
              "gear, ZD for the second):",
              "Ứng suất tiếp xúc tại điểm trong của vùng ăn khớp một đôi răng so với tâm ăn khớp (ZB cho bánh thứ "
              "nhất, ZD cho bánh thứ hai):")
        for k in ("1", "2"):
            _, dd, da, _ = names[k]
            r.eq(f"t_{k}", f"\\sqrt{{\\left(\\frac{{{da}}}{{{dd} \\cdot \\cos\\alpha_t}}\\right)^2 - 1}}")
        z = [names[k][0] for k in ("1", "2")]
        r.eq("\\Delta", "\\max\\left(\\varepsilon_\\alpha; 1\\right) - 1")
        for n, letter in enumerate("BD"):
            if ring and n:
                r.set("Z_D", 1)
                r.known("Z_D")
                break
            a, b = (n, 1 - n)
            sign = "+" if ring else "-"
            one = f"\\left(t_{a + 1} - \\frac{{2 \\cdot \\pi}}{{{z[a]}}}\\right)"
            two = f"\\left(t_{b + 1} {sign} \\Delta \\cdot \\frac{{2 \\cdot \\pi}}{{{z[b]}}}\\right)"
            r.eq(f"M_{n + 1}", f"\\frac{{\\tan\\alpha_{{wt}}}}{{\\sqrt{{{one} \\cdot {two}}}}}", "", v[f"m{n + 1}"])
            r.eq(f"Z_{letter}", f"\\max\\left(M_{n + 1} - \\min\\left(\\varepsilon_\\beta; 1\\right) \\cdot "
                 f"\\left(M_{n + 1} - 1\\right); 1\\right)", "", v[f"zb{n + 1}"])

    def _life_eq(self, symbol: str, c: Curve, n: str, want: float, cycles: float) -> None:
        r = self.r
        if cycles < 1:
            r.set(symbol, want)
            r.known(symbol)
            return
        power = round(math.log10(c.cycles))
        lead = c.cycles / 10**power
        if lead < 1:
            power, lead = power - 1, lead * 10
        top = f"10^{power}" if abs(lead - 1) < 1e-9 else f"{lead:g} \\cdot 10^{power}"
        f = f"\\left(\\frac{{{top}}}{{N_{{L{n}}}}}\\right)^{{{c.steep if cycles <= c.cycles else c.flat:g}}}"
        f = f"\\min\\left({f}; {c.most:g}\\right)" if cycles <= c.cycles or not c.least else \
            f"\\max\\left({f}; {c.least:g}\\right)"
        r.eq(symbol, f, "", want, en="Life factor", vi="Hệ số tuổi thọ")

    def _damage(self, kind: str, k: str, n: str, c: Curve, limit: float, name: str) -> None:
        """Safety under a load spectrum. `limit`: the stress for a life factor of 1."""
        r, load = self.r, self.p.load
        s, factor = self.whole[f"S{kind}{k}"], "Z" if kind == "H" else "Y"
        what = r.t("flanks", "tiếp xúc") if kind == "H" else r.t("tooth root", "uốn chân răng")
        r.say(f"Safety factor of the {what}, {name.lower()}: the largest S for which the damage of all levels stays "
              f"below 1. {factor}N is the life factor that a level needs, N the number of cycles that belongs to it.",
              f"Hệ số an toàn {what}, {name.lower()}: S lớn nhất mà tổng hư hại của mọi mức không vượt quá 1. "
              f"{factor}N là hệ số tuổi thọ mà mức tải cần, N là số chu kỳ cho phép tương ứng.")
        r.blocks.append(Formula([[parse(f"{factor}_N = \\frac{{S \\cdot \\sigma_{kind}}}"
                                        f"{{\\sigma_{{{'Hlim' + n if kind == 'H' else 'lim'}}}}}"),
                                  Node("sign", ";\u2003"),
                                  parse("D = \\frac{n_1}{N_1} + \\frac{n_2}{N_2} + \\ldots \\le 1")]]))
        rows: list[list[str | Node]] = []
        total = 0.0
        for at, step in enumerate(self.steps, 1):
            stress, cycles = step[f"s{kind.lower()}{k}"], step[f"n{k}"]
            need = s * stress / limit
            most = c.cycles_at(need * (1 - 1e-9))
            part = cycles / most if most else 0.0
            total += part
            rows.append([str(at), fmt(stress, 2), parse(number(round(cycles))), fmt(need, 3),
                         parse(number(most)), fmt(part, 4)])
        r.table([r.t("Level", "Mức"), f"σ{kind} (MPa)", r.t("Cycles n", "Số chu kỳ n"), f"{factor}N",
                 r.t("Allowed N", "Cho phép N"), "n / N"], rows)
        r.set("D", total)
        r.set(f"S_{{{kind}{n}}}", s)
        r.known("D", f"S_{{{kind}{n}}}")
        if total < 0.999:
            r.say("The damage stays below 1: the endurance limit, or the largest life factor of the material, decides.",
                  "Tổng hư hại nhỏ hơn 1: giới hạn mỏi dài hạn, hoặc hệ số tuổi thọ lớn nhất của vật liệu, quyết định.",
                  "note")
        least = load.safety_h if kind == "H" else load.safety_f
        self.judge(s >= least, f"S{kind} = {fmt(s, 3)}", fmt(least))

    def _face_load(self, v: dict[str, float]) -> None:
        """KF beta from KH beta."""
        r = self.r
        if not v["slim"]:
            r.set("K_{F\\beta}", v["kfb"])
            why = ("crowned teeth", "răng có bù lồi (crowning)") if self.p.load.crowned else \
                ("not split up for this kind of gear", "không tách riêng cho loại bánh răng này")
            r.say(f"KFβ = KHβ ({why[0]}):", f"KFβ = KHβ ({why[1]}):")
            return r.known("K_{F\\beta}")
        r.set("h", v["tall"], "mm")
        r.say("Load distribution over the face width for the root; h is the larger tooth height of the pair:",
              "Hệ số phân bố tải theo bề rộng răng cho chân răng; h là chiều cao răng lớn hơn của cặp:")
        r.eq("k_b", "\\max\\left(\\frac{b}{h}; 3\\right)", "", v["slim"])
        r.eq("N_F", "\\frac{k_b^2}{1 + k_b + k_b^2}", "", v["nf"])
        r.eq("K_{F\\beta}", "K_{H\\beta}^{N_F}", "", v["kfb"])
        return None

    def _rim(self, v: dict[str, float], k: str, n: str, ring: bool) -> str:
        """YB: thin material behind the teeth. The factor for the stress formula."""
        r, y = self.r, f"Y_{{B{n}}}"
        if v[f"yb{k}"] == 1:
            return ""
        r.set("s_R", v[f"back{k}"], "mm")
        r.known("s_R")
        if v[f"back{k}"] < 0.01 * (v["mn"] if ring else v[f"h{k}"]):
            r.set(y, v[f"yb{k}"])
            r.known(y)
        elif ring:
            r.eq(y, "1.15 \\cdot \\ln\\left(\\frac{8.324 \\cdot m_n}{s_R}\\right)", "", v[f"yb{k}"],
                 en="Thin rim behind the teeth, below 3.5 modules", vi="Vành mỏng sau chân răng, dưới 3.5 lần module")
        else:
            r.set("h", v[f"h{k}"], "mm")
            r.eq(y, "1.6 \\cdot \\ln\\left(\\frac{2.242 \\cdot h}{s_R}\\right)", "", v[f"yb{k}"],
                 en="Thin rim below the teeth, less than 1.2 times the tooth height h",
                 vi="Vành mỏng dưới chân răng, dưới 1.2 lần chiều cao răng h")
        if v[f"back{k}"] < THIN[ring] * (v["mn"] if ring else v[f"h{k}"]):
            r.say("The rim is thinner than the factor covers: the real root stress can be higher.",
                  "Vành mỏng hơn phạm vi áp dụng của hệ số này: ứng suất thật có thể cao hơn.", "bad")
        return f" \\cdot {y}"

    def _bending(self, m: Mesh, v: dict[str, float], names: dict[str, tuple[str, ...]]) -> None:
        g1, g2, i, j = self.pair(m)
        r = self.r
        kg = " \\cdot K_\\gamma" if v["kg"] != 1 else ""
        r.say("Bending of the tooth root. Lengths in the form factor are multiples of the module.",
              "Uốn chân răng. Các chiều dài trong hệ số dạng răng tính theo bội số của module.")
        r.eq("\\varepsilon_{\\alpha n}", "\\max\\left(\\frac{\\varepsilon_\\alpha}{\\cos^2\\beta_b}; 1\\right)", "",
             v["ean_1"])
        r.set("\\beta^°", min(self.r.values["\\beta"].v, 30), "", "")
        r.eq("Y_\\beta", "\\max\\left(1 - \\min\\left(\\varepsilon_\\beta; 1\\right) \\cdot \\frac{\\beta^°}{120}; "
             "0.75\\right)", "", v["ybeta"], en="Helix angle factor (β in degrees, at most 30)",
             vi="Hệ số góc nghiêng răng (β tính bằng độ, tối đa 30)")
        if v["share"] == SPUR_LIMIT:
            r.eq("Y_\\varepsilon", "0.25 + \\frac{0.75}{\\varepsilon_{\\alpha n}}", "", v["yeps"],
                 en="Contact ratio factor", vi="Hệ số trùng khớp")
        self._sharing("K_{F\\alpha}", "\\frac{1}{Y_\\varepsilon}", v["kfa"], v["share"])
        self._face_load(v)
        for k, n, g in (("1", i, g1), ("2", j, g2)):
            ring = k == "2" and m.kind == "internal"
            if f"yf_{k}" not in v:
                r.say(f"{self.name(g.index)}: the root stress is not calculated, the form factor needs a rounding "
                      "between flank and root circle.",
                      f"{self.name(g.index)}: không tính ứng suất chân răng, hệ số dạng răng cần góc lượn giữa mặt "
                      "răng và vòng chân.", "note")
                continue
            if ring:
                r.set(f"d_{{f{n}}}", 2 * g.rf, "mm")
                self._ring_form(v, k, n, (*names[k], f"d_{{f{n}}}"))
            else:
                self._form(v, k, n, names[k])
            rim = self._rim(v, k, n, ring)
            r.eq(f"\\sigma_{{F{n}}}", f"\\frac{{F_t}}{{b \\cdot m_n}} \\cdot Y_{{F{n}}} \\cdot Y_{{S{n}}} \\cdot "
                 f"Y_\\beta{rim} \\cdot K_A{kg}" " \\cdot K_V \\cdot K_{F\\beta} \\cdot K_{F\\alpha}", "MPa",
                 v[f"sf{k}"], en=f"Root stress, {self.name(g.index).lower()}",
                 vi=f"Ứng suất uốn chân răng, {self.name(g.index).lower()}")
            r.set(f"N_{{L{n}}}", v[f"n{k}"])
            self._root_safety(k, n, v[f"yn{k}"], v[f"SF{k}"], g, v[f"yd{k}"])

    def _root_safety(self, k: str, n: str, yn: float, safety: float, g: Gear, yd: float = 1.0) -> None:
        r, m, least = self.r, material(g.spec), self.p.load.safety_f
        both = ""
        if yd != 1:
            r.say("This gear is driven and drives: its teeth are bent to both sides in turn.",
                  "Bánh này vừa bị dẫn vừa dẫn động: răng bị uốn luân phiên hai chiều.")
            r.set(f"Y_{{D{n}}}", yd)
            r.known(f"Y_{{D{n}}}")
            both = f" \\cdot Y_{{D{n}}}"
        curve = LIFE[m.life][1]
        if self.steps:
            r.set(f"\\sigma_{{Flim{n}}}", m.sf, "MPa")
            r.eq("\\sigma_{lim}", f"2 \\cdot \\sigma_{{Flim{n}}}{both}", "MPa",
                 en="Root stress for a life factor of 1 (2: stress correction factor of the test gears)",
                 vi="Ứng suất chân răng ứng với hệ số tuổi thọ bằng 1 (2: hệ số hiệu chỉnh ứng suất của bánh răng thử)")
            return self._damage("F", k, n, curve, 2 * m.sf * yd, self.name(g.index))
        self._life_eq(f"Y_{{N{n}}}", curve, n, yn, r.values[f"N_{{L{n}}}"].v)
        r.eq(f"S_{{F{n}}}", f"\\frac{{2 \\cdot \\sigma_{{Flim{n}}} \\cdot Y_{{N{n}}}{both}}}{{\\sigma_{{F{n}}}}}", "",
             safety,
             en="Bending safety factor (2: stress correction factor of the test gears)",
             vi="Hệ số an toàn uốn (2: hệ số hiệu chỉnh ứng suất của bánh răng thử)")
        return self.judge(safety >= least, f"SF = {fmt(safety, 3)}", fmt(least))

    def _ring_form(self, v: dict[str, float], k: str, n: str, names: tuple[str, ...]) -> None:
        """Y_F and Y_S of a ring gear: its root is the arc that is drawn between flank and root circle."""
        r = self.r
        z, d, da, x, df = names

        def got(key: str) -> float:
            return v[f"{key}_{k}"]

        r.say(f"Form factor and stress correction factor, gear {n} (internal teeth). Critical section where the "
              "tangent of the root rounding ρF makes 60° with the middle of the tooth, taken from the profile itself:",
              f"Hệ số dạng răng YF và hệ số tập trung ứng suất YS, bánh {n} (răng trong). Tiết diện nguy hiểm tại nơi "
              "tiếp tuyến góc lượn chân răng ρF hợp 60° với đường tâm răng, tính trực tiếp từ biên dạng:")
        r.set("\\rho_F", got("rho"))
        r.known(df, "\\rho_F")
        r.eq("z_n", f"\\frac{{{z}}}{{\\cos^2\\beta_b \\cdot \\cos\\beta}}", "", got("zn"))
        r.eq("d_{an}", f"z_n + \\frac{{{da} - {d}}}{{m_n}}", "", got("dan"))
        r.eq("d_{fn}", f"z_n + \\frac{{{df} - {d}}}{{m_n}}", "", got("dfn"))
        r.eq("d_{bn}", "z_n \\cdot \\cos\\alpha_n")
        r.set("\\inv\\alpha_n", math.tan(math.radians(r.values["\\alpha_n"].v)) - math.radians(r.values["\\alpha_n"].v))
        r.eq("\\psi_b", f"\\frac{{\\frac{{\\pi}}{{2}} - 2 \\cdot {x} \\cdot \\tan\\alpha_n}}{{z_n}} - \\inv\\alpha_n",
             "°", got("psi"), en="Half the tooth angle at the base circle", vi="Nửa góc răng tại vòng cơ sở")
        r.eq("d_c", "d_{fn} - 2 \\cdot \\rho_F", "", got("dc"), en="Centre of the rounding", vi="Tâm góc lượn")
        r.eq("\\alpha_c", "\\arccos\\left(\\frac{d_{bn}}{d_c}\\right)", "°", got("ac"))
        r.eq("\\psi_c", "\\psi_b + \\inv\\alpha_c + \\frac{2 \\cdot \\rho_F}{d_{bn}}", "°", got("psc"))
        r.eq("s_{Fn}", "d_c \\cdot \\sin\\psi_c - \\rho_F", "", got("sfn"), en="Thickness of the critical section",
             vi="Chiều dày tiết diện nguy hiểm")
        r.eq("d_{en}", "2 \\cdot \\sqrt{\\left(\\frac{1}{2} \\cdot \\sqrt{d_{an}^2 - d_{bn}^2} + \\pi \\cdot "
             "\\cos\\alpha_n \\cdot \\left(\\varepsilon_{\\alpha n} - 1\\right)\\right)^2 + "
             "\\left(\\frac{d_{bn}}{2}\\right)^2}", "", got("den"), en="Outer point of single contact",
             vi="Điểm ngoài của vùng ăn khớp một đôi răng")
        r.eq("\\alpha_{en}", "\\arccos\\left(\\frac{d_{bn}}{d_{en}}\\right)", "°", got("aen"))
        r.eq("\\alpha_{Fen}", "\\psi_b + \\tan\\alpha_{en}", "°", got("afe"))
        r.eq("h_{Fe}", "\\frac{1}{2} \\cdot \\left(d_c \\cdot \\cos\\psi_c + \\sqrt{3} \\cdot \\rho_F - "
             "\\frac{d_{bn}}{\\cos\\alpha_{Fen}}\\right)", "", got("hfe"))
        self._factors(n, got("yf"), got("ys"))

    def _form(self, v: dict[str, float], k: str, n: str, names: tuple[str, ...]) -> None:
        """Y_F and Y_S."""
        r = self.r
        z, d, da, x = names

        def got(key: str) -> float:
            return v[f"{key}_{k}"]

        r.say(f"Form factor and stress correction factor, gear {n}:",
              f"Hệ số dạng răng YF và hệ số tập trung ứng suất YS, bánh {n}:")
        r.set("\\rho^*", got("rho"))
        r.eq("z_n", f"\\frac{{{z}}}{{\\cos^2\\beta_b \\cdot \\cos\\beta}}", "", got("zn"))
        r.eq("E", "\\frac{\\pi}{4} - h_f^* \\cdot \\tan\\alpha_n - \\frac{\\left(1 - \\sin\\alpha_n\\right) \\cdot "
             "\\rho^*}{\\cos\\alpha_n}", "", got("e"))
        r.eq("G", f"\\rho^* - h_f^* + {x}", "", got("g"))
        r.eq("H", "\\frac{2}{z_n} \\cdot \\left(\\frac{\\pi}{2} - E\\right) - \\frac{\\pi}{3}", "", got("h"))
        r.eq("\\theta", "\\frac{2 \\cdot G}{z_n} \\cdot \\tan\\theta - H", "°", got("theta"), implicit=True)
        r.eq("s_{Fn}", "z_n \\cdot \\sin\\left(\\frac{\\pi}{3} - \\theta\\right) + \\sqrt{3} \\cdot "
             "\\left(\\frac{G}{\\cos\\theta} - \\rho^*\\right)", "", got("sfn"))
        r.eq("\\rho_F", "\\rho^* + \\frac{2 \\cdot G^2}{\\cos\\theta \\cdot \\left(z_n \\cdot \\cos^2\\theta - "
             "2 \\cdot G\\right)}", "", got("rf"))
        r.eq("d_{an}", f"z_n + \\frac{{{da} - {d}}}{{m_n}}", "", got("dan"))
        r.eq("d_{bn}", "z_n \\cdot \\cos\\alpha_n")
        r.eq("d_{en}", "2 \\cdot \\sqrt{\\left(\\frac{1}{2} \\cdot \\sqrt{d_{an}^2 - d_{bn}^2} - \\pi \\cdot "
             "\\cos\\alpha_n \\cdot \\left(\\varepsilon_{\\alpha n} - 1\\right)\\right)^2 + "
             "\\left(\\frac{d_{bn}}{2}\\right)^2}", "", got("den"))
        r.eq("\\alpha_{en}", "\\arccos\\left(\\frac{d_{bn}}{d_{en}}\\right)", "°", got("aen"))
        r.eq("\\gamma_e", f"\\frac{{\\frac{{\\pi}}{{2}} + 2 \\cdot {x} \\cdot \\tan\\alpha_n}}{{z_n}} + "
             "\\inv\\alpha_n - \\inv\\alpha_{en}", "°", got("ge"))
        r.eq("\\alpha_{Fen}", "\\alpha_{en} - \\gamma_e", "°", got("afe"))
        r.eq("h_{Fe}", "\\frac{1}{2} \\cdot \\left(\\left(\\cos\\gamma_e - \\sin\\gamma_e \\cdot "
             "\\tan\\alpha_{Fen}\\right) \\cdot d_{en} - z_n \\cdot \\cos\\left(\\frac{\\pi}{3} - \\theta\\right) - "
             "\\frac{G}{\\cos\\theta} + \\rho^*\\right)", "", got("hfe"))
        self._factors(n, got("yf"), got("ys"))

    def _factors(self, n: str, yf: float, ys: float) -> None:
        r = self.r
        r.eq(f"Y_{{F{n}}}", "\\frac{6 \\cdot h_{Fe} \\cdot \\cos\\alpha_{Fen}}{s_{Fn}^2 \\cdot \\cos\\alpha_n}", "", yf)
        r.eq("L", "\\frac{s_{Fn}}{h_{Fe}}")
        r.eq("q_s", "\\frac{s_{Fn}}{2 \\cdot \\rho_F}")
        r.eq(f"Y_{{S{n}}}", "\\left(1.2 + 0.13 \\cdot L\\right) \\cdot q_s^{\\frac{1}{1.21 + \\frac{2.3}{L}}}", "", ys)

    def _worm_strength(self, m: Mesh, v: dict[str, float]) -> None:
        r, p = self.r, self.p
        g2 = self.d.gears[1]
        r.say("Root of the wheel teeth, power loss and sliding speed. Wear and pitting of the flanks are not covered: "
              "ISO 14521 needs the real contact of a throated wheel.",
              "Tính chân răng bánh vít, tổn thất công suất và vận tốc trượt. Chưa tính mòn và tróc rỗ mặt răng: ISO "
              "14521 cần vùng tiếp xúc thật của bánh vít ôm.")
        r.set("T_1", p.load.torque, "N·m")
        r.set("n_1", p.load.speed, "rpm")
        r.set("i", m.values["ratio"])
        r.set("\\eta", m.values["efficiency"] / 100)
        r.set("\\gamma", m.values["lead_angle"], "°")
        r.eq("T_2", "T_1 \\cdot i \\cdot \\eta", "N·m", v["t2"], en="Output torque", vi="Mô men đầu ra")
        r.eq("F_{t2}", "\\frac{2000 \\cdot T_2}{d_2}", "N", v["ft"], en="Tangential force of the wheel",
             vi="Lực vòng trên bánh vít")
        r.eq("v_s", "\\frac{\\pi \\cdot d_1 \\cdot n_1}{60000 \\cdot \\cos\\gamma}", "m/s", v["v"], en="Sliding speed",
             vi="Vận tốc trượt")
        r.eq("P_V", "\\frac{2 \\cdot \\pi \\cdot n_1}{60} \\cdot T_1 \\cdot \\left(1 - \\eta\\right)", "W", v["loss"],
             en="Power loss", vi="Tổn thất công suất")
        q = m.system
        self.begin(q)
        r.set("z_2", g2.z)
        r.set("x_2", g2.x)
        r.set("d_2", 2 * g2.r, "mm")
        r.set("d_{a2}", 2 * g2.ra, "mm")
        r.eq("\\varepsilon_{\\alpha n}", "\\frac{1}{\\cos^2\\beta_b}", "", v["ean_2"],
             en="The whole load on one tooth, contact ratio 1", vi="Toàn bộ tải đặt trên một răng, hệ số trùng khớp 1")
        r.known("m_n", "\\beta", "h_f^*")
        self._form(v, "2", "2", ("z_2", "d_2", "d_{a2}", "x_2"))
        r.set("b_2", v["b"], "mm")
        r.set("\\sigma_{Flim2}", v["sflim2"], "MPa")
        r.set("N_{L2}", v["n2"])
        r.say(f"Face width that the worm covers: b = {fmt(v['b'], 3)} mm. Load cycles: {fmt(v['n2'], 0)}.",
              f"Bề rộng răng được trục vít ôm: b = {fmt(v['b'], 3)} mm. Số chu kỳ tải: {fmt(v['n2'], 0)}.")
        r.eq("\\sigma_{F2}", "\\frac{F_{t2}}{b_2 \\cdot m_n} \\cdot Y_{F2} \\cdot Y_{S2} \\cdot K_A", "MPa", v["sf2"],
             en="Root stress of the wheel", vi="Ứng suất uốn chân răng bánh vít")
        self._root_safety("2", "2", v["yn2"], v["SF2"], g2)

    # the end

    def closing(self, notes: list[str]) -> None:
        r, d = self.r, self.d
        r.head("Results", "Tổng hợp kết quả")
        keys = ["z", "x", "d", "da", "df", "db", "h", "delta", "span_k", "span", "pin", "over_pins", "outer",
                "flange_d", "throat_r", "pins", "pin_d", "pin_l", "volume"]
        values = [gear_values(g, system_of(d, g)) for g in d.gears]
        for at in range(0, len(d.gears), 5):
            part = range(at, min(at + 5, len(d.gears)))
            rows: list[list[str | Node]] = []
            for k in keys:
                if any(k in values[n] for n in part):
                    unit = {**dict.fromkeys(("z", "x", "span_k", "pins"), ""), "delta": " (°)",
                            "volume": " (mm³)"}.get(k, " (mm)")
                    numbers = [fmt(values[n][k], 3) if k in values[n] else "–" for n in part]
                    rows.append([w(k, self.lang) + unit, *numbers])
            wide = 11.5 / len(part)
            r.table([r.t("Quantity", "Đại lượng"), *(self.name(n + 1) for n in part)], rows,
                    [5.0, *([min(wide, 5.5)] * len(part))])
        r.head("Remarks of the design check", "Nhận xét khi kiểm tra thiết kế")
        if notes:
            for n in notes:
                r.blocks.append(Para(n, "bullet"))
        else:
            r.say("The check of the design found no problems.", "Kiểm tra thiết kế không phát hiện vấn đề.", "good")
        r.head("Basis and limits", "Cơ sở tính toán và giới hạn áp dụng")
        kind = self.p.kind
        toothed = [("ISO 53, ISO 21771-1: geometry of involute gears.",
                    "ISO 53, ISO 21771-1: hình học bánh răng thân khai."),
                   ("ISO 1328-1:2013: flank tolerances.", "ISO 1328-1:2013: dung sai mặt răng."),
                   ("ISO 6336-1, -2, -3: load capacity of spur and helical gears.",
                    "ISO 6336-1, -2, -3: khả năng tải của bánh răng trụ.")]
        basis = {
            "belt": [("Tooth forms of the belt profiles from published pulley data; the makers do not publish the "
                      "exact form of every profile.",
                      "Biên dạng răng đai theo số liệu puli đã công bố; không phải hãng nào cũng công bố biên dạng "
                      "chính xác.")],
            "chain": [("ISO 606 (edition of 1982): dimensions of chains, tooth forms of sprockets.",
                       "ISO 606 (bản 1982): kích thước xích, biên dạng răng đĩa xích.")],
            "spline": [("DIN 5480-1: dimensions of involute splines.", "DIN 5480-1: kích thước then hoa thân khai.")],
        }.get(kind, toothed)
        for en, vi in (*basis, ("DIN 6885-1: keys and keyways.", "DIN 6885-1: then và rãnh then.")):
            r.say(en, vi, "bullet")
        en, vi = {
            "belt": ("Check a printed or milled sample of the pulley with the real belt before a series is made.",
                     "Nên thử một puli mẫu với đai thật trước khi làm hàng loạt."),
            "chain": ("The formulas were not compared with the present edition of the standard.",
                      "Các công thức chưa được đối chiếu với phiên bản hiện hành của tiêu chuẩn."),
            "spline": ("The tolerance classes of DIN 5480 are not calculated; the backlash is an input of the user.",
                       "Chưa tính cấp dung sai của DIN 5480; khe hở cạnh răng do người dùng nhập."),
        }.get(kind, ("The formulas of ISO 1328-1 and ISO 6336 were compared with published examples, not with the text "
                     "of the standards.",
                     "Các công thức ISO 1328-1 và ISO 6336 đã đối chiếu với ví dụ công bố, chưa đối chiếu với bản "
                     "gốc của tiêu chuẩn."))
        r.say(en + " Loads, load distribution and material data are inputs of the user. The strength check is for a "
              "first design; an engineer has to confirm it before a drive that people depend on is made.",
              vi + " Tải trọng, hệ số phân bố tải và số liệu vật liệu do người dùng nhập. Phần kiểm bền dùng cho "
              "thiết kế sơ bộ; cần kỹ sư xác nhận trước khi chế tạo bộ truyền có liên quan tới an toàn.", "note")


def _materials() -> set[str]:
    from .words import WORDS

    return {k for k in WORDS if k.startswith("m_")}


def build(p: Project, lang: Lang, notes: list[str] | None = None, picture: bytes | None = None) -> Report:
    d = design(p)
    c = _Calc(d, lang)
    r = c.r
    if picture:
        r.blocks.append(Picture(picture, 13.5, r.t("The set in 3D", "Mô hình 3D")))
    c.inputs()
    drawn = sheet(p, Options(views=("front", "section"), table=False, dims=True, lang=lang))
    r.blocks.append(Picture(drawn, 16, r.t("Views with the main dimensions (mm)",
                                                   "Hình chiếu và kích thước chính (mm)")))
    if p.kind == "worm":
        c.worm()
        c.begin(d.meshes[0].system)
        c.r.set("\\inv\\alpha_t", math.tan(d.gears[1].alpha_t) - d.gears[1].alpha_t)
    elif p.kind == "bevel":
        c.bevel()
    elif p.kind in ("belt", "chain"):
        c.wheels()
        c.loop()
    elif p.kind == "spline":
        c.spline()
        c.systems()
        r.head("Dimensions of the teeth", "Kích thước răng")
        for g in d.gears:
            c.gear(g)
        c.spline_contact()
    else:
        c.systems()
        meshes = [m for m in c.meshes() if m.kind in ("external", "internal")]
        if meshes:
            r.head("Centre distance and profile shift", "Khoảng cách trục và dịch chỉnh")
            for m in meshes:
                c.centre(m)
        elif p.kind == "rack":
            r.head("Mounting distance", "Khoảng cách lắp")
            r.set("d_1", 2 * d.gears[0].r, "mm")
            r.set("x_1", d.gears[0].x)
            r.eq("a", "\\frac{d_1}{2} + x_1 \\cdot m_n", "mm", d.pair["a"],
                 en="From the axis of the pinion to the reference line of the rack",
                 vi="Từ trục bánh răng tới đường chia của thanh răng")
        r.head("Dimensions of the gears", "Kích thước từng bánh răng")
        for g in d.gears:
            c.gear(g)
        if d.meshes:
            r.head("Contact ratio and clearances", "Hệ số trùng khớp và khe hở")
            for m in c.meshes():
                c.contact(m)
    c.motion()
    if p.load.on and d.meshes:
        c.strength()
    c.closing(notes or [])
    for line in r.mismatches:
        log.warning("report: %s", line)
    return r


# --- a picture of the drawing --------------------------------------------------------------------

def raster(s: Any, wide: int = 2000) -> bytes:
    """The sheet as PNG, for Word and PDF."""
    from PIL import Image, ImageChops, ImageDraw, ImageFont

    from .drawing import SMALL, Arrow, Circle, Dim, Hatch, Poly, Round, Text, ends, letters, runs

    x0, y0, x1, y1 = s.box()
    pad = 2 * s.h
    across, up = x1 - x0 + 2 * pad, y1 - y0 + 2 * pad
    k = 2 * wide / max(across, up / 1.3)  # a tall sheet is not wider than its page needs, nor hundreds of MB
    size = (max(int(across * k), 10), max(int(up * k), 10))
    image = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(image)
    unit = s.h / 3.5 * k  # one mm of paper
    font = _font(max(int(1.35 * s.h * k), 8), ImageFont)

    def at(p: tuple[float, float]) -> tuple[float, float]:
        return (p[0] - x0 + pad) * k, (y1 + pad - p[1]) * k

    def line(pts: list[tuple[float, float]], color: str, w_: float, dash: tuple[float, ...] = ()) -> None:
        q = [at(p) for p in pts]
        if len(q) > 60:  # without the points that fall on the same pixel of the picture
            kept = [q[0]]
            for c in q[1:-1]:
                if abs(c[0] - kept[-1][0]) + abs(c[1] - kept[-1][1]) > 2:
                    kept.append(c)
            q = [*kept, q[-1]]
        if not dash:
            draw.line(q, fill=color, width=max(round(w_ * unit), 2), joint="curve")
            return
        steps, n, left, on = [v * unit for v in dash], 0, dash[0] * unit, True
        for a, b in zip(q, q[1:], strict=False):
            length, done = math.dist(a, b), 0.0
            while length - done > 1e-9:
                part = min(left, length - done)
                if on:
                    e = [(a[i] + (b[i] - a[i]) * (done + v) / length) for v in (0, part) for i in (0, 1)]
                    draw.line(e, fill=color, width=max(round(w_ * unit), 2))
                done += part
                left -= part
                if left <= 1e-9:
                    n = (n + 1) % len(steps)
                    left, on = steps[n], not on

    small = _font(max(int(1.35 * s.h * k * SMALL), 6), ImageFont)

    def write(pen: Any, x: float, y: float, value: str, anchor: str, color: Any, rich: bool) -> None:
        parts = [(t, small if low else font, low) for t, low in (runs(value) if rich else [(value, False)])]
        x -= sum(f.getlength(t) for t, f, _ in parts) * {"left": 0, "middle": 0.5, "right": 1}[anchor]
        for t, f, low in parts:
            pen.text((x, y + (0.3 * s.h * k if low else 0)), t, fill=color, font=f, anchor="ls")
            x += f.getlength(t)

    def text(p: tuple[float, float], value: str, anchor: str, turn: float = 0.0, color: str = "#111111",
             rich: bool = False) -> None:
        if not turn:
            return write(draw, *at(p), value, anchor, color, rich)
        tile = Image.new("L", (int(font.getlength(value)) + 8, int(2 * s.h * k)), 0)
        write(ImageDraw.Draw(tile), tile.width / 2, tile.height * 0.75, value, "middle", 255, rich)
        turned = tile.rotate(turn, expand=True, resample=Image.Resampling.BICUBIC)
        u, v = at(p)
        rad = math.radians(turn)
        cx, cy = u - tile.height * 0.25 * math.sin(rad), v - tile.height * 0.25 * math.cos(rad)
        corner = int(cx - turned.width / 2), int(cy - turned.height / 2)
        image.paste(Image.new("RGB", turned.size, color), corner, turned)
        return None

    def arrow(p: tuple[float, float], a: float, color: str = "#0a4f86") -> None:
        c, q = math.cos(a), math.sin(a)
        x, y = p[0] - s.h * c, p[1] - s.h * q
        u, v = s.h / 6 * q, s.h / 6 * c
        draw.polygon([at(p), at((x - u, y + v)), at((x + u, y - v))], fill=color)

    looks = {"OUTLINE": ("#111111", 0.5, ()), "THIN": ("#777777", 0.2, ()), "HIDDEN": ("#444444", 0.25, (3, 1.5)),
             "CENTER": ("#b03020", 0.2, (8, 1.5, 1.2, 1.5)), "ACCENT": ("#b86210", 0.5, ()),
             "BLUE": ("#2563a8", 0.35, ()), "GREEN": ("#2e7d32", 0.35, ())}
    fills = {"SHADE": "#fbebd9", "SHADE2": "#e1eaf4", "BLANK": "#ffffff"}
    for e in s.items:
        if isinstance(e, Hatch):
            loops = [[at(p) for p in loop] for loop in e.loops]
            left, top = (int(min(p[i] for p in loops[0])) for i in (0, 1))
            tile = tuple(int(max(p[i] for p in loops[0])) - q + 2 for i, q in ((0, left), (1, top)))
            mask, lines = Image.new("1", tile, 0), Image.new("1", tile, 0)
            pen = ImageDraw.Draw(mask)
            for n, loop in enumerate(loops):
                pen.polygon([(x - left, y - top) for x, y in loop], fill=1 if n == 0 else 0)
            pen, gap = ImageDraw.Draw(lines), max(1.6 * unit * 1.414, 4)
            for n in range(int((left + top) / gap), int((left + top + sum(tile)) / gap) + 2):
                c = n * gap - left - top
                pen.line([(c, 0), (c - tile[1], tile[1])], fill=1, width=max(round(0.15 * unit), 1))
            image.paste("#888888", (left, top), ImageChops.logical_and(mask, lines))
        elif isinstance(e, Poly) and e.layer in fills:
            if len(e.pts) > 2:
                draw.polygon([at(p) for p in e.pts], fill=fills[e.layer])
        elif isinstance(e, Poly):
            color, w_, dash = looks[e.layer]
            line([*e.pts, e.pts[0]] if e.closed else e.pts, color, w_, dash)
        elif isinstance(e, Circle):
            color, w_, dash = looks[e.layer]
            ring = [(e.c[0] + e.r * math.cos(math.radians(2 * n)), e.c[1] + e.r * math.sin(math.radians(2 * n)))
                    for n in range(181)]
            line(ring, color, w_, dash)
        elif isinstance(e, Text):
            text(e.at, e.text, e.anchor, 0, looks[e.layer][0] if e.layer in looks else "#111111", e.rich)
        elif isinstance(e, Arrow):
            color, w_, dash = looks[e.layer]
            a = math.atan2(e.b[1] - e.a[1], e.b[0] - e.a[0])
            line([e.a, e.b], color, w_, dash)
            arrow(e.b, a, color)
            if e.both:
                arrow(e.a, a + math.pi, color)
        elif isinstance(e, Dim):
            p, q = ends(e)
            length = math.dist(p, q)
            if length < 1e-9:
                continue
            for m, foot in ((e.a, p), (e.b, q)):
                far = math.dist(m, foot)
                if far > 0.3 * s.h:
                    f = (far + s.h / 2) / far
                    line([m, (m[0] + (foot[0] - m[0]) * f, m[1] + (foot[1] - m[1]) * f)], "#0a4f86", 0.18)
            a = math.atan2(q[1] - p[1], q[0] - p[0])
            tight = length < 2.5 * s.h
            c, t = (math.cos(a) * 2.5 * s.h, math.sin(a) * 2.5 * s.h) if tight else (0.0, 0.0)
            line([(p[0] - c, p[1] - t), (q[0] + c, q[1] + t)], "#0a4f86", 0.18)
            arrow(p, a if tight else a + math.pi)
            arrow(q, a + math.pi if tight else a)
            turn = math.degrees(a)
            turn = turn - 180 if turn > 90.001 else turn + 180 if turn <= -89.999 else turn
            t = math.radians(turn)
            value = e.text or e.prefix + fmt(length, 2)
            wide_ = 0.75 * s.h * letters(value, bool(e.text))
            aside = (length / 2 + 1.3 * s.h + wide_ / 2) if tight or wide_ > length else 0.0
            up = (0.6 if e.text else 0.4) * s.h
            text(((p[0] + q[0]) / 2 + aside * math.cos(t) - up * math.sin(t),
                  (p[1] + q[1]) / 2 + aside * math.sin(t) + up * math.cos(t)), value, "middle", turn,
                 "#0a4f86", bool(e.text))
        elif isinstance(e, Round):
            t = math.radians(e.angle)
            c, q = math.cos(t), math.sin(t)
            far = (e.c[0] + e.out * c, e.c[1] + e.out * q)
            side = 1 if c >= 0 else -1
            value = "Ø" + fmt(2 * e.r, 2)
            wide_ = 0.75 * s.h * len(value)
            line([(e.c[0] - e.r * c, e.c[1] - e.r * q), far, (far[0] + side * wide_, far[1])], "#0a4f86", 0.18)
            arrow((e.c[0] + e.r * c, e.c[1] + e.r * q), t + (math.pi if e.out > e.r + 2 * s.h else 0))
            arrow((e.c[0] - e.r * c, e.c[1] - e.r * q), t + math.pi)
            text((far[0] + side * wide_ / 2, far[1] + 0.4 * s.h), value, "middle", 0, "#0a4f86")
    out = io.BytesIO()
    image.reduce(2).save(out, "PNG", compress_level=4)
    return out.getvalue()


def _height(png: bytes) -> float:
    """Height over width."""
    from PIL import Image

    with Image.open(io.BytesIO(png)) as image:
        return image.height / image.width


def _font(size: int, fonts: Any) -> Any:
    for name in ("arial.ttf", "segoeui.ttf", "DejaVuSans.ttf"):
        try:
            return fonts.truetype(name, size)
        except OSError:
            continue
    return fonts.load_default(size)


# --- Word ----------------------------------------------------------------------------------------

def titles(r: Report, p: Project) -> tuple[str, str, str]:
    """The three lines at the top."""
    now = datetime.now()
    date = f"{now:%d/%m/%Y %H:%M}" if r.lang == "vi" else f"{now:%Y-%m-%d %H:%M}"
    return (r.t("GEAR CALCULATION REPORT", "THUYẾT MINH TÍNH TOÁN BÁNH RĂNG"), f"{p.name} — {w(p.kind, r.lang)}",
            f"{date} · Vulcan Gear {__version__}")


def write_docx(r: Report, p: Project, path: Path) -> None:
    blocks_docx(r.blocks, titles(r, p), p.name, r.t("Gear calculation report", "Thuyết minh tính toán bánh răng"), path)


def blocks_docx(blocks: list[Block], top: tuple[str, str, str], foot_text: str, subject: str, path: Path) -> None:
    """`top`: the three lines of the title."""
    from docx import Document
    from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH as Align
    from docx.opc.constants import RELATIONSHIP_TYPE
    from docx.oxml import OxmlElement, parse_xml
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    from .omml import M

    accent, grey = RGBColor(0xB8, 0x62, 0x10), RGBColor(0x55, 0x55, 0x55)
    green, red = RGBColor(0x1E, 0x7A, 0x34), RGBColor(0xB4, 0x23, 0x18)
    doc = Document()
    page = doc.sections[0]
    page.page_width, page.page_height = Cm(21), Cm(29.7)
    page.left_margin, page.right_margin = Cm(2.5), Cm(2)
    page.top_margin = page.bottom_margin = Cm(2)

    def font(style: Any, size: float, bold: bool | None = None, color: Any = None) -> None:
        style.font.name, style.font.size, style.font.bold = "Times New Roman", Pt(size), bold
        fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
        for k in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
            fonts.set(qn(k), "Times New Roman")
        for k in ("w:asciiTheme", "w:hAnsiTheme", "w:cstheme", "w:eastAsiaTheme"):
            if fonts.get(qn(k)) is not None:
                del fonts.attrib[qn(k)]
        if color is not None:
            style.font.color.rgb = color

    normal = doc.styles["Normal"]
    font(normal, 12)
    normal.paragraph_format.space_after = Pt(4)
    normal.paragraph_format.space_before = Pt(0)
    for level, size in ((1, 15), (2, 12.5), (3, 12)):
        h = doc.styles[f"Heading {level}"]
        font(h, size, True, accent if level == 1 else RGBColor(0x22, 0x22, 0x22))
        h.paragraph_format.space_before, h.paragraph_format.space_after = Pt(16 if level == 1 else 10), Pt(5)
        h.paragraph_format.keep_with_next = True
    font(doc.styles["List Bullet"], 12)

    title = doc.add_paragraph()
    title.alignment = Align.CENTER
    title.paragraph_format.space_before = Pt(6)
    first, second, third = top
    run = title.add_run(first)
    run.bold, run.font.size, run.font.color.rgb = True, Pt(20), accent
    sub = doc.add_paragraph()
    sub.alignment = Align.CENTER
    run = sub.add_run(second)
    run.bold, run.font.size = True, Pt(14)
    when = doc.add_paragraph()
    when.alignment = Align.CENTER
    run = when.add_run(third)
    run.font.size, run.font.color.rgb = Pt(10.5), grey

    def shade(cell: Any, color: str) -> None:
        s = OxmlElement("w:shd")
        for k, v in (("w:val", "clear"), ("w:color", "auto"), ("w:fill", color)):
            s.set(qn(k), v)
        cell._tc.get_or_add_tcPr().append(s)

    def formula(paragraph: Any, nodes: list[Node], left: bool = True) -> None:
        math_ = parse_xml(equation(*nodes))
        if left:
            box = parse_xml(f'<m:oMathPara xmlns:m="{M}"><m:oMathParaPr><m:jc m:val="left"/></m:oMathParaPr>'
                            '</m:oMathPara>')
            box.append(math_)
            math_ = box
        paragraph._p.append(math_)

    def link(paragraph: Any, to: Link) -> None:
        box = OxmlElement("w:hyperlink")
        box.set(qn("r:id"), paragraph.part.relate_to(to.url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True))
        run = paragraph.add_run(to.text)
        run.font.size, run.font.color.rgb, run.font.underline = Pt(11), RGBColor(0x1F, 0x5F, 0xA8), True
        box.append(run._r)
        paragraph._p.append(box)

    def write(paragraph: Any, text: str) -> list[Any]:
        out = []
        for t, low in pieces(text):
            out.append(paragraph.add_run(t))
            if low:
                out[-1].font.subscript = True
        return out

    pictures = [b.image for b in blocks if isinstance(b, Picture) and not isinstance(b.image, bytes)]
    with ThreadPoolExecutor(min(8, os.cpu_count() or 1)) as pool:
        drawn = {id(s): png for s, png in zip(pictures, pool.map(raster, pictures), strict=True)}
    for b in blocks:
        if isinstance(b, Head):
            doc.add_heading(b.text, b.level).paragraph_format.page_break_before = b.new_page
        elif isinstance(b, Para):
            q = doc.add_paragraph(style="List Bullet" if b.style == "bullet" else None)
            for run in write(q, b.text):
                if b.style == "note":
                    run.italic, run.font.size, run.font.color.rgb = True, Pt(11), grey
                elif b.style in ("good", "bad"):
                    run.bold, run.font.color.rgb = True, green if b.style == "good" else red
            if b.text.endswith(":"):
                q.paragraph_format.keep_with_next = True
                q.paragraph_format.space_before, q.paragraph_format.space_after = Pt(5), Pt(1)
        elif isinstance(b, Formula):
            t = doc.add_table(1, 2)
            t.autofit = False
            t.alignment = WD_TABLE_ALIGNMENT.LEFT
            for cell, width in zip(t.rows[0].cells, (14.5, 2.0), strict=True):
                cell.width = Cm(width)
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            split = OxmlElement("w:cantSplit")
            t.rows[0]._tr.get_or_add_trPr().append(split)
            for n, nodes in enumerate(b.lines):
                q = t.cell(0, 0).paragraphs[0] if n == 0 else t.cell(0, 0).add_paragraph()
                q.paragraph_format.left_indent = Cm(0.8 if n == 0 else 1.6)
                q.paragraph_format.space_after = Pt(2)
                formula(q, nodes)
            if b.number:
                q = t.cell(0, 1).paragraphs[0]
                q.alignment = Align.RIGHT
                q.paragraph_format.space_after = Pt(0)
                q.add_run(f"({b.number})")
        elif isinstance(b, Table):
            t = doc.add_table(1, len(b.header))
            t.style = "Table Grid"
            t.alignment = WD_TABLE_ALIGNMENT.CENTER
            t.autofit = False
            repeat = OxmlElement("w:tblHeader")
            t.rows[0]._tr.get_or_add_trPr().append(repeat)
            for cell, text in zip(t.rows[0].cells, b.header, strict=True):
                for run in write(cell.paragraphs[0], text):
                    run.bold, run.font.size = True, Pt(11)
                shade(cell, "FBEBD9")
            right = [numeric(b.rows, n) for n in range(len(b.header))]
            for row in b.rows:
                cells = t.add_row().cells
                for n, (cell, value) in enumerate(zip(cells, row, strict=True)):
                    q = cell.paragraphs[0]
                    if isinstance(value, Node):
                        formula(q, [value], left=False)
                    elif isinstance(value, Link):
                        link(q, value)
                    else:
                        for run in write(q, value):
                            run.font.size = Pt(11)
                        if right[n] and _NUMBER.fullmatch(value):
                            q.alignment = Align.RIGHT
            for k, row in enumerate(t.rows):
                for n, cell in enumerate(row.cells):
                    cell.paragraphs[0].paragraph_format.keep_with_next = k == 0  # no header alone at the end of a page
                    cell.paragraphs[0].paragraph_format.space_after = Pt(1)
                    cell.paragraphs[0].paragraph_format.space_before = Pt(1)
                    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                    if b.widths:
                        cell.width = Cm(b.widths[n])
            doc.add_paragraph().paragraph_format.space_after = Pt(2)
        else:
            q = doc.add_paragraph()
            q.alignment = Align.CENTER
            q.paragraph_format.keep_with_next = True
            png = b.image if isinstance(b.image, bytes) else drawn[id(b.image)]
            tall = _height(png)
            q.add_run().add_picture(io.BytesIO(png), width=Cm(min(b.width, 10.5 / tall)))
            q = doc.add_paragraph()
            q.alignment = Align.CENTER
            for run in write(q, b.text):
                run.italic, run.font.size = True, Pt(11)

    foot = page.footer.paragraphs[0]
    foot.alignment = Align.CENTER
    run = foot.add_run(f"{foot_text} · ")
    run.font.size = Pt(9)
    for kind, text in (("begin", ""), ("", "PAGE"), ("end", "")):
        run = foot.add_run()
        run.font.size = Pt(9)
        if kind:
            mark = OxmlElement("w:fldChar")
            mark.set(qn("w:fldCharType"), kind)
        else:
            mark = OxmlElement("w:instrText")
            mark.text = text
        run._r.append(mark)
    doc.core_properties.title = subject
    doc.core_properties.author = "Vulcan Gear"
    doc.core_properties.comments = ""
    doc.save(str(path))


__all__ = ["Report", "build", "titles", "write_docx"]

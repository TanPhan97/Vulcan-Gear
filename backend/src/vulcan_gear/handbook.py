"""The design handbook: what every kind of gear and part of this program is, how it is calculated, a sample
drawing, a worked example and the standards behind it.

The examples are ordinary projects. Their numbers come from the design itself, through the same formulas
as the calculation report (report.py): `Report.mismatches` has to stay empty (test_handbook.py). The texts
are our own words; nothing is copied out of a standard.
"""

# ruff: noqa: E501  (sentences and their translation)
from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import __version__
from .design import design
from .drawing import Options, sheet
from .drives import BELTS, CHAINS
from .figures import figure
from .model import KEYS, GearSpec, Kind, Load, Project
from .omml import Values, parse
from .report import Block, Formula, Head, Link, Para, Picture, Report, _Calc, blocks_docx
from .strength import MATERIALS
from .words import Lang, fmt, w

CHECKED = {"en": "December 2026", "vi": "tháng 12/2026"}
G = GearSpec


@dataclass(frozen=True)
class Source:
    name: str
    title: str
    at: str  # number of the page on iso.org, or a whole address
    en: str
    vi: str

    @property
    def url(self) -> str:
        return self.at if "://" in self.at else f"https://www.iso.org/standard/{self.at}.html"


# Numbers, titles and state after the open data of ISO (iso.org/open-data.html, file of 9 December 2026)
SOURCES = {
    "53": Source("ISO 53:1998", "Cylindrical gears for general and heavy engineering — Standard basic rack tooth "
                 "profile", "22643", "tooth proportions of the basic rack", "tỉ lệ răng của thanh răng cơ sở"),
    "54": Source("ISO 54:1996", "Cylindrical gears for general engineering and for heavy engineering — Modules",
                 "22644", "standard modules", "dãy module tiêu chuẩn"),
    "701": Source("ISO 701:1998", "International gear notation — Symbols for geometrical data", "23865",
                  "symbols", "ký hiệu"),
    "1122-1": Source("ISO 1122-1:1998", "Vocabulary of gear terms — Part 1: Definitions related to geometry", "5649",
                     "terms", "thuật ngữ"),
    "1122-2": Source("ISO 1122-2:1999", "Vocabulary of gear terms — Part 2: Definitions related to worm gear geometry",
                     "5650", "terms of worm gears", "thuật ngữ trục vít"),
    "2203": Source("ISO 2203:1973", "Technical drawings — Conventional representation of gears", "7006",
                   "gears on drawings", "cách vẽ quy ước bánh răng"),
    "21771-1": Source("ISO 21771-1:2024", "Cylindrical involute gears and gear pairs — Part 1: Concepts and geometry",
                      "84949", "geometry of cylindrical gears and pairs", "hình học bánh răng trụ và cặp bánh răng"),
    "21771-2": Source("ISO 21771-2:2025", "Cylindrical involute gears and gear pairs — Part 2: Calculation and "
                      "measurement of tooth thickness and backlash", "78378", "tooth thickness, span, pins, backlash",
                      "bề dày răng, khoảng pháp tuyến chung, con lăn, khe hở cạnh răng"),
    "1328-1": Source("ISO 1328-1:2013", "Cylindrical gears — ISO system of flank tolerance classification — Part 1: "
                     "Definitions and allowable values of deviations relevant to flanks of gear teeth", "45309",
                     "flank tolerances", "dung sai mặt răng"),
    "10064-2": Source("ISO/TR 10064-2:1996", "Code of inspection practice — Part 2: Inspection related to radial "
                      "composite deviations, runout, tooth thickness and backlash", "18033",
                      "runout, tooth thickness and backlash", "độ đảo, bề dày răng và khe hở cạnh răng"),
    "10064-3": Source("ISO/TR 10064-3:1996", "Code of inspection practice — Part 3: Recommendations relative to gear "
                      "blanks, shaft centre distance and parallelism of axes", "23866", "blank and housing",
                      "phôi và vỏ hộp"),
    "6336-1": Source("ISO 6336-1:2019", "Calculation of load capacity of spur and helical gears — Part 1: Basic "
                     "principles, introduction and general influence factors", "63819", "load factors",
                     "các hệ số tải"),
    "6336-2": Source("ISO 6336-2:2019", "Calculation of load capacity of spur and helical gears — Part 2: Calculation "
                     "of surface durability (pitting)", "63821", "contact stress", "ứng suất tiếp xúc"),
    "6336-3": Source("ISO 6336-3:2019", "Calculation of load capacity of spur and helical gears — Part 3: Calculation "
                     "of tooth bending strength", "63822", "root stress", "ứng suất uốn chân răng"),
    "6336-5": Source("ISO 6336-5:2016", "Calculation of load capacity of spur and helical gears — Part 5: Strength and "
                     "quality of materials", "55353", "limits of gear steels", "giới hạn bền của thép làm bánh răng"),
    "6336-6": Source("ISO 6336-6:2019", "Calculation of load capacity of spur and helical gears — Part 6: Calculation "
                     "of service life under variable load", "63823", "load spectrum", "phổ tải"),
    "683-1": Source("ISO 683-1:2016", "Heat-treatable steels, alloy steels and free-cutting steels — Part 1: Non-alloy "
                    "steels for quenching and tempering", "70642", "C45", "thép C45"),
    "683-2": Source("ISO 683-2:2016", "Heat-treatable steels, alloy steels and free-cutting steels — Part 2: Alloy "
                    "steels for quenching and tempering", "70643", "42CrMo4", "thép 42CrMo4"),
    "683-3": Source("ISO 683-3:2022", "Heat-treatable steels, alloy steels and free-cutting steels — Part 3: "
                    "Case-hardening steels", "78216", "16MnCr5, 18CrNiMo7-6", "thép 16MnCr5, 18CrNiMo7-6"),
    "10828": Source("ISO 10828:2024", "Worm gears — Worm profiles and gear mesh geometry", "82651",
                    "thread profiles, geometry of the mesh", "biên dạng ren, hình học ăn khớp"),
    "14521": Source("ISO 14521:2026", "Gears — Calculation of load capacity of worm gears", "91228",
                    "load capacity and efficiency", "khả năng tải và hiệu suất"),
    "23509-1": Source("ISO 23509-1:2025", "Bevel and hypoid gear geometry — Part 1: Basic methods", "85503",
                      "geometry of bevel gears", "hình học bánh răng côn"),
    "677": Source("ISO 677:1976", "Straight bevel gears for general engineering and heavy engineering — Basic rack",
                  "4845", "tooth proportions", "tỉ lệ răng"),
    "678": Source("ISO 678:1976", "Straight bevel gears for general engineering and heavy engineering — Modules and "
                  "diametral pitches", "4846", "modules", "module"),
    "17485": Source("ISO 17485:2006", "Bevel gears — ISO system of accuracy", "33094", "tolerances", "dung sai"),
    "10300-1": Source("ISO 10300-1:2023", "Calculation of load capacity of bevel gears — Part 1: Introduction and "
                      "general influence factors", "79401", "load capacity (parts 1 to 3)",
                      "khả năng tải (phần 1 đến 3)"),
    "5288": Source("ISO 5288:2024", "Synchronous belt drives — Vocabulary", "89598", "terms", "thuật ngữ"),
    "5295": Source("ISO 5295:2023", "Synchronous belts — Calculation of power rating and drive centre distance",
                   "86235", "power and centre distance", "công suất và khoảng cách trục"),
    "13050": Source("ISO 13050:2022", "Synchronous belt drives — Metric pitch, curvilinear profile systems G, H, R and "
                    "S, belts and pulleys", "82453", "curvilinear belts (HTD: system H)",
                    "đai răng cong (HTD: hệ H)"),
    "17396": Source("ISO 17396:2024", "Synchronous belt drives — Metric pitch — Tooth profiles T and AT endless and "
                    "open ended belts and pulleys", "88593", "belts T and AT", "đai T và AT"),
    "19347": Source("ISO 19347:2015", "Synchronous belt drives — Imperial pitch trapezoidal profile system — Belts and "
                    "pulleys", "64662", "belts MXL and XL", "đai MXL và XL"),
    "606": Source("ISO 606:2015", "Short-pitch transmission precision roller and bush chains, attachments and "
                  "associated chain sprockets", "61232", "chains and sprockets", "xích và đĩa xích"),
    "10823": Source("ISO 10823:2004", "Guidelines for the selection of roller chain drives", "31532",
                    "choosing a chain", "chọn xích"),
    "4156-1": Source("ISO 4156-1:2021", "Straight cylindrical involute splines — Metric module, side fit — Part 1: "
                     "Generalities", "77819", "involute splines after the module",
                     "then hoa thân khai theo module"),
    "6413": Source("ISO 6413:2018", "Technical product documentation — Representation of splines and serrations",
                   "66650", "splines on drawings", "cách vẽ then hoa"),
    "5480": Source("DIN 5480-1:2026-05", "Involute splines based on reference diameters — Part 1: Generalities",
                   "https://www.dinmedia.de/en/standard/din-5480-1/399672170", "the splines of this program",
                   "then hoa của phần mềm này"),
    "6885": Source("DIN 6885-1:2021-11", "Drive type fastenings without taper action, parallel keys, keyways — Deep "
                   "pattern — Part 1: Dimensions, tolerances, mass",
                   "https://www.dinmedia.de/en/standard/din-6885-1/346315269",
                   "keys; ISO/R 773 was withdrawn without a successor",
                   "then bằng; ISO/R 773 đã bị thu hồi, không có bản thay thế"),
    "286-1": Source("ISO 286-1:2010", "Geometrical product specifications (GPS) — ISO code system for tolerances on "
                    "linear sizes — Part 1: Basis of tolerances, deviations and fits", "45975", "fits of bore and shaft",
                    "lắp ghép lỗ và trục"),
    "129-1": Source("ISO 129-1:2018", "Technical product documentation (TPD) — Presentation of dimensions and "
                    "tolerances — Part 1: General principles", "64007", "dimensions on drawings",
                    "ghi kích thước trên bản vẽ"),
    "128-3": Source("ISO 128-3:2022", "Technical product documentation (TPD) — General principles of representation — "
                    "Part 3: Views, sections and cuts", "83356", "views and sections", "hình chiếu và mặt cắt"),
}


class Book(Report):
    """One chapter. Heads: chapter 1, section 2; those of the calculation report become 3."""

    def __init__(self, lang: Lang, number: int) -> None:
        super().__init__(lang)
        self.chapter, self._sections, self._formulas = number, 0, 0
        self.inside = False  # of a worked example

    def _next(self) -> str:
        self._formulas += 1
        return f"{self.chapter}.{self._formulas}"

    def head(self, en: str, vi: str, level: int = 1) -> None:
        text = self.t(en, vi)
        if self.inside:
            self.blocks.append(Head(3, text))
        elif level == 1:
            self.blocks.append(Head(1, f"{self.chapter}. {text}", True))
        else:
            self._sections += 1
            self.blocks.append(Head(2, f"{self.chapter}.{self._sections}. {text}"))

    def section(self, en: str, vi: str) -> None:
        self.head(en, vi, 2)

    def points(self, *pairs: tuple[str, str]) -> None:
        for en, vi in pairs:
            self.say(en, vi, "bullet")

    def rule(self, formula: str, en: str = "", vi: str = "") -> None:
        """A formula in symbols only."""
        if en:
            self.say(en + ":", vi + ":")
        self.blocks.append(Formula([[parse(formula)]], self._next()))

    def pic(self, name: str, en: str, vi: str, width: float = 14) -> None:
        self.blocks.append(Picture(figure(name, self.lang), width, self.t(en, vi)))

    def symbols(self, *rows: tuple[str, str, str, str, str]) -> None:
        """Symbol, English, Vietnamese, usual values in English and Vietnamese."""
        self.table([self.t("Symbol", "Ký hiệu"), self.t("Meaning", "Ý nghĩa"), self.t("Usual values", "Giá trị thường dùng")],
                   [[parse(s), self.t(en, vi), self.t(a, b)] for s, en, vi, a, b in rows], [2.2, 7.3, 6.9])

    def example(self, p: Project, brief: bool = True) -> _Calc:
        """The calculation report of a project writes into this chapter from here on."""
        self.values = Values()
        c = _Calc(design(p), self.lang)
        c.r, c.brief = self, brief
        return c

    def drawings(self, p: Project, *parts: int) -> None:
        """The set with its table, then single parts the way a workshop drawing shows them."""
        self.section("Sample drawing", "Bản vẽ mẫu")
        views = ("front", "section")
        name = w("spiral" if p.kind == "bevel" and p.helix_angle else p.kind, self.lang)
        self.blocks.append(Picture(sheet(p, Options(views=views, lang=self.lang)), 16.5, self.t(
            f"{name}: views, main dimensions and data of the example",
            f"{name}: hình chiếu, kích thước chính và thông số của ví dụ")))
        for n in parts:
            drawn = sheet(p, Options(views=views, gear=n, teeth="simple", lang=self.lang))
            self.blocks.append(Picture(drawn, 16.5, self.t(
                f"Part {n} alone, teeth drawn in the simplified way of ISO 2203",
                f"Riêng chi tiết {n}, răng vẽ quy ước theo ISO 2203")))


# --- examples ------------------------------------------------------------------------------------

STEEL = Load(on=True, torque=200, speed=1500, hours=10000, ka=1.25, kb=1.2, safety_h=1.0, safety_f=1.4)
SAMPLES: dict[str, Project] = {
    "basics": Project(name="Example - Single gear", kind="single", module=2, gear1=G(teeth=24, width=16, bore=12)),
    "external": Project(name="Example - Helical pair", module=2, helix_angle=15, backlash=0.08,
                        gear1=G(teeth=20, width=22, bore=12, bore_type="keyway"),
                        gear2=G(teeth=45, width=20, bore=20, bore_type="keyway", hub_diameter=36, hub_length=8)),
    "shift": Project(name="Example - Profile shift", module=2, gear1=G(teeth=12, shift=0.35, width=16, bore=8),
                     gear2=G(teeth=38, shift=0.15, width=15, bore=16)),
    "internal": Project(name="Example - Ring gear pair", kind="internal", module=2, fillet=0.25,
                        gear1=G(teeth=20, shift=0.5, width=16, bore=12), gear2=G(teeth=60, shift=0.5, width=15, rim=8)),
    "rack": Project(name="Example - Rack and pinion", kind="rack", module=2, gear1=G(teeth=20, width=16, bore=12),
                    gear2=G(teeth=16, width=15, rim=8)),
    "planetary": Project(name="Example - Planetary set", kind="planetary", module=1, carrier=True,
                         gear1=G(teeth=18, width=10, bore=6), gear2=G(teeth=18, shift=0.3, width=10, bore=6),
                         gear3=G(width=10, rim=5), gear4=G(width=4, rim=3, bore=8)),
    "train": Project(name="Example - Gear train", kind="train", module=1),
    "worm": Project(name="Example - Worm gear pair", kind="worm", module=2,
                    gear1=G(teeth=2, width=36, bore_type="none", material="16mncr5"),
                    gear2=G(teeth=30, width=14, bore=14, material="cusn12"),
                    load=Load(on=True, torque=1.5, speed=1400, hours=2000, friction=0.05)),
    "bevel": Project(name="Example - Bevel gear pair", kind="bevel", module=2,
                     gear1=G(teeth=20, width=12, bore=10), gear2=G(teeth=40, width=12, bore=16)),
    "belt": Project(name="Example - Timing belt drive", kind="belt", belt="htd-5m", wished=160,
                    gear1=G(teeth=20, width=16, bore=10, flange="both"), gear2=G(teeth=40, width=16, bore=16),
                    load=Load(on=True, torque=3, speed=1000)),
    "chain": Project(name="Example - Chain drive", kind="chain", chain="08b", wished=300,
                     gear1=G(teeth=19, bore=20), gear2=G(teeth=38, bore=25),
                     load=Load(on=True, torque=40, speed=300)),
    "spline": Project(name="Example - Involute spline", kind="spline", module=2, spline_diameter=40,
                      gear1=G(width=30, bore_type="none"), gear2=G(width=25, rim=8),
                      load=Load(on=True, torque=400, speed=100)),
    "shaft": Project(name="Example - Gear with keyway", kind="single", module=2,
                     gear1=G(teeth=36, width=16, bore=30, bore_type="keyway", key=True, hub_diameter=46, hub_length=14)),
    "accuracy": Project(name="Example - Measuring", kind="single", module=2, quality=7, thick_upper=-40, thick_lower=-70,
                        gear1=G(teeth=22, width=20, bore=14)),
    "strength": Project(name="Example - Strength", module=3, quality=7, load=STEEL,
                        gear1=G(teeth=20, shift=0.3, width=30, bore=20, material="16mncr5"),
                        gear2=G(teeth=50, shift=0.1, width=30, bore=35, material="16mncr5")),
}  # fmt: skip
SPIRAL = SAMPLES["bevel"].model_copy(update={"name": "Example - Spiral bevel gears", "helix_angle": 35.0})


# --- chapters ------------------------------------------------------------------------------------

def basics(r: Book) -> None:
    r.section("What a gear pair does", "Cặp bánh răng làm gì")
    r.say("Two gears turn like two cylinders that roll on each other without slipping. The teeth only make sure that "
          "nothing slips. The ratio depends on the numbers of teeth alone and is exact: it does not change with load, "
          "wear or time.",
          "Hai bánh răng quay như hai hình trụ lăn không trượt trên nhau; răng chỉ bảo đảm không có trượt. Tỉ số "
          "truyền chỉ phụ thuộc số răng và chính xác tuyệt đối: không đổi theo tải, mài mòn hay thời gian.")
    r.rule("i = \\frac{n_1}{n_2} = \\frac{z_2}{z_1} \\approx \\frac{T_2}{T_1}")
    r.say("Torque rises by the same factor as speed falls. i > 1 is a speed-reducing pair.",
          "Mô men tăng bao nhiêu lần thì tốc độ giảm bấy nhiêu lần. i > 1 là bộ giảm tốc.")

    r.section("Names and dimensions of a tooth", "Tên gọi và kích thước của răng")
    r.pic("tooth", "Circles, heights and thickness of the teeth of a spur gear",
          "Các vòng tròn, chiều cao và bề dày răng của bánh răng thẳng", 15.5)
    r.symbols(
        ("z", "number of teeth", "số răng", "from 17 without profile shift", "từ 17 nếu không dịch chỉnh"),
        ("m", "module: size of the teeth, mm", "module: cỡ răng, mm", "series of ISO 54, see below",
         "dãy ISO 54, xem bảng dưới"),
        ("\\alpha", "pressure angle", "góc áp lực", "20°", "20°"),
        ("d", "pitch (reference) diameter", "đường kính vòng chia", "z·m", "z·m"),
        ("d_a", "tip diameter", "đường kính vòng đỉnh", "d + 2·m", "d + 2·m"),
        ("d_f", "root diameter", "đường kính vòng chân", "d − 2.5·m", "d − 2.5·m"),
        ("d_b", "base diameter: the involute starts here", "đường kính vòng cơ sở: nơi đường thân khai bắt đầu",
         "d·cos α", "d·cos α"),
        ("p", "pitch: tooth plus space on the pitch circle", "bước răng: một răng cộng một rãnh trên vòng chia",
         "π·m", "π·m"),
        ("b", "face width", "bề rộng răng", "8·m to 12·m", "8·m đến 12·m"),
    )

    r.section("The module", "Module")
    r.say("The module is the pitch diameter divided by the number of teeth. Only gears with the same module and the "
          "same pressure angle mesh. Take a value of series I; use series II only when necessary.",
          "Module là đường kính vòng chia chia cho số răng. Chỉ những bánh cùng module và cùng góc áp lực mới ăn khớp "
          "được. Ưu tiên dãy I, chỉ dùng dãy II khi bắt buộc.")
    r.table([r.t("ISO 54", "ISO 54"), r.t("Modules, mm", "Module, mm")], [
        [r.t("Series I", "Dãy I"), "1 · 1.25 · 1.5 · 2 · 2.5 · 3 · 4 · 5 · 6 · 8 · 10 · 12 · 16 · 20 · 25 · 32 · 40 · 50"],
        [r.t("Series II", "Dãy II"),
         "1.125 · 1.375 · 1.75 · 2.25 · 2.75 · 3.5 · 4.5 · 5.5 · (6.5) · 7 · 9 · 11 · 14 · 18 · 22 · 28 · 36 · 45"],
    ], [2.4, 14.0])
    r.rule("m = \\frac{25.4}{P}", "Inch gears are given by the diametral pitch P (teeth per inch)",
           "Bánh răng hệ inch cho theo diametral pitch P (số răng trên một inch)")

    r.section("Why an involute", "Vì sao dùng đường thân khai")
    r.pic("involute", "The end of a taut string that is unwound from the base circle draws the involute",
          "Đầu sợi dây căng tháo ra từ vòng cơ sở vẽ nên đường thân khai", 11)
    r.points(
        ("The normal of every point of an involute touches the base circle. So the force between two teeth always runs "
         "along the same line, and the ratio is constant.",
         "Pháp tuyến tại mọi điểm của đường thân khai đều tiếp xúc vòng cơ sở. Vì vậy lực giữa hai răng luôn nằm trên "
         "một đường thẳng cố định và tỉ số truyền không đổi."),
        ("The ratio stays exact even when the centre distance is a little off; only the backlash changes.",
         "Khoảng cách trục lệch một chút thì tỉ số truyền vẫn đúng, chỉ khe hở cạnh răng thay đổi."),
        ("A tool with straight edges (rack, hob) cuts it, and one tool cuts all numbers of teeth of a module.",
         "Dao có lưỡi thẳng (dao thanh răng, dao phay lăn) cắt được; một dao dùng cho mọi số răng cùng module."),
    )
    r.rule("\\inv\\alpha = \\tan\\alpha - \\alpha", "The involute function, with the angle in radians",
           "Hàm thân khai, góc tính bằng radian")

    r.section("The basic rack", "Thanh răng cơ sở")
    r.say("The basic rack is the gear with infinitely many teeth: its flanks are straight. It fixes the proportions of "
          "all gears that are to mesh with each other. The tool has the opposite shape.",
          "Thanh răng cơ sở là bánh răng có số răng vô hạn: mặt răng thành đường thẳng. Nó quy định tỉ lệ răng cho mọi "
          "bánh cần ăn khớp với nhau. Dao cắt có hình ngược lại.")
    r.pic("basic_rack", "Standard basic rack tooth profile (ISO 53, profile A)",
          "Biên dạng thanh răng cơ sở (ISO 53, dạng A)", 14)
    r.table([r.t("Profile", "Dạng"), "αP", "haP / m", "hfP / m", "cP / m", "ρfP / m", r.t("Use", "Dùng khi")], [
        ["A", "20°", "1", "1.25", "0.25", "0.38", r.t("high torque", "mô men lớn")],
        ["B", "20°", "1", "1.25", "0.25", "0.30", r.t("ordinary use", "thông dụng")],
        ["C", "20°", "1", "1.25", "0.25", "0.25", r.t("ordinary use, some hobs", "thông dụng, một số dao phay lăn")],
        ["D", "20°", "1", "1.4", "0.4", "0.39", r.t("ground or shaved teeth", "răng mài hoặc cà")],
    ], [1.6, 1.4, 1.9, 1.9, 1.9, 1.9, 5.0])
    r.say("Vulcan Gear starts with profile A. Under “Tooth proportions” the addendum, dedendum and fillet can be changed; "
          "both gears of a pair then change together.",
          "Vulcan Gear mặc định dùng dạng A. Trong mục “Tỉ lệ răng” có thể đổi chiều cao đầu răng, chân răng và góc "
          "lượn; cả hai bánh của cặp cùng đổi theo.")

    r.section("Worked example", "Ví dụ tính")
    r.say("A spur gear with z = 24 and m = 2 mm:", "Bánh răng thẳng z = 24, m = 2 mm:")
    c = r.example(SAMPLES["basics"])
    r.inside = True
    c.begin(c.p)
    g = c.d.gears[0]
    r.set("z", g.z)
    r.set("m", 2, "mm")
    r.set("\\alpha", 20, "°")
    r.known("z", "m", "\\alpha")
    r.eq("d", "z \\cdot m", "mm", 2 * g.r, en="Pitch diameter", vi="Đường kính vòng chia")
    r.eq("d_a", "d + 2 \\cdot m", "mm", 2 * g.ra, en="Tip diameter", vi="Đường kính vòng đỉnh")
    r.eq("d_f", "d - 2 \\cdot 1.25 \\cdot m", "mm", 2 * g.rf, en="Root diameter", vi="Đường kính vòng chân")
    r.eq("d_b", "d \\cdot \\cos\\alpha", "mm", 2 * g.rb, en="Base diameter", vi="Đường kính vòng cơ sở")
    r.eq("p", "\\pi \\cdot m", "mm", g.pitch, en="Pitch", vi="Bước răng")
    r.eq("s", "\\frac{p}{2}", "mm", g.thickness, en="Tooth thickness on the pitch circle",
         vi="Bề dày răng trên vòng chia")
    r.eq("h", "2.25 \\cdot m", "mm", g.ra - g.rf, en="Tooth height", vi="Chiều cao răng")
    r.inside = False
    r.drawings(SAMPLES["basics"])


def choosing(r: Book) -> None:
    r.section("Choosing the type of drive", "Chọn loại truyền động")
    r.say("The ranges are usual values from practice, not limits of a standard.",
          "Các khoảng giá trị là kinh nghiệm thường gặp, không phải giới hạn của tiêu chuẩn.", "note")
    t = r.t
    r.table([t("Kind", "Loại"), t("Shafts", "Vị trí trục"), t("Ratio of one stage", "Tỉ số một cấp"),
             t("Efficiency", "Hiệu suất"), t("Good for", "Hợp với"), t("Watch out", "Lưu ý")], [
        [t("External pair", "Cặp ngoài"), t("parallel", "song song"), "1 – 8", "98 – 99 %",
         t("most applications", "đa số trường hợp"), t("shafts turn in opposite directions", "hai trục quay ngược chiều")],
        [t("Ring gear pair", "Ăn khớp trong"), t("parallel", "song song"), "2 – 8", "98 – 99 %",
         t("small space, same direction", "gọn, quay cùng chiều"), t("minimum difference in tooth numbers", "cần hiệu số răng đủ lớn")],
        [t("Rack and pinion", "Thanh răng"), t("rotary to linear", "quay – tịnh tiến"), "–", "97 – 99 %",
         t("long travel", "hành trình dài"), t("backlash becomes position error", "khe hở thành sai lệch vị trí")],
        [t("Planetary set", "Hành tinh"), t("coaxial", "đồng trục"), "3 – 10", "96 – 98 %",
         t("high torque in small space", "mô men lớn, gọn"), t("assembly condition", "điều kiện lắp")],
        [t("Worm gear", "Trục vít"), t("crossed, 90°", "chéo nhau 90°"), "5 – 80", "40 – 90 %",
         t("large ratio, quiet", "tỉ số lớn, êm"), t("heat, bronze wheel", "sinh nhiệt, bánh vít bằng đồng")],
        [t("Bevel gears", "Bánh răng côn"), t("intersecting", "cắt nhau"), "1 – 5", "97 – 98 %",
         t("turning the drive by 90°", "đổi hướng 90°"), t("axial position", "phải chỉnh vị trí dọc trục")],
        [t("Timing belt", "Đai răng"), t("parallel, far apart", "song song, xa nhau"), "1 – 8", "95 – 98 %",
         t("quiet, no lubrication", "êm, không cần bôi trơn"), t("preload, belt life", "lực căng, tuổi thọ đai")],
        [t("Roller chain", "Xích con lăn"), t("parallel, far apart", "song song, xa nhau"), "1 – 7", "96 – 98 %",
         t("high force, dirty places", "lực lớn, môi trường bẩn"), t("lubrication, noise", "bôi trơn, tiếng ồn")],
        [t("Splined shaft", "Then hoa"), t("coaxial, fixed or sliding", "đồng trục, mối ghép"), "1", "–",
         t("high torque, sliding hubs", "mô men lớn, moay-ơ trượt"), t("fit", "chọn lắp ghép")],
    ], [2.4, 2.4, 1.8, 2.3, 3.7, 3.8])

    r.section("Steps of a design", "Các bước thiết kế")
    r.points(
        ("Collect torque, speed, ratio, life, shocks (KA) and the available space.",
         "Thu thập mô men, tốc độ, tỉ số truyền, tuổi thọ, mức va đập (KA) và không gian lắp."),
        ("Choose the type of drive from the table above.", "Chọn loại truyền động theo bảng trên."),
        ("Choose the number of teeth of the pinion: 17 to 25 is a good start. Fewer teeth are stronger but run less smoothly. "
         "Numbers without a common divisor spread the wear.",
         "Chọn số răng bánh nhỏ: 17 đến 25 là khởi điểm tốt. Ít răng thì răng khoẻ nhưng chạy kém êm. Hai số răng nguyên "
         "tố cùng nhau giúp mòn đều."),
        ("Choose the material and the face width (8 to 12 modules), enter the load, and let “Find the smallest module” "
         "search.",
         "Chọn vật liệu và bề rộng răng (8 đến 12 lần module), nhập tải rồi bấm “Tìm module nhỏ nhất đạt”."),
        ("Use profile shift to bring the centre distance to a round number.",
         "Dùng dịch chỉnh để đưa khoảng cách trục về số chẵn."),
        ("Look at the messages under “Check”: undercut, thin tips, contact ratio, clearances.",
         "Xem mục “Kiểm tra”: cắt chân răng, đỉnh mỏng, hệ số trùng khớp, khe hở."),
        ("Choose a backlash that suits the accuracy, the thermal expansion and the manufacturing process.",
         "Đặt khe hở cạnh răng phù hợp với cấp chính xác, giãn nở nhiệt và cách gia công."),
        ("Build it in SOLIDWORKS, make the drawing and the report, and have safety-relevant parts checked by a second "
         "person.",
         "Dựng trong SOLIDWORKS, xuất bản vẽ và thuyết minh; chi tiết liên quan an toàn phải có người thứ hai kiểm tra."),
    )

    r.section("What a gear drawing must show", "Bản vẽ bánh răng cần ghi gì")
    r.say("The views show the blank: tip diameter, width, bore, keyway, surface and position tolerances. The teeth are "
          "drawn in the simplified way of ISO 2203: tip circle thick, pitch circle as a chain line, root circle thin or "
          "left out. All tooth data go in a table:",
          "Hình chiếu thể hiện phôi: đường kính đỉnh, bề rộng, lỗ, rãnh then, độ nhám và dung sai vị trí. Răng vẽ quy ước "
          "theo ISO 2203: vòng đỉnh nét đậm, vòng chia nét chấm gạch, vòng chân nét mảnh hoặc bỏ. Mọi thông số răng ghi "
          "trong bảng:")
    r.points(
        ("number of teeth, normal module, pressure angle, basic rack (ISO 53)",
         "số răng, module pháp, góc áp lực, thanh răng cơ sở (ISO 53)"),
        ("helix angle and hand, profile shift", "góc nghiêng và chiều nghiêng, hệ số dịch chỉnh"),
        ("tooth thickness as span Wk over k teeth or over pins, with its limits",
         "bề dày răng qua khoảng pháp tuyến chung Wk đo qua k răng hoặc kích thước qua con lăn, kèm giới hạn"),
        ("tolerance class of ISO 1328-1", "cấp chính xác theo ISO 1328-1"),
        ("mating gear and centre distance with its tolerance", "bánh ăn khớp và khoảng cách trục kèm dung sai"),
        ("material, heat treatment, hardness and case depth", "vật liệu, nhiệt luyện, độ cứng và chiều sâu lớp cứng"),
    )
    r.say("Vulcan Gear writes this table on every drawing, except material and heat treatment: add them yourself.",
          "Vulcan Gear tự ghi bảng này lên bản vẽ, trừ vật liệu và nhiệt luyện: bạn cần bổ sung.", "note")


def external(r: Book) -> None:
    r.section("Spur or helical", "Răng thẳng hay răng nghiêng")
    r.table([r.t("Property", "Đặc tính"), r.t("Spur teeth", "Răng thẳng"), r.t("Helical teeth", "Răng nghiêng"),
             r.t("Herringbone", "Răng chữ V")], [
        [r.t("Engagement", "Vào khớp"), r.t("over the whole width at once", "trên cả bề rộng cùng lúc"),
         r.t("gradually", "từ từ dọc theo răng"), r.t("gradually", "từ từ dọc theo răng")],
        [r.t("Noise", "Tiếng ồn"), r.t("louder at speed", "lớn khi chạy nhanh"), r.t("quiet", "êm"), r.t("quiet", "êm")],
        [r.t("Axial force", "Lực dọc trục"), r.t("none", "không có"), r.t("yes, bearings have to take it",
                                                                        "có, ổ lăn phải chịu"),
         r.t("cancels out", "tự triệt tiêu")],
        [r.t("Helix angle", "Góc nghiêng"), "0°", "8° – 25°", "25° – 45°"],
        [r.t("Making", "Gia công"), r.t("simple", "đơn giản"), r.t("hobbing, printing", "phay lăn, in 3D"),
         r.t("special tools or printing", "dao riêng hoặc in 3D")],
    ], [3.0, 4.4, 4.6, 4.4])
    r.pic("mesh", "The contact runs along the line of action from A to E",
          "Điểm tiếp xúc chạy trên đường ăn khớp từ A đến E", 13.5)
    r.say("The line of action touches both base circles. The contact begins where the tip circle of the driven gear "
          "crosses it (A) and ends at the tip circle of the driving one (E). The contact ratio εα is the length AE divided "
          "by the base pitch: the mean number of tooth pairs that carry. It has to be above 1; 1.2 is the usual "
          "minimum in design.",
          "Đường ăn khớp tiếp xúc cả hai vòng cơ sở. Răng vào khớp tại A, nơi vòng đỉnh bánh bị dẫn cắt đường này, và ra "
          "khớp tại E, trên vòng đỉnh bánh dẫn. Hệ số trùng khớp εα là độ dài AE chia cho bước cơ sở, tức số cặp răng "
          "trung bình cùng chịu tải. Bắt buộc lớn hơn 1; khi thiết kế nên từ 1.2 trở lên.")

    r.section("Helical teeth", "Răng nghiêng")
    r.pic("helix", "Unrolled pitch cylinder: transverse and normal pitch",
          "Mặt trụ chia khai triển: bước mặt mút và bước pháp", 13)
    r.say("The tool works at right angles to the teeth, so the normal module mn and the normal pressure angle αn are the "
          "standard values. In the plane of rotation the teeth look larger:",
          "Dao cắt vuông góc với răng nên module pháp mn và góc áp lực pháp αn mới là giá trị tiêu chuẩn. Trong mặt phẳng "
          "quay (mặt mút), răng trông lớn hơn:")
    r.rule("m_t = \\frac{m_n}{\\cos\\beta} \\quad \\tan\\alpha_t = \\frac{\\tan\\alpha_n}{\\cos\\beta} \\quad "
           "d = \\frac{z \\cdot m_n}{\\cos\\beta}")
    r.say("Two external gears need the same helix angle and opposite hands. With εβ ≥ 1 the load passes smoothly from "
          "tooth to tooth.",
          "Hai bánh ăn khớp ngoài phải cùng góc nghiêng và ngược chiều nghiêng. Khi εβ ≥ 1, tải chuyển êm từ răng này sang "
          "răng khác.")
    r.rule("\\varepsilon_\\beta = \\frac{b \\cdot \\sin\\beta}{\\pi \\cdot m_n}")

    r.section("Forces on teeth and bearings", "Lực trên răng và ổ")
    r.rule("F_t = \\frac{2000 \\cdot T_1}{d_1} \\quad F_r = F_t \\cdot \\tan\\alpha_t \\quad F_a = F_t \\cdot \\tan\\beta",
           "T in N·m, d in mm, forces in N", "T tính bằng N·m, d bằng mm, lực bằng N")
    r.say("Ft carries the torque, Fr presses the shafts apart, Fa pushes along the axis and reverses with the "
          "direction of rotation.",
          "Ft truyền mô men, Fr đẩy hai trục ra xa nhau, Fa đẩy dọc trục và đổi phía khi đổi chiều quay.")

    r.section("Good practice", "Kinh nghiệm thiết kế")
    r.points(
        ("Make the pinion a little wider than the gear (1 to 2 mm), so that axial misalignment does not reduce the working width.",
         "Làm bánh nhỏ rộng hơn bánh lớn 1 đến 2 mm để sai lệch dọc trục không làm mất bề rộng làm việc."),
        ("Keep the ratio of a stage below 6 to 8; use two stages above that.",
         "Giữ tỉ số một cấp dưới 6 đến 8; lớn hơn thì chia thành hai cấp."),
        ("Never set the centre distance so that both flanks touch: without backlash the gears jam when they get warm.",
         "Không đặt khoảng cách trục sát tới mức hai mặt răng cùng chạm: không có khe hở, răng sẽ kẹt khi nóng lên."),
        ("Printed gears: module from 1 mm, backlash 0.1 to 0.2 mm; print a test pair first.",
         "Bánh in 3D: module từ 1 mm, khe hở 0.1 đến 0.2 mm; nên in thử một cặp trước."),
    )

    p = SAMPLES["external"]
    r.section("Worked example", "Ví dụ tính")
    r.say("Helical pair, z = 20 / 45, mn = 2 mm, β = 15°, no profile shift, backlash 0.08 mm.",
          "Cặp răng nghiêng, z = 20 / 45, mn = 2 mm, β = 15°, không dịch chỉnh, khe hở cạnh răng 0.08 mm.")
    c = r.example(p)
    r.inside = True
    _cylindrical(c)
    r.inside = False
    r.drawings(p, 2)


def _cylindrical(c: _Calc) -> None:
    c.systems()
    for m in c.meshes():
        if m.kind in ("external", "internal"):
            c.centre(m)
    for g in c.d.gears:
        c.gear(g)
    for m in c.meshes():
        c.contact(m)


def shifting(r: Book) -> None:
    r.section("What it is", "Dịch chỉnh là gì")
    r.say("The tool is moved away from the gear (x > 0) or towards it (x < 0) by x·m while it cuts. The teeth use another "
          "part of the same involute: base circle and pitch circle stay, tip and root move, the tooth gets thicker or "
          "thinner. It costs nothing, because the same tool is used.",
          "Khi cắt, dao được dời ra xa bánh răng (x > 0) hoặc lại gần (x < 0) một đoạn x·m. Răng dùng một đoạn khác của "
          "cùng đường thân khai: vòng cơ sở và vòng chia giữ nguyên, vòng đỉnh và vòng chân dời đi, răng dày hơn hoặc mỏng "
          "hơn. Dịch chỉnh không tốn thêm chi phí vì vẫn dùng dao cũ.")
    r.pic("shift", "The same gear with 10 teeth and three profile shifts",
          "Cùng một bánh 10 răng với ba hệ số dịch chỉnh", 15.5)
    r.section("What it is good for", "Dùng để làm gì")
    r.points(
        ("It avoids undercut on gears with few teeth.", "Tránh cắt chân răng khi ít răng."),
        ("It makes the root of the pinion thicker, so pinion and gear last equally long.",
         "Làm chân răng bánh nhỏ dày hơn để hai bánh bền ngang nhau."),
        ("It sets the centre distance to the value the housing needs.",
         "Đưa khoảng cách trục về đúng giá trị vỏ hộp cần."),
    )
    r.rule("x_{min} = h_f^* - \\rho^* \\cdot \\left(1 - \\sin\\alpha_n\\right) - "
           "\\frac{z \\cdot \\sin^2\\alpha_t}{2 \\cdot \\cos\\beta}",
           "Smallest shift without undercut", "Hệ số nhỏ nhất để không bị cắt chân răng")
    r.say("For the usual teeth this is close to (17 − z) / 17: no shift is needed from 17 teeth.",
          "Với tỉ lệ răng thông dụng, giá trị này gần bằng (17 − z) / 17: từ 17 răng trở lên không cần dịch chỉnh.")
    r.section("How to choose it", "Chọn hệ số thế nào")
    r.points(
        ("x1 + x2 = 0: the centre distance stays the reference one, the pinion gets stronger and the gear weaker.",
         "x1 + x2 = 0: khoảng cách trục giữ giá trị chuẩn, bánh nhỏ khoẻ lên còn bánh lớn yếu đi."),
        ("x1 + x2 between 0.5 and 1: strong teeth, a larger pressure angle, a lower contact ratio.",
         "x1 + x2 từ 0.5 đến 1: răng khoẻ, góc ăn khớp lớn hơn, hệ số trùng khớp nhỏ hơn."),
        ("Upper limit: the tip must not get thinner than 0.2·m, or 0.4·m when it is case-hardened.",
         "Giới hạn trên: đỉnh răng không mỏng hơn 0.2·m, hoặc 0.4·m nếu thấm cacbon tôi cứng."),
        ("With a given centre distance the program calculates x2 from it.",
         "Khi cho trước khoảng cách trục, phần mềm tự tính x2."),
    )
    r.rule("\\inv\\alpha_{wt} = \\inv\\alpha_t + \\frac{2 \\cdot \\tan\\alpha_n \\cdot \\left(x_1 + x_2\\right)}"
           "{z_1 + z_2} \\quad a = a_d \\cdot \\frac{\\cos\\alpha_t}{\\cos\\alpha_{wt}}",
           "Working pressure angle and centre distance", "Góc ăn khớp và khoảng cách trục")
    r.say("The centre distance grows a little less than (x1 + x2)·m. So that the tips keep their clearance, they are cut "
          "back by k·m (can be switched off under “Tooth proportions”).",
          "Khoảng cách trục tăng ít hơn (x1 + x2)·m một chút. Để giữ khe hở đỉnh, đỉnh răng được cắt bớt k·m (tắt được "
          "trong mục “Tỉ lệ răng”).")
    p = SAMPLES["shift"]
    r.section("Worked example", "Ví dụ tính")
    r.say("z = 12 / 38, m = 2 mm. Twelve teeth would be undercut, so x1 = 0.35; x2 = 0.15 brings the centre distance to "
          "about 51 mm.",
          "z = 12 / 38, m = 2 mm. Bánh 12 răng sẽ bị cắt chân nên chọn x1 = 0.35; x2 = 0.15 đưa khoảng cách trục về "
          "khoảng 51 mm.")
    c = r.example(p)
    r.inside = True
    _cylindrical(c)
    r.inside = False
    r.drawings(p, 1)


def internal(r: Book) -> None:
    r.section("What is different", "Khác gì so với cặp ngoài")
    r.say("The teeth of the ring gear point inwards, so tip and root change places: the tip circle is smaller than the "
          "pitch circle, the root circle is larger. Both gears turn in the same direction, and the centre distance is a "
          "difference. The flanks fit into each other, which lowers the contact stress.",
          "Răng của vành răng hướng vào trong nên đỉnh và chân đổi chỗ: vòng đỉnh nhỏ hơn vòng chia, vòng chân lớn hơn. "
          "Hai bánh quay cùng chiều và khoảng cách trục là hiệu số. Mặt răng lồi ăn khớp với mặt răng lõm nên ứng suất "
          "tiếp xúc thấp hơn.")
    r.pic("internal", "Pinion and ring gear in mesh", "Bánh nhỏ ăn khớp với vành răng", 13)
    r.rule("a_d = \\frac{m_n \\cdot \\left(z_2 - z_1\\right)}{2 \\cdot \\cos\\beta} \\quad "
           "d_{a2} = d_2 - 2 \\cdot m_n \\cdot \\left(h_a^* - x_2\\right)")
    r.section("Three kinds of interference", "Ba kiểu va chạm cần tránh")
    r.points(
        ("The tip of the ring reaches below its base circle or touches the root fillet of the pinion. Remedy: a positive "
         "shift x2 or a lower addendum.",
         "Đỉnh răng của vành nằm dưới vòng cơ sở hoặc chạm góc lượn chân răng bánh nhỏ. Khắc phục: tăng x2 hoặc giảm chiều "
         "cao đầu răng."),
        ("The tip of the pinion touches the root fillet of the ring. Remedy: a smaller fillet, which is why this program "
         "proposes 0.25.",
         "Đỉnh răng bánh nhỏ chạm góc lượn chân răng của vành. Khắc phục: giảm góc lượn, vì vậy phần mềm gợi ý 0.25."),
        ("The tips collide beside the mesh when the tooth numbers are too close. Remedy: z2 − z1 of 8 to 10 at least, or "
         "x1 = x2 = 0.5 as in the example.",
         "Đỉnh răng va nhau ở ngoài vùng ăn khớp khi hai số răng quá gần. Khắc phục: z2 − z1 ít nhất 8 đến 10, hoặc dùng "
         "x1 = x2 = 0.5 như ví dụ."),
    )
    r.say("The program checks all three.", "Phần mềm kiểm tra cả ba trường hợp.")
    r.points(
        ("Helical ring gear and pinion have the same hand.", "Vành răng nghiêng và bánh nhỏ có cùng chiều nghiêng."),
        ("Give the ring a rim of at least 3.5·m behind the teeth, else the root stress rises (factor YB of ISO 6336-3).",
         "Bề dày vành sau chân răng nên từ 3.5·m, mỏng hơn thì ứng suất chân răng tăng (hệ số YB trong ISO 6336-3)."),
        ("A ring gear cannot be hobbed: it is shaped, broached, skived or cut by wire.",
         "Vành răng không phay lăn được: phải xọc, chuốt, tiện răng (skiving) hoặc cắt dây."),
    )
    p = SAMPLES["internal"]
    r.section("Worked example", "Ví dụ tính")
    r.say("z = 20 / 60, m = 2 mm, x1 = x2 = 0.5.", "z = 20 / 60, m = 2 mm, x1 = x2 = 0.5.")
    c = r.example(p)
    r.inside = True
    _cylindrical(c)
    r.inside = False
    r.drawings(p, 2)


def rack(r: Book) -> None:
    r.section("How it works", "Nguyên lý")
    r.say("The rack is a gear of infinite diameter: its flanks are straight and lean by the pressure angle. One turn of the "
          "pinion moves it by the circumference of the pitch circle.",
          "Thanh răng là bánh răng có đường kính vô hạn: mặt răng thẳng, nghiêng đúng bằng góc áp lực. Bánh răng quay một "
          "vòng thì thanh răng dời đúng một chu vi vòng chia.")
    r.pic("rack", "Mounting distance and travel", "Khoảng cách lắp và hành trình", 11)
    r.rule("s = \\pi \\cdot d \\cdot n \\quad v = \\frac{\\pi \\cdot d \\cdot n}{60000} \\quad "
           "F = \\frac{2000 \\cdot T}{d}", "Travel in mm for n turns; speed in m/s with n in rpm; force in N",
           "Hành trình (mm) với n vòng; vận tốc (m/s) với n tính bằng vòng/phút; lực (N)")
    r.section("Good practice", "Kinh nghiệm thiết kế")
    r.points(
        ("The profile shift of the pinion moves the rack away by x·m; the travel per turn does not change.",
         "Dịch chỉnh bánh răng làm thanh răng xa thêm x·m, hành trình mỗi vòng không đổi."),
        ("Backlash becomes an error of position. For positioning: helical teeth, a pinion pressed on by a spring, or two "
         "pinions.",
         "Khe hở cạnh răng thành sai lệch vị trí. Khi cần định vị: dùng răng nghiêng, bánh răng ép lò xo hoặc hai bánh răng."),
        ("Racks are joined end to end: the gap between them has to keep the pitch. Set it with a short piece of rack laid "
         "over the joint.",
         "Thanh răng dài ghép từ nhiều đoạn: chỗ nối phải giữ đúng bước. Chỉnh bằng một đoạn thanh răng ngắn úp lên chỗ nối."),
        ("A module that gives a round travel per turn simplifies the control, for example m = 5 / π.",
         "Chọn module cho hành trình mỗi vòng là số chẵn thì dễ điều khiển, ví dụ m = 5 / π."),
    )
    p = SAMPLES["rack"]
    r.section("Worked example", "Ví dụ tính")
    c = r.example(p)
    r.inside = True
    c.systems()
    r.set("d_1", 2 * c.d.gears[0].r, "mm")
    r.set("x_1", 0)
    r.eq("a", "\\frac{d_1}{2} + x_1 \\cdot m_n", "mm", c.d.pair["a"], en="Mounting distance", vi="Khoảng cách lắp")
    r.eq("s", "\\pi \\cdot d_1", "mm", c.d.pair["travel"], en="Travel per turn", vi="Hành trình mỗi vòng")
    for g in c.d.gears:
        c.gear(g)
    c.contact(c.d.meshes[0])
    r.inside = False
    r.drawings(p, 2)


def planetary(r: Book) -> None:
    r.section("Members and motion", "Các khâu và chuyển động")
    r.say("Planets between the sun and the ring gear roll around the sun and carry the planet carrier with them. The power "
          "splits over all planets, so the set is small for its torque, and the shafts are coaxial.",
          "Các bánh hành tinh nằm giữa bánh mặt trời và vành răng, lăn quanh mặt trời và kéo theo cần dẫn. Công suất chia "
          "cho nhiều bánh hành tinh nên bộ truyền rất gọn so với mô men, trục vào và trục ra đồng trục.")
    r.pic("planetary", "Ring gear fixed, sun drives: the carrier turns the same way, more slowly",
          "Vành răng cố định, mặt trời dẫn: cần dẫn quay cùng chiều nhưng chậm hơn", 13.5)
    r.rule("\\frac{n_1 - n_H}{n_3 - n_H} = - \\frac{z_3}{z_1}",
           "Willis: seen from the carrier H, the set is an ordinary gear train",
           "Công thức Willis: nhìn từ cần dẫn H, bộ hành tinh là một hệ bánh răng thường")
    r.table([r.t("Fixed", "Cố định"), r.t("In → out", "Vào → ra"), r.t("Ratio", "Tỉ số"),
             r.t("Example 18 / 18 / 54", "Ví dụ 18 / 18 / 54"), r.t("Direction", "Chiều quay")], [
        [r.t("Ring gear", "Vành răng"), r.t("sun → carrier", "mặt trời → cần dẫn"), parse("1 + \\frac{z_3}{z_1}"),
         "4", r.t("same", "cùng chiều")],
        [r.t("Sun", "Mặt trời"), r.t("ring gear → carrier", "vành răng → cần dẫn"), parse("1 + \\frac{z_1}{z_3}"),
         "1.333", r.t("same", "cùng chiều")],
        [r.t("Carrier", "Cần dẫn"), r.t("sun → ring gear", "mặt trời → vành răng"), parse("- \\frac{z_3}{z_1}"),
         "−3", r.t("opposite", "ngược chiều")],
    ], [2.8, 4.4, 3.2, 3.4, 2.6])
    r.section("Three conditions", "Ba điều kiện")
    r.rule("z_3 = z_1 + 2 \\cdot z_2", "1. Coaxial: both meshes have the same centre distance",
           "1. Đồng trục: hai cặp ăn khớp có cùng khoảng cách trục")
    r.say("It holds without profile shift; with a shift z3 may differ by a tooth or two.",
          "Đúng khi không dịch chỉnh; nếu có dịch chỉnh, z3 có thể lệch một, hai răng.")
    r.rule("\\frac{z_1 + z_3}{N} = q \\quad q \\text{: }1, 2, 3, \\ldots",
           "2. Assembly: N planets at equal angles only fit when q is a whole number",
           "2. Lắp ráp: N bánh hành tinh chia đều góc chỉ lắp được khi q là số nguyên")
    r.rule("2 \\cdot a \\cdot \\sin\\left(\\frac{\\pi}{N}\\right) > d_{a2}",
           "3. Neighbours: the planets must not touch each other",
           "3. Không chạm nhau: hai bánh hành tinh cạnh nhau phải có khe hở")
    r.section("Good practice", "Kinh nghiệm thiết kế")
    r.points(
        ("Three planets share the load by themselves when one member may float. With four or more the load is uneven: the "
         "factor Kγ takes it into account.",
         "Ba bánh hành tinh tự chia đều tải nếu có một khâu được thả tự do hướng kính. Từ bốn bánh trở lên tải chia không "
         "đều, xét bằng hệ số Kγ."),
        ("The teeth of a planet are bent to both sides in turn, so its root carries only about 70 %.",
         "Răng bánh hành tinh bị uốn đổi chiều liên tục nên chân răng chỉ chịu được khoảng 70 %."),
        ("The carrier takes the output torque and needs stiff pins; the ring gear holds back the difference of the torques.",
         "Cần dẫn nhận mô men ra nên chốt phải cứng; vành răng giữ phần chênh lệch mô men."),
    )
    p = SAMPLES["planetary"]
    r.section("Worked example", "Ví dụ tính")
    r.say("z1 = 18, z2 = 18, m = 1 mm, three planets, ring gear fixed. x2 = 0.3 keeps the tips of the planets clear of the root fillets of the ring gear.",
          "z1 = 18, z2 = 18, m = 1 mm, ba bánh hành tinh, vành răng cố định. x2 = 0.3 để đỉnh răng bánh hành tinh không chạm góc lượn chân răng của vành.")
    c = r.example(p)
    r.inside = True
    r.head("Ratio and conditions", "Tỉ số truyền và điều kiện lắp")
    for m in c.meshes():
        r.set("d_{a2}", 2 * c.d.gears[1].ra, "mm")
        _ = m
    c._planetary()
    _cylindrical(c)
    r.inside = False
    r.drawings(p, 4)


def train(r: Book) -> None:
    r.section("Gears in a row", "Nhiều bánh nối tiếp")
    r.say("A train is a row of pairs. Between two gears that mesh the direction reverses; with a ring gear it stays the same. "
          "Gears on one shaft turn together.",
          "Hệ bánh răng là nhiều cặp nối tiếp. Qua mỗi cặp ăn khớp ngoài, chiều quay đảo lại; qua vành răng thì giữ nguyên. "
          "Các bánh trên cùng một trục quay như nhau.")
    r.rule("i = i_{12} \\cdot i_{34} \\cdot \\ldots = \\left(- \\frac{z_2}{z_1}\\right) \\cdot "
           "\\left(- \\frac{z_4}{z_3}\\right) \\cdot \\ldots", "The ratios are multiplied",
           "Tỉ số truyền các cấp nhân với nhau")
    r.points(
        ("Idler: a gear between two others changes the direction and bridges a distance; it does not change the ratio, "
         "whatever its size. Its teeth are bent to both sides.",
         "Bánh trung gian: nằm giữa hai bánh khác, đổi chiều quay và lấp khoảng cách; không đổi tỉ số dù to hay nhỏ. Răng "
         "của nó bị uốn cả hai phía."),
        ("Two gears on one shaft (compound gear) make the next stage. This is how large ratios are built.",
         "Hai bánh trên cùng trục (bánh ghép) tạo cấp tiếp theo. Tỉ số lớn được tạo bằng cách này."),
        ("Every stage may have its own module: the slow stages carry more torque and need larger teeth.",
         "Mỗi cấp có thể dùng module riêng: cấp chậm chịu mô men lớn hơn nên cần răng lớn hơn."),
        ("For a compact two-stage drive with total ratio i, take about i1 = 1.2·√i for the first stage.",
         "Để gọn, hai cấp chia tỉ số i khoảng i1 = 1.2·√i cho cấp đầu."),
        ("A closed loop of gears only turns when all ways around it give the same ratio; the program checks it.",
         "Các bánh nối thành vòng kín chỉ quay được khi mọi đường đi cho cùng tỉ số; phần mềm có kiểm tra."),
    )
    p = SAMPLES["train"]
    r.section("Worked example", "Ví dụ tính")
    r.say("Two stages: 18 / 40 and 18 / 36, module 1 mm. Gears 2 and 3 sit on one shaft.",
          "Hai cấp: 18 / 40 và 18 / 36, module 1 mm. Bánh 2 và bánh 3 lắp cùng trục.")
    c = r.example(p)
    r.inside = True
    r.head("Ratio and positions", "Tỉ số truyền và vị trí")
    c.motion()
    r.blocks = [b for b in r.blocks if not (isinstance(b, Head) and b.text == r.t(
        "Gear ratio and positions", "Tỉ số truyền và vị trí lắp"))]
    r.inside = False
    r.say("Each pair is calculated like an external pair (chapter 3).",
          "Từng cặp tính như cặp ăn khớp ngoài (chương 3).")
    r.drawings(p)


def worm(r: Book) -> None:
    r.section("How it works", "Nguyên lý")
    r.say("The worm is a screw with z1 threads (starts), the wheel a gear that fits on it. One turn of the worm moves the "
          "wheel by z1 teeth. One stage gives large ratios and runs quietly, but the flanks slide over each other all the "
          "time: this makes heat and wear and lowers the efficiency.",
          "Trục vít là một trục ren có z1 đầu mối, bánh vít là bánh răng ăn khớp với ren. Trục vít quay một vòng thì bánh "
          "vít dời z1 răng. Một cấp đã cho tỉ số lớn và chạy êm, nhưng mặt răng trượt liên tục nên sinh nhiệt, mòn và giảm "
          "hiệu suất.")
    r.pic("worm", "Lead, axial pitch and lead angle", "Bước xoắn, bước dọc trục và góc nâng ren", 12.5)
    r.rule("\\tan\\gamma = \\frac{z_1 \\cdot m}{d_1} = \\frac{z_1}{q} \\quad p_z = z_1 \\cdot \\pi \\cdot m \\quad "
           "i = \\frac{z_2}{z_1}")
    r.symbols(
        ("z_1", "starts of the worm", "số đầu mối ren", "1 for self-locking, 2 to 4 for efficiency",
         "1 để tự hãm, 2 đến 4 để hiệu suất cao"),
        ("z_2", "teeth of the wheel", "số răng bánh vít", "from 28", "từ 28"),
        ("m", "axial module of the worm = transverse module of the wheel",
         "module dọc trục của trục vít = module mặt mút của bánh vít", "series of ISO 54", "dãy ISO 54"),
        ("q", "diameter quotient d1 / m", "hệ số đường kính d1 / m", "8 to 14; large = stiff worm",
         "8 đến 14; lớn = trục vít cứng"),
        ("\\gamma", "lead angle", "góc nâng ren", "3° to 25°", "3° đến 25°"),
    )
    r.section("Efficiency and self-locking", "Hiệu suất và tự hãm")
    r.rule("\\eta = \\frac{\\tan\\gamma}{\\tan\\left(\\gamma + \\rho_z\\right)} \\quad "
           "\\tan\\rho_z = \\frac{\\mu}{\\cos\\alpha_n}", "The worm drives", "Khi trục vít dẫn động")
    mu, rows = [0.03, 0.05, 0.08], []
    for ga in (3, 5, 10, 15, 20):
        rows.append([f"{ga}°", *(f"{100 * math.tan(math.radians(ga)) / math.tan(math.radians(ga) + math.atan(f / math.cos(math.radians(20)))):.0f} %" for f in mu)])
    r.table([r.t("Lead angle γ", "Góc nâng γ"), *(f"μ = {f}" for f in mu)], rows, [4, 3, 3, 3])
    r.say("μ is about 0.03 for a ground steel worm on bronze with oil at speed, and 0.08 and more at low speed or with grease.",
          "μ khoảng 0.03 với trục vít thép mài trên đồng, bôi trơn dầu và chạy nhanh; từ 0.08 trở lên khi chạy chậm hoặc "
          "dùng mỡ.", "note")
    r.say("When γ ≤ ρz, the wheel cannot drive the worm. Do not rely on it for safety: vibration and a change of the "
          "friction can release it. A load that must not fall needs a brake.",
          "Khi γ ≤ ρz, bánh vít không quay ngược được trục vít. Không dựa vào điều này để bảo đảm an toàn: rung động hoặc ma "
          "sát thay đổi có thể làm mất tự hãm. Tải không được phép rơi thì phải có phanh.")
    r.section("Forms of worm and wheel", "Dạng trục vít và bánh vít")
    r.points(
        ("Threads: ZA straight in the axial section, ZN straight in the normal section, ZI involute, ZK ground with a cone, "
         "ZC concave. Worm and hob must have the same form. This program makes ZI.",
         "Dạng ren: ZA thẳng trong mặt cắt dọc trục, ZN thẳng trong mặt cắt pháp, ZI thân khai, ZK mài bằng đá côn, ZC lõm. "
         "Trục vít và dao phay lăn phải cùng dạng. Phần mềm này tạo dạng ZI."),
        ("Cylindrical wheel: point contact, easy to make and forgiving; for small loads and printed parts.",
         "Bánh vít trụ: tiếp xúc điểm, dễ làm, dễ lắp; dùng cho tải nhỏ và chi tiết in 3D."),
        ("Throated wheel: wraps around the worm, line contact; carries much more, but must sit exactly in the middle.",
         "Bánh vít ôm: ôm lấy trục vít và tiếp xúc đường; chịu tải cao hơn nhiều nhưng phải lắp đúng giữa."),
        ("Materials: hardened steel worm, bronze wheel. Never steel on steel.",
         "Vật liệu: trục vít thép tôi cứng, bánh vít bằng đồng thanh. Không dùng thép với thép."),
    )
    p = SAMPLES["worm"]
    r.section("Worked example", "Ví dụ tính")
    r.say("z1 = 2, z2 = 30, m = 2 mm, d1 = 20 mm; 1.5 N·m at 1400 rpm on the worm.",
          "z1 = 2, z2 = 30, m = 2 mm, d1 = 20 mm; mô men 1.5 N·m, 1400 vòng/phút trên trục vít.")
    c = r.example(p)
    r.inside = True
    c.worm()
    c.begin(c.d.meshes[0].system)
    r.set("\\inv\\alpha_t", math.tan(c.d.gears[1].alpha_t) - c.d.gears[1].alpha_t)
    c.strength()
    r.inside = False
    r.say("The strength check of this program is a simplified one. ISO 14521 also covers wear, heat, deflection of the worm "
          "and the root of the wheel.",
          "Phần kiểm bền trục vít của phần mềm là phép tính đơn giản hoá. ISO 14521 còn xét mòn, nhiệt, độ võng trục vít và "
          "chân răng bánh vít.", "note")
    r.drawings(p, 2)


def bevel(r: Book) -> None:
    r.section("How it works", "Nguyên lý")
    r.say("Bevel gears are rolling cones with a common apex. The teeth get smaller towards the apex; module, diameter and "
          "tooth height are given at the large end.",
          "Bánh răng côn là hai hình côn lăn trên nhau, chung một đỉnh. Răng nhỏ dần về phía đỉnh; module, đường kính và "
          "chiều cao răng tính tại mặt mút lớn.")
    r.pic("bevel", "Pitch cones, cone distance and face width", "Côn chia, chiều dài côn và bề rộng răng", 12)
    r.rule("\\tan\\delta_1 = \\frac{z_1}{z_2} \\quad \\delta_2 = 90° - \\delta_1 \\quad "
           "R = \\frac{m}{2} \\cdot \\sqrt{z_1^2 + z_2^2}".replace("°", "\\text{°}"),
           "For shafts at 90°", "Khi hai trục vuông góc")
    r.say("The shape of the teeth is found with Tredgold's approximation: the back cone is unrolled into a plane, where it "
          "becomes a sector of a spur gear with zv teeth.",
          "Biên dạng răng tìm theo phép gần đúng Tredgold: khai triển côn phụ ra mặt phẳng sẽ được một phần của bánh răng "
          "thẳng có zv răng.")
    r.rule("z_v = \\frac{z}{\\cos\\delta}")
    r.say("So a bevel pinion is less prone to undercut than a spur gear with the same number of teeth.",
          "Vì vậy bánh côn ít bị cắt chân răng hơn bánh thẳng cùng số răng.")
    r.section("Straight or spiral", "Răng thẳng hay răng xoắn")
    r.points(
        ("Straight teeth: simple, for low speed (up to about 5 m/s).",
         "Răng thẳng: đơn giản, dùng ở tốc độ thấp (đến khoảng 5 m/s)."),
        ("Spiral teeth, usually 35°: quiet, higher load, but axial forces in both directions.",
         "Răng xoắn, thường 35°: êm, chịu tải cao hơn nhưng có lực dọc trục theo cả hai chiều."),
        ("The spiral teeth of this program follow a logarithmic spiral. Gleason and Klingelnberg cutters make other curves: "
         "do not pair a gear from this program with a bought one.",
         "Răng xoắn trong phần mềm theo đường xoắn logarit. Máy Gleason hay Klingelnberg tạo đường răng khác: không ghép bánh "
         "của phần mềm với bánh mua sẵn."),
    )
    r.section("Good practice", "Kinh nghiệm thiết kế")
    r.points(
        ("Face width at most R / 3 and at most 10·m: the small end carries little.",
         "Bề rộng răng không quá R / 3 và không quá 10·m: phía mặt mút nhỏ chịu tải rất ít."),
        ("Profile shifts are opposite, x2 = −x1, so that the cones keep their angles.",
         "Hai hệ số dịch chỉnh ngược dấu, x2 = −x1, để góc côn không đổi."),
        ("Both apexes have to meet. Plan shims to set both gears along their axes, and look at the contact pattern.",
         "Hai đỉnh côn phải trùng nhau. Cần tính trước miếng đệm để chỉnh từng bánh dọc trục và kiểm tra vết tiếp xúc."),
    )
    p = SAMPLES["bevel"]
    r.section("Worked example", "Ví dụ tính")
    r.say("Straight teeth, z = 20 / 40, m = 2 mm, b = 12 mm.", "Răng thẳng, z = 20 / 40, m = 2 mm, b = 12 mm.")
    c = r.example(p)
    r.inside = True
    c.bevel()
    r.inside = False
    r.drawings(p, 2)
    d = sheet(SPIRAL, Options(views=("front", "section"), lang=r.lang))
    r.blocks.append(Picture(d, 16.5, r.t("The same pair with a spiral angle of 35°",
                                         "Cùng cặp bánh răng với góc xoắn 35°")))


def belt(r: Book) -> None:
    r.section("How it works", "Nguyên lý")
    r.say("The teeth of the belt sit in the grooves of the pulleys, so nothing slips. Cords of glass, steel or aramid carry "
          "the force and keep their length: the pitch line runs through them, outside the pulley. This is why a pulley is "
          "smaller than its pitch diameter.",
          "Răng đai nằm trong rãnh puli nên không trượt. Lõi sợi thuỷ tinh, thép hoặc aramid chịu lực và giữ nguyên chiều "
          "dài: đường trung hoà đi qua lõi, nằm ngoài puli. Vì vậy puli nhỏ hơn đường kính vòng chia của nó.")
    r.pic("belt", "Pulley and belt HTD 5M; u is the pitch line differential",
          "Puli và đai HTD 5M; u là khoảng từ đỉnh răng puli tới đường trung hoà", 13)
    r.rule("d = \\frac{z \\cdot p}{\\pi} \\quad d_a = d - 2 \\cdot u")
    r.section("The profiles", "Các loại biên dạng")
    r.table([r.t("Belt", "Đai"), r.t("Pitch p (mm)", "Bước p (mm)"), "u (mm)", r.t("Belt height (mm)", "Chiều cao đai (mm)"),
             r.t("Tooth", "Dạng răng"), r.t("Standard", "Tiêu chuẩn")],
            [[k.upper(), fmt(b.pitch), fmt(b.pld), fmt(b.height),
              r.t("curved", "cong") if b.form != "flat" else r.t("trapezoid", "hình thang"),
              "ISO 19347" if k in ("mxl", "xl") else "ISO 17396" if k.startswith("t") else "ISO 13050 (H)"
              if k.startswith("htd") else r.t("maker's own", "của hãng")] for k, b in BELTS.items()],
            [2.6, 2.4, 2.0, 3.2, 2.8, 3.4])
    r.points(
        ("GT2 2M and 3M: positioning, printers, small robots. Little backlash.",
         "GT2 2M và 3M: định vị, máy in 3D, robot nhỏ. Khe hở nhỏ."),
        ("HTD: high torque. T, AT: conveyors and linear axes. MXL, XL: light drives and older machines.",
         "HTD: mô men lớn. T, AT: băng tải, trục tịnh tiến. MXL, XL: truyền động nhẹ, kiểu cũ."),
        ("Belt and pulley must have the same profile: a GT2 belt does not run on an HTD pulley, even with the same pitch.",
         "Đai và puli phải cùng biên dạng: đai GT2 không chạy trong puli HTD dù cùng bước."),
    )
    r.say("Only the MXL and XL grooves of this program were compared with a standard (ISO 5294, since withdrawn; ISO 19347 "
          "covers these profiles today). The others come from catalogues of pulley makers: try the first part with your "
          "belt.",
          "Trong phần mềm, chỉ rãnh MXL và XL đã đối chiếu với tiêu chuẩn (ISO 5294, nay đã thu hồi; hiện các biên dạng này "
          "nằm trong ISO 19347). Các loại khác lấy theo catalogue của hãng puli: hãy thử chi tiết đầu tiên với đai thật.",
          "note")
    r.section("Length and centre distance", "Chiều dài đai và khoảng cách trục")
    r.pic("drive", "An open drive: wrap angle, straight parts and centre distance",
          "Bộ truyền hở: góc ôm, nhánh thẳng và khoảng cách trục", 12)
    r.rule("L \\approx 2 \\cdot a + \\frac{\\pi \\cdot \\left(d_1 + d_2\\right)}{2} + "
           "\\frac{\\left(d_2 - d_1\\right)^2}{4 \\cdot a}", "Good estimate; the program uses the exact length",
           "Công thức gần đúng; phần mềm dùng chiều dài chính xác")
    r.say("The length has to be a whole number of pitches, and closed belts are only sold in certain lengths. So choose the "
          "belt first and take the centre distance that follows from it.",
          "Chiều dài phải là bội nguyên của bước, và đai vòng chỉ bán theo một số chiều dài. Vì vậy chọn đai trước rồi lấy "
          "khoảng cách trục tính theo đai.")
    r.section("Good practice", "Kinh nghiệm thiết kế")
    r.points(
        ("At least 6 teeth of the small pulley in mesh; an idler on the outside of the belt increases the wrap angle.",
         "Ít nhất 6 răng puli nhỏ ăn khớp với đai; dùng puli căng từ phía ngoài để tăng góc ôm."),
        ("Do not go below the smallest number of teeth that the belt maker allows, or the cords break.",
         "Không dùng puli nhỏ hơn số răng tối thiểu hãng đai cho phép, nếu không lõi đai sẽ gãy."),
        ("Flanges on both sides of one pulley, usually the small one: the belt always drifts to one side.",
         "Cần vành chặn hai bên trên một puli, thường là puli nhỏ, vì đai luôn chạy lệch về một phía."),
        ("Provide for tensioning: about 1 to 2 % of the centre distance. Take the preload and the force per width from the maker's data.",
         "Phải có chỗ căng đai: khoảng 1 đến 2 % khoảng cách trục. Lực căng và lực cho phép trên mỗi mm bề rộng lấy theo "
         "hãng."),
    )
    p = SAMPLES["belt"]
    r.section("Worked example", "Ví dụ tính")
    r.say("HTD 5M, z = 20 / 40, wished centre distance 160 mm; 3 N·m at 1000 rpm.",
          "HTD 5M, z = 20 / 40, khoảng cách trục mong muốn 160 mm; 3 N·m, 1000 vòng/phút.")
    _loop_example(r, p)
    r.drawings(p, 1)


def _loop_example(r: Book, p: Project) -> None:
    c = r.example(p)
    r.inside = True
    c.wheels()
    c.loop()
    r.eq("i", "\\frac{z_2}{z_1}", "", c.d.pair["ratio"], en="Ratio", vi="Tỉ số truyền")
    c.strength()
    r.inside = False


def chain(r: Book) -> None:
    r.section("How it works", "Nguyên lý")
    r.say("The rollers of the chain seat in the gaps between the sprocket teeth. Chains carry high forces, stand heat and dirt and can "
          "be opened, but need lubrication and stretch as they wear.",
          "Con lăn của xích lăn vào rãnh đĩa xích. Xích chịu lực lớn, chịu nhiệt và bụi bẩn, tháo nối được, nhưng cần bôi trơn "
          "và dài ra do mòn.")
    r.pic("chain", "Inner and outer links in turn", "Mắt trong và mắt ngoài xen kẽ", 13)
    r.pic("sprocket", "On the sprocket the chain is a polygon", "Trên đĩa xích, dây xích là một đa giác", 13)
    r.rule("d = \\frac{p}{\\sin\\left(\\frac{\\pi}{z}\\right)}")
    r.section("Sizes of ISO 606", "Các cỡ xích theo ISO 606")
    r.say("The number is the pitch in sixteenths of an inch: 08 = 8/16 inch = 12.7 mm. A is the American series, B the "
          "European one. Chains and sprockets of A and B do not fit each other, even with the same pitch.",
          "Con số là bước tính theo 1/16 inch: 08 = 8/16 inch = 12.7 mm. A là dãy Mỹ, B là dãy châu Âu. Xích và đĩa của dãy A "
          "và B không lắp lẫn dù cùng bước.")
    r.table([r.t("Chain", "Xích"), "p (mm)", r.t("Roller d1 (mm)", "Con lăn d1 (mm)"),
             r.t("Inner width b1 (mm)", "Bề rộng trong b1 (mm)"), r.t("Pin d2 (mm)", "Chốt d2 (mm)"),
             r.t("Breaking load (kN)", "Tải phá hỏng (kN)")],
            [[k.upper(), fmt(c.pitch), fmt(c.roller), fmt(c.inside), fmt(c.pin), fmt(c.breaking / 1000)]
             for k, c in CHAINS.items()], [1.8, 2.2, 3.0, 3.4, 2.8, 3.2])
    r.say("Values of the 1982 edition; newer editions may give slightly different breaking loads. Take the data of your chain.",
          "Số liệu theo bản 1982; bản mới có thể khác đôi chút về tải phá hỏng. Hãy lấy số liệu của loại xích bạn dùng.", "note")
    r.section("The polygon effect", "Hiệu ứng đa giác")
    r.say("The links run over the corners of a polygon, so the speed of the chain goes up and down in time with the teeth. "
          "Few teeth make a drive rough and loud:",
          "Các mắt xích chạy qua đỉnh của đa giác nên vận tốc xích dao động theo từng răng. Ít răng thì chạy giật và ồn:")
    r.rule("\\frac{\\Delta v}{v} \\approx 1 - \\cos\\left(\\frac{\\pi}{z}\\right)")
    r.table([r.t("Teeth z", "Số răng z"), "9", "11", "13", "17", "19", "25"],
            [["Δv / v", *(f"{100 * (1 - math.cos(math.pi / z)):.1f} %" for z in (9, 11, 13, 17, 19, 25))]],
            [2.8, 2.1, 2.1, 2.1, 2.1, 2.1, 2.1])
    r.section("Good practice", "Kinh nghiệm thiết kế")
    r.points(
        ("From 17 teeth on the small sprocket, odd numbers preferred; not more than about 120 on the large one.",
         "Đĩa nhỏ từ 17 răng, ưu tiên số lẻ; đĩa lớn không quá khoảng 120 răng."),
        ("An even number of links: an odd one needs a cranked link, which is weaker. Odd teeth and even links spread the "
         "wear.",
         "Dùng số mắt chẵn: số lẻ phải có mắt chuyển, yếu hơn. Răng lẻ và mắt chẵn giúp mòn đều."),
        ("Centre distance of 30 to 50 pitches, slack side below, sag of about 1 to 2 % of the distance.",
         "Khoảng cách trục 30 đến 50 bước, nhánh chùng ở dưới, độ võng khoảng 1 đến 2 % khoảng cách trục."),
        ("Replace the chain when it is 2 to 3 % longer. Choose it with ISO 10823 and the power chart of the maker; the check "
         "of this program is only the static safety (at least 7).",
         "Thay xích khi dài thêm 2 đến 3 %. Chọn xích theo ISO 10823 và biểu đồ công suất của hãng; phần mềm này chỉ kiểm hệ "
         "số an toàn tĩnh (từ 7 trở lên)."),
    )
    p = SAMPLES["chain"]
    r.section("Worked example", "Ví dụ tính")
    r.say("Chain 08B, z = 19 / 38, wished centre distance 300 mm; 40 N·m at 300 rpm.",
          "Xích 08B, z = 19 / 38, khoảng cách trục mong muốn 300 mm; 40 N·m, 300 vòng/phút.")
    _loop_example(r, p)
    r.drawings(p, 1)


def spline(r: Book) -> None:
    r.section("How it works", "Nguyên lý")
    r.say("A splined shaft and its hub are an external and a ring gear with the same number of teeth: all teeth share "
          "the load. They carry more torque than a key, centre on the flanks and allow the hub to slide.",
          "Trục then hoa và moay-ơ là bánh răng ngoài và vành răng có cùng số răng: mọi răng cùng chịu tải. Then hoa chịu mô men "
          "lớn hơn then bằng, tự định tâm theo mặt răng và cho phép moay-ơ trượt dọc trục.")
    r.pic("spline", "Shaft and hub, backlash enlarged; only the flanks touch",
          "Trục và moay-ơ, khe hở vẽ rõ; chỉ mặt răng tiếp xúc", 13)
    r.section("ISO 4156 and DIN 5480", "ISO 4156 và DIN 5480")
    r.table([r.t("Property", "Đặc tính"), "ISO 4156", "DIN 5480"], [
        [r.t("Starts from", "Xuất phát từ"), r.t("module and number of teeth", "module và số răng"),
         r.t("reference diameter dB, so that bearings fit", "đường kính danh nghĩa dB, để lắp vừa ổ lăn")],
        [r.t("Pressure angle", "Góc áp lực"), "30°, 37.5°, 45°", "30°"],
        [r.t("Centring", "Định tâm"), r.t("on the flanks", "theo mặt răng"),
         r.t("on the flanks, also on a diameter", "theo mặt răng, cũng có loại theo đường kính")],
        [r.t("Profile shift", "Dịch chỉnh"), r.t("none", "không"), r.t("yes, fills up to dB", "có, để đạt đúng dB")],
    ], [3.6, 6.0, 6.8])
    r.say("The two do not fit each other. Vulcan Gear makes splines to DIN 5480, because they fit the bores of bearings. "
          "ISO 4156 gives the same kind of formulas for the metric module series.",
          "Hai hệ không lắp lẫn. Vulcan Gear dựng then hoa theo DIN 5480 vì khớp với lỗ ổ lăn. ISO 4156 dùng cùng kiểu công "
          "thức cho dãy module hệ mét.")
    r.rule("d_B = m \\cdot z + 2 \\cdot x \\cdot m + 1.1 \\cdot m \\quad d_{a1} = d_B - 0.2 \\cdot m \\quad "
           "d_{a2} = d_B - 2 \\cdot m", "Diameters of DIN 5480", "Các đường kính theo DIN 5480")
    r.say("A drawing says, for example, W 40×2×18×8f for the shaft and N 40×2×18×9H for the hub: reference diameter, module, "
          "teeth, tolerance.",
          "Bản vẽ ghi, ví dụ, W 40×2×18×8f cho trục và N 40×2×18×9H cho moay-ơ: đường kính danh nghĩa, module, số răng, cấp "
          "dung sai.")
    r.section("Load", "Tải trọng")
    r.rule("p_f = \\frac{2000 \\cdot T \\cdot K_A}{d_m \\cdot 0.75 \\cdot z \\cdot h_t \\cdot l}",
           "Pressure on the flanks when three quarters of the teeth carry",
           "Áp suất trên mặt răng, coi 3/4 số răng chịu tải")
    r.say("Usual limits for steel, from practice: 100 to 200 MPa for a fixed hub, 20 to 50 MPa when it slides without load, "
          "5 to 20 MPa when it slides under load. Longer than about dB does not help: the load stays at one end.",
          "Giới hạn thường dùng cho thép, theo kinh nghiệm: 100 đến 200 MPa khi lắp cố định, 20 đến 50 MPa khi trượt không tải, "
          "5 đến 20 MPa khi trượt có tải. Làm dài hơn khoảng dB không có lợi vì tải dồn về một đầu.")
    p = SAMPLES["spline"]
    r.section("Worked example", "Ví dụ tính")
    r.say("dB = 40 mm, m = 2 mm, length 25 mm, 400 N·m.", "dB = 40 mm, m = 2 mm, dài 25 mm, 400 N·m.")
    c = r.example(p)
    r.inside = True
    c.spline()
    c.systems()
    for g in c.d.gears:
        c.gear(g)
    c.spline_contact()
    c.strength()
    r.inside = False
    r.drawings(p, 1, 2)


def shaft(r: Book) -> None:
    r.section("Ways to hold a gear on its shaft", "Các cách lắp bánh răng lên trục")
    r.table([r.t("Connection", "Mối ghép"), r.t("Torque", "Mô men"), r.t("Use", "Dùng khi")], [
        [r.t("Round bore, pressed or glued", "Lỗ tròn, ép hoặc dán"), r.t("small to medium", "nhỏ đến vừa"),
         r.t("no keyway wanted; fit after ISO 286, for example H7/s6",
             "không muốn có rãnh then; lắp ghép theo ISO 286, ví dụ H7/s6")],
        [r.t("D bore", "Lỗ chữ D"), r.t("small", "nhỏ"), r.t("small motors, printed gears", "động cơ nhỏ, bánh in 3D")],
        [r.t("Parallel key", "Then bằng"), r.t("medium", "vừa"), r.t("the usual one; hub can be taken off",
                                                                   "thông dụng; tháo lắp được")],
        [r.t("Involute spline", "Then hoa thân khai"), r.t("large", "lớn"),
         r.t("shocks, sliding, both directions", "va đập, trượt dọc trục, đảo chiều")],
    ], [4.6, 3.2, 8.6])
    r.section("Parallel key", "Then bằng")
    r.pic("key", "Key and keyways of a 30 mm shaft", "Then và rãnh then của trục 30 mm", 11)
    r.table([r.t("Shaft up to d (mm)", "Trục đến d (mm)"), "b × h", r.t("Shaft t1", "Trục t1"), r.t("Hub t2", "Moay-ơ t2")],
            [[f"{KEYS[i - 1][0] if i else 6} – {k[0]}", f"{fmt(k[1])} × {fmt(k[2])}", fmt(k[3]), fmt(k[4])]
             for i, k in enumerate(KEYS[:12])], [4.4, 3.4, 3.0, 3.0])
    r.say("Sizes of DIN 6885-1, form B. ISO/R 773 had the same sizes but was withdrawn without a successor.",
          "Kích thước theo DIN 6885-1, kiểu B. ISO/R 773 có cùng kích thước nhưng đã bị thu hồi và không có bản thay thế.",
          "note")
    r.say("A key fails by pressure on its side in the hub. With the hub material as the weaker one:",
          "Then hỏng do dập mặt bên phía moay-ơ. Khi vật liệu moay-ơ yếu hơn:")
    r.values = Values()
    d = design(SAMPLES["shaft"])
    g = d.gears[0]
    b, h, t1 = 8.0, 7.0, 4.0
    r.set("T", 120, "N·m")
    r.set("d", g.spec.bore, "mm")
    r.set("h", h, "mm")
    r.set("t_1", t1, "mm")
    r.set("l", g.spec.width + g.spec.hub_length, "mm")
    r.known("T", "d", "h", "t_1", "l")
    r.eq("p", "\\frac{2000 \\cdot T}{d \\cdot \\left(h - t_1\\right) \\cdot l}", "MPa",
         2000 * 120 / (30 * (h - t1) * (g.spec.width + g.spec.hub_length)))
    r.say("For steel hubs about 100 MPa with an even load is a usual limit, half of it with shocks. Printed hubs: 10 to 20 MPa; "
          "a D bore or a metal hub is better.",
          "Với moay-ơ thép, giới hạn thường dùng khoảng 100 MPa khi tải êm, một nửa khi có va đập. Moay-ơ in 3D: 10 đến 20 MPa; "
          "nên dùng lỗ chữ D hoặc moay-ơ kim loại.")
    _ = b
    r.section("Body of the gear", "Thân bánh răng")
    r.points(
        ("Between keyway and tooth root at least 2.5·m of material, else make pinion and shaft in one piece.",
         "Từ đáy rãnh then tới chân răng nên còn ít nhất 2.5·m vật liệu; nếu không đủ, làm liền bánh răng với trục."),
        ("Hub diameter about 1.6·d for steel and 1.8·d for cast iron or plastic; length about 1 to 1.5·d.",
         "Đường kính moay-ơ khoảng 1.6·d với thép, 1.8·d với gang hoặc nhựa; chiều dài khoảng 1 đến 1.5·d."),
        ("Lightening holes: leave a rim of at least 1.2 times the tooth height below the roots, or the root stress rises.",
         "Lỗ giảm khối lượng: chừa vành dưới chân răng ít nhất 1.2 lần chiều cao răng, nếu không ứng suất chân răng tăng."),
        ("Chamfer the tip edges on both faces (about 0.1·m to 0.2·m) to avoid burrs and damage.",
         "Vát cạnh đỉnh răng ở hai mặt (khoảng 0.1·m đến 0.2·m) để tránh ba via và sứt mẻ."),
    )
    r.drawings(SAMPLES["shaft"])


def accuracy(r: Book) -> None:
    r.section("Tolerance classes", "Cấp chính xác")
    r.say("ISO 1328-1 sorts gears into classes 1 (finest) to 11. From one class to the next all tolerances grow by the "
          "factor √2. What counts is the deviation of the flanks from the ideal ones: pitch (fp, Fp), profile (Fα) and helix "
          "(Fβ).",
          "ISO 1328-1 chia bánh răng thành cấp 1 (chính xác nhất) đến cấp 11. Qua mỗi cấp, mọi dung sai tăng √2 lần. Đại lượng "
          "đánh giá là sai lệch của mặt răng so với lý tưởng: bước (fp, Fp), biên dạng (Fα) và hướng răng (Fβ).")
    r.table([r.t("Class", "Cấp"), r.t("How it is made", "Cách gia công"), r.t("Pitch line speed", "Vận tốc vòng"),
             r.t("For example", "Ví dụ")], [
        ["4 – 6", r.t("ground", "mài"), r.t("above 15 m/s", "trên 15 m/s"),
         r.t("vehicle and machine tool gearboxes", "hộp số ô tô, máy công cụ")],
        ["7 – 8", r.t("hobbed, shaved, skived", "phay lăn, cà, tiện răng"), "5 – 15 m/s",
         r.t("industrial gearboxes", "hộp giảm tốc công nghiệp")],
        ["9 – 10", r.t("hobbed, wire cut, milled", "phay lăn, cắt dây, phay CNC"), r.t("up to 5 m/s", "đến 5 m/s"),
         r.t("simple drives, hand drives", "truyền động đơn giản, quay tay")],
        ["11 +", r.t("printed, moulded, cast", "in 3D, ép nhựa, đúc"), r.t("up to 2 m/s", "đến 2 m/s"),
         r.t("prototypes, toys", "mẫu thử, đồ chơi")],
    ], [1.8, 5.2, 3.8, 5.6])
    r.say("These assignments come from practice, not from the standard.",
          "Cách xếp này là kinh nghiệm, không nằm trong tiêu chuẩn.", "note")
    r.section("Backlash and tooth thickness", "Khe hở cạnh răng và bề dày răng")
    r.say("Backlash leaves room for errors, thermal expansion and oil. It is made by thinner teeth (allowances Esns and Esni of the normal "
          "tooth thickness, always negative) or by a larger centre distance. Usual: 0.03·m to 0.05·m for machined gears, about "
          "0.1 to 0.2 mm for printed ones.",
          "Khe hở cạnh răng bù cho sai số, giãn nở nhiệt và chừa chỗ cho dầu. Tạo khe hở bằng cách làm răng mỏng đi (sai lệch bề "
          "dày răng pháp Esns và Esni, luôn âm) hoặc tăng khoảng cách trục. Thường dùng: 0.03·m đến 0.05·m với bánh gia công "
          "cắt gọt, khoảng 0.1 đến 0.2 mm với bánh in 3D.")
    r.rule("j_{bn} \\approx - \\left(E_{sn1} + E_{sn2}\\right) \\cdot \\cos\\alpha_n + 2 \\cdot \\Delta a \\cdot "
           "\\sin\\alpha_n", "Normal backlash from thinner teeth and from the change Δa of the centre distance",
           "Khe hở pháp tuyến do răng mỏng đi và do khoảng cách trục thay đổi Δa")
    r.section("Measuring the tooth thickness", "Đo bề dày răng")
    r.pic("span", "Span over k teeth, with disc micrometer or caliper",
          "Khoảng pháp tuyến chung qua k răng, đo bằng panme đĩa hoặc thước cặp", 13)
    r.points(
        ("Span Wk: the jaws touch two flanks, the line between them touches the base circle. Slight tilting does not matter. "
         "Not for ring gears of small width, and helical gears must be wide enough: b > Wk·sin βb.",
         "Khoảng pháp tuyến chung Wk: hai má đo chạm hai mặt răng, đường nối tiếp xúc vòng cơ sở. Nghiêng nhẹ thước không ảnh "
         "hưởng. Với bánh răng nghiêng, bề rộng phải đủ: b > Wk·sin βb."),
        ("Over pins MdK: two pins in opposite spaces; works on narrow and on ring gears (between the pins).",
         "Kích thước qua con lăn MdK: hai con lăn đặt ở hai rãnh đối diện; dùng được cho bánh hẹp và vành răng (đo phía trong)."),
    )
    r.pic("pins", "Measurement over two pins", "Đo qua hai con lăn", 9)
    r.section("Checking a printed or milled gear", "Kiểm tra bánh đã in hoặc đã phay")
    r.say("Two errors add up in a made part: every surface lies further out by δ (width of the printed line, cutter not deep "
          "enough), and the whole part is larger by the share s (shrinkage, scale of the machine). Two measurements separate "
          "them, because δ changes every dimension by about the same amount, but s changes a large dimension more:",
          "Sai số của chi tiết thật gồm hai phần cộng lại: mọi bề mặt dư ra một lượng δ (bề rộng đường in, dao ăn chưa đủ sâu), và "
          "cả chi tiết to hơn theo tỉ lệ s (co ngót, tỉ lệ của máy). Hai số đo tách được hai phần này, vì δ làm mọi kích thước "
          "lệch gần như nhau, còn s làm kích thước lớn lệch nhiều hơn:")
    r.rule("\\Delta W_k \\approx 2 \\cdot \\delta \\cdot \\cos\\beta_b + s \\cdot W_k",
           "Error of the span measurement", "Sai lệch của khoảng pháp tuyến chung")
    r.rule("\\Delta d_a = 2 \\cdot \\delta + s \\cdot d_a", "Error of the tip diameter", "Sai lệch của đường kính đỉnh")
    r.points(
        ("The backlash becomes smaller by about 2·δ/cos αt for each gear made this way. A pair that is designed without "
         "backlash therefore jams when it is printed.",
         "Mỗi bánh làm như vậy khiến khe hở cạnh răng giảm khoảng 2·δ/cos αt. Vì vậy cặp bánh thiết kế không có khe hở sẽ bị kẹt "
         "khi in ra."),
        ("Correction in the slicer: change the horizontal expansion by −δ and the scale in X and Y to 1/(1 + s). View > Check a "
         "made gear does this calculation.",
         "Hiệu chỉnh trong slicer: thay đổi horizontal expansion một lượng −δ và đặt tỉ lệ X, Y bằng 1/(1 + s). Mục Hiển thị > "
         "Kiểm tra bánh đã gia công làm phép tính này."),
        ("Measure at several places around the gear, away from the first layer (it is often squeezed wider) and from the seam.",
         "Đo ở nhiều chỗ quanh bánh, tránh lớp in đầu tiên (thường bị ép rộng ra) và đường nối lớp in."),
    )
    p = SAMPLES["accuracy"]
    r.section("Worked example", "Ví dụ tính")
    r.say("z = 22, m = 2 mm, b = 20 mm, class 7, allowances −40 / −70 µm.",
          "z = 22, m = 2 mm, b = 20 mm, cấp 7, sai lệch bề dày răng −40 / −70 µm.")
    c = r.example(p, brief=False)
    r.inside = True
    c.systems()
    c.gear(c.d.gears[0])
    r.inside = False
    r.drawings(p)


def strength(r: Book) -> None:
    r.section("How gears fail", "Bánh răng hỏng thế nào")
    r.table([r.t("Damage", "Dạng hỏng"), r.t("Cause", "Nguyên nhân"), r.t("Remedy", "Khắc phục"),
             r.t("Standard", "Tiêu chuẩn")], [
        [r.t("Tooth breakage", "Gãy răng"), r.t("bending stress in the root", "ứng suất uốn ở chân răng"),
         r.t("larger module, larger fillet, x > 0", "tăng module, tăng góc lượn, x > 0"), "ISO 6336-3"],
        [r.t("Pitting", "Tróc rỗ mặt răng"), r.t("contact stress on the flank", "ứng suất tiếp xúc trên mặt răng"),
         r.t("larger diameter or width, harder flanks", "tăng đường kính hoặc bề rộng, tăng độ cứng"), "ISO 6336-2"],
        [r.t("Scuffing", "Dính xước"), r.t("oil film breaks down", "màng dầu bị phá vỡ"),
         r.t("oil with additives, smoother flanks", "dầu có phụ gia, giảm độ nhám"), "ISO/TS 6336-20, 6336-21"],
        [r.t("Wear", "Mài mòn"), r.t("dirt, slow speed", "bụi bẩn, tốc độ thấp"),
         r.t("sealing, thicker oil", "làm kín, dầu đặc hơn"), "–"],
    ], [3.2, 4.4, 5.6, 3.2])
    r.say("Vulcan Gear checks breakage and pitting. Gears with a small module or a brittle material usually break first; soft "
          "and long-running ones pit first.",
          "Vulcan Gear kiểm gãy răng và tróc rỗ. Bánh module nhỏ hoặc vật liệu giòn thường gãy trước; bánh mềm, chạy lâu "
          "thường tróc rỗ trước.")
    r.section("Contact stress", "Ứng suất tiếp xúc")
    r.pic("hertz", "Two flanks touch like two cylinders (Hertz)", "Hai mặt răng tiếp xúc như hai hình trụ (Hertz)", 10)
    r.rule("\\sigma_{H0} = Z_H \\cdot Z_E \\cdot Z_\\varepsilon \\cdot Z_\\beta \\cdot \\sqrt{\\frac{F_t}{d_1 \\cdot b} "
           "\\cdot \\frac{u + 1}{u}}", "Nominal stress at the pitch point", "Ứng suất danh nghĩa tại tâm ăn khớp")
    r.rule("\\sigma_H = Z_B \\cdot \\sigma_{H0} \\cdot \\sqrt{K_A \\cdot K_V \\cdot K_{H\\beta} \\cdot K_{H\\alpha}} \\quad "
           "S_H = \\frac{\\sigma_{Hlim} \\cdot Z_{NT}}{\\sigma_H}")
    r.section("Bending stress in the root", "Ứng suất uốn chân răng")
    r.pic("root", "Critical section at the 30° tangents of the fillet",
          "Tiết diện nguy hiểm tại tiếp tuyến 30° với góc lượn chân răng", 9.5)
    r.rule("\\sigma_F = \\frac{F_t}{b \\cdot m_n} \\cdot Y_F \\cdot Y_S \\cdot Y_\\beta \\cdot Y_B \\cdot K_A \\cdot K_V "
           "\\cdot K_{F\\beta} \\cdot K_{F\\alpha} \\quad S_F = \\frac{2 \\cdot \\sigma_{Flim} \\cdot Y_{NT}}{\\sigma_F}")
    r.section("The factors", "Các hệ số")
    r.symbols(
        ("K_A", "application factor: shocks from motor and machine", "hệ số chế độ làm việc: va đập từ động cơ và máy",
         "1 even, 1.25 light, 1.5 medium, 1.75 and more heavy", "1 êm, 1.25 nhẹ, 1.5 vừa, từ 1.75 nặng"),
        ("K_V", "dynamic factor: vibration of the teeth", "hệ số tải động: rung của răng",
         "calculated from class and speed", "tính từ cấp chính xác và vận tốc"),
        ("K_{H\\beta}", "load distribution over the face width", "phân bố tải theo bề rộng răng",
         "1.1 stiff shafts, 1.3 usual, 1.5 overhung", "1.1 trục cứng, 1.3 thường, 1.5 lắp công xôn"),
        ("K_{H\\alpha}", "load sharing between the pairs of teeth", "phân bố tải giữa các cặp răng",
         "table of ISO 6336-1", "bảng trong ISO 6336-1"),
        ("Z_H, Z_E", "shape of the flanks; elasticity of the materials", "hình dạng mặt răng; độ đàn hồi vật liệu",
         "ZE = 190 √MPa for steel on steel", "ZE = 190 √MPa với cặp thép – thép"),
        ("Y_F, Y_S", "form of the tooth; notch effect of the fillet", "dạng răng; tập trung ứng suất ở góc lượn",
         "YF·YS about 4", "YF·YS khoảng 4"),
        ("Z_{NT}, Y_{NT}", "life factors", "hệ số tuổi thọ", "see the diagram", "xem biểu đồ"),
        ("S_H, S_F", "safety", "hệ số an toàn", "SH from 1.0, SF from 1.4; more where people can get hurt",
         "SH từ 1.0, SF từ 1.4; cao hơn nếu có thể gây thương tích"),
    )
    r.pic("life", "Life factors of case-hardened steel as this program uses them",
          "Hệ số tuổi thọ của thép thấm cacbon tôi cứng dùng trong phần mềm", 11.5)
    r.section("Changing loads", "Tải thay đổi")
    r.say("A load spectrum lists torque, speed and share of the time. Every level uses up a part of the life; the sum of all "
          "parts has to stay below 1 (Palmgren and Miner, ISO 6336-6):",
          "Phổ tải liệt kê mô men, tốc độ và tỉ lệ thời gian của từng mức. Mỗi mức tiêu hao một phần tuổi thọ; tổng phải nhỏ hơn "
          "1 (Palmgren – Miner, ISO 6336-6):")
    r.rule("U = \\frac{n_1}{N_1} + \\frac{n_2}{N_2} + \\ldots \\le 1",
           "n: cycles at this level, N: cycles until failure at this level",
           "n: số chu kỳ ở mức đó, N: số chu kỳ đến khi hỏng ở mức đó")
    r.section("Limits of the method", "Phạm vi áp dụng")
    r.points(
        ("ISO 6336-1 names its range: working pressure angle 15° to 25°, helix angle up to 30°, transverse contact ratio 1.0 "
         "to 2.5. It is written for steel and cast iron.",
         "ISO 6336-1 nêu phạm vi: góc ăn khớp 15° đến 25°, góc nghiêng đến 30°, hệ số trùng khớp ngang 1.0 đến 2.5. Tiêu "
         "chuẩn viết cho thép và gang."),
        ("For plastic and printed gears the numbers are estimates: temperature, moisture and print layers have a strong effect. Test the parts.",
         "Với bánh nhựa và in 3D, kết quả chỉ là ước lượng: nhiệt, độ ẩm và hướng lớp in quyết định. Phải thử thực tế."),
        ("Factors for lubrication, roughness, speed, hardness pairing and size are taken as 1.",
         "Các hệ số bôi trơn, độ nhám, vận tốc, cặp độ cứng và kích thước lấy bằng 1."),
        ("This program is not certified. Have safety-relevant gears checked with the full standard.",
         "Phần mềm chưa được chứng nhận. Bánh răng liên quan an toàn phải được kiểm lại theo tiêu chuẩn đầy đủ."),
    )
    p = SAMPLES["strength"]
    r.section("Worked example", "Ví dụ tính")
    r.say("z = 20 / 50, m = 3 mm, b = 30 mm, 16MnCr5 case-hardened; 200 N·m at 1500 rpm for 10 000 hours.",
          "z = 20 / 50, m = 3 mm, b = 30 mm, thép 16MnCr5 thấm cacbon tôi cứng; 200 N·m, 1500 vòng/phút, 10 000 giờ.")
    c = r.example(p)
    r.inside = True
    _cylindrical(c)
    c.strength()
    r.inside = False


def materials(r: Book) -> None:
    r.section("Choosing a material", "Chọn vật liệu")
    r.say("σHlim limits the flank, σFlim the root. For steels both grow with the hardness; the values here are for medium "
          "quality (MQ of ISO 6336-5).",
          "σHlim giới hạn mặt răng, σFlim giới hạn chân răng. Với thép, cả hai tăng theo độ cứng; giá trị ở đây ứng với chất "
          "lượng trung bình (MQ trong ISO 6336-5).")
    rows: list[list[Any]] = []
    use = {
        "c45": ("general, medium load", "thông dụng, tải vừa"),
        "42crmo4": ("tougher, shafts with teeth", "dai hơn, trục liền răng"),
        "42crmo4n": ("little distortion, no grinding", "ít cong vênh, không cần mài"),
        "16mncr5": ("highest load, hardened flanks", "tải cao, mặt răng cứng"),
        "18crnimo7": ("highest load, large gears", "tải rất cao, bánh lớn"),
        "304": ("rust-free, food, medical; galls when dry", "chống gỉ, thực phẩm, y tế; dễ dính khi khô"),
        "cusn12": ("worm wheels", "bánh vít"),
        "7075": ("light, anodised, small load", "nhẹ, anod hoá, tải nhỏ"),
        "pom": ("quiet, runs dry", "êm, chạy khô được"),
        "pa66": ("tough, absorbs water", "dai, hút ẩm"),
        "pa12": ("printed small series", "loạt nhỏ in 3D"),
        "pacf": ("stiff prints", "bản in cứng"),
        "pla": ("trials only, softens at 60 °C", "chỉ để thử, mềm ở 60 °C"),
        "petg": ("trials, somewhat tougher", "để thử, dai hơn PLA"),
        "abs": ("trials, more heat-resistant", "để thử, chịu nhiệt tốt hơn"),
    }
    for k, m in MATERIALS.items():
        rows.append([w(f"m_{k}", r.lang) + (" *" if m.estimate else ""), fmt(m.sh), fmt(m.sf), fmt(m.e), r.t(*use[k])])
    r.table([r.t("Material", "Vật liệu"), "σHlim (MPa)", "σFlim (MPa)", "E (MPa)", r.t("Use", "Dùng cho")], rows,
            [5.2, 2.3, 2.3, 2.0, 4.6])
    r.say("* Estimates, no standard gives them. Replace them with data of the supplier or your own tests (material “Custom "
          "values”).",
          "* Giá trị ước lượng, không có trong tiêu chuẩn. Hãy thay bằng số liệu nhà cung cấp hoặc kết quả thử của bạn (chọn vật "
          "liệu “Tự nhập”).", "note")
    r.section("Heat treatment", "Nhiệt luyện")
    r.points(
        ("Quenched and tempered (C45, 42CrMo4; about 200 to 320 HB): teeth are cut after the treatment. Simple and tough.",
         "Tôi ram / nhiệt luyện cải thiện (C45, 42CrMo4; khoảng 200 đến 320 HB): cắt răng sau nhiệt luyện. Đơn giản và dai."),
        ("Case-hardened (16MnCr5, 18CrNiMo7-6; 58 to 62 HRC): hard skin on a tough core. Highest load, but it distorts: grind "
         "the flanks. Depth of the case about 0.15·m to 0.2·m.",
         "Thấm cacbon tôi cứng (16MnCr5, 18CrNiMo7-6; 58 đến 62 HRC): vỏ cứng, lõi dai. Chịu tải cao nhất nhưng cong vênh nên "
         "phải mài mặt răng. Chiều sâu thấm khoảng 0.15·m đến 0.2·m."),
        ("Nitrided (42CrMo4): thin hard skin at low temperature, hardly any distortion; sensitive to shocks.",
         "Thấm nitơ (42CrMo4): lớp cứng mỏng, nhiệt độ thấp nên hầu như không cong vênh; nhạy với va đập."),
    )
    r.section("Pairs of materials", "Ghép cặp vật liệu")
    r.points(
        ("The pinion turns more often: make it about 20 to 40 HB harder than the gear when both are only tempered.",
         "Bánh nhỏ quay nhiều vòng hơn: nên cứng hơn bánh lớn khoảng 20 đến 40 HB nếu cả hai chỉ tôi ram."),
        ("Steel with plastic runs quietly, and the steel carries off the heat. Plastic with plastic: use two different ones.",
         "Thép với nhựa chạy êm và thép giúp tản nhiệt. Nhựa với nhựa: nên dùng hai loại khác nhau."),
        ("Stainless steel on stainless steel and aluminium on aluminium gall: lubricate or change one of them.",
         "Inox với inox, nhôm với nhôm dễ dính xước: phải bôi trơn hoặc đổi vật liệu một bánh."),
    )
    r.section("Lubrication", "Bôi trơn")
    r.table([r.t("Pitch line speed", "Vận tốc vòng"), r.t("Usual lubrication", "Cách bôi trơn thường dùng")], [
        [r.t("up to 2 – 4 m/s", "đến 2 – 4 m/s"), r.t("grease", "mỡ")],
        [r.t("up to about 15 m/s", "đến khoảng 15 m/s"), r.t("oil bath: the gear dips in by one to three modules",
                                                           "ngâm dầu: bánh răng nhúng sâu 1 đến 3 lần module")],
        [r.t("above", "cao hơn"), r.t("oil jet", "phun dầu")],
    ], [5.5, 10.9])
    r.say("Values from practice.", "Giá trị theo kinh nghiệm.", "note")


TERMS = [
    ("addendum, dedendum", "chiều cao đầu răng, chiều cao chân răng", "ha, hf"),
    ("axial module", "module dọc trục", "mx"),
    ("backlash", "khe hở cạnh răng", "j"),
    ("base circle", "vòng cơ sở", "db"),
    ("basic rack", "thanh răng cơ sở", "–"),
    ("bevel gear, spiral bevel gear", "bánh răng côn, bánh răng côn răng xoắn", "–"),
    ("bore, keyway, key", "lỗ trục, rãnh then, then", "–"),
    ("carrier", "cần dẫn", "H"),
    ("centre distance", "khoảng cách trục", "a"),
    ("chain link, cranked link", "mắt xích, mắt chuyển", "–"),
    ("cone distance", "chiều dài côn", "R"),
    ("contact ratio (transverse, overlap, total)", "hệ số trùng khớp (ngang, dọc, tổng)", "εα, εβ, εγ"),
    ("contact stress", "ứng suất tiếp xúc", "σH"),
    ("crowning", "bù lồi mặt răng", "Cβ"),
    ("face width", "bề rộng răng", "b"),
    ("flank", "mặt răng", "–"),
    ("gear ratio", "tỉ số truyền", "i, u"),
    ("gear train, idler", "hệ bánh răng, bánh trung gian", "–"),
    ("hand (right, left)", "chiều nghiêng (phải, trái)", "–"),
    ("helical, herringbone teeth", "răng nghiêng, răng chữ V", "–"),
    ("helix angle", "góc nghiêng răng", "β"),
    ("hub", "moay-ơ", "–"),
    ("involute", "đường thân khai", "inv α"),
    ("lead, lead angle", "bước xoắn, góc nâng ren", "pz, γ"),
    ("life factor", "hệ số tuổi thọ", "ZNT, YNT"),
    ("line of action", "đường ăn khớp", "–"),
    ("load spectrum", "phổ tải", "–"),
    ("module, diametral pitch", "module, diametral pitch", "m, P"),
    ("normal, transverse section", "mặt cắt pháp, mặt mút", "n, t"),
    ("pinion, gear", "bánh nhỏ (chủ động), bánh lớn", "1, 2"),
    ("pitch", "bước răng", "p"),
    ("pitch circle (reference circle)", "vòng chia", "d"),
    ("pitch point, working pitch circle", "tâm ăn khớp, vòng lăn", "C, dw"),
    ("pitting, tooth breakage, scuffing", "tróc rỗ, gãy răng, dính xước", "–"),
    ("planet, sun, ring gear", "bánh hành tinh, bánh mặt trời, vành răng", "2, 1, 3"),
    ("pressure angle, operating pressure angle", "góc áp lực, góc ăn khớp", "α, αwt"),
    ("profile shift coefficient", "hệ số dịch chỉnh", "x"),
    ("rack", "thanh răng", "–"),
    ("rim, rim thickness", "vành, bề dày vành", "sR"),
    ("root fillet", "góc lượn chân răng", "ρ"),
    ("runout", "độ đảo", "Fr"),
    ("safety factor", "hệ số an toàn", "SH, SF"),
    ("self-locking", "tự hãm", "–"),
    ("span measurement", "khoảng pháp tuyến chung", "Wk"),
    ("spline", "then hoa", "–"),
    ("sprocket, roller chain", "đĩa xích, xích con lăn", "–"),
    ("timing belt, pulley, flange", "đai răng, puli, vành chặn", "–"),
    ("tip circle, root circle", "vòng đỉnh, vòng chân", "da, df"),
    ("tip clearance", "khe hở đỉnh răng", "c"),
    ("tolerance class", "cấp chính xác", "A"),
    ("tooth root stress", "ứng suất chân răng", "σF"),
    ("tooth thickness, space width", "bề dày răng, bề rộng rãnh", "s, e"),
    ("undercut", "cắt chân răng", "–"),
    ("worm, worm wheel, start", "trục vít, bánh vít, đầu mối ren", "z1"),
    ("wrap angle", "góc ôm", "φ"),
]


def terms(r: Book) -> None:
    r.section("English – Vietnamese", "Anh – Việt")
    r.say("These terms are used throughout the program. Symbols follow ISO 701 and ISO 21771-1.",
          "Toàn bộ phần mềm dùng các thuật ngữ này. Ký hiệu theo ISO 701 và ISO 21771-1.")
    r.table(["English", "Tiếng Việt", r.t("Symbol", "Ký hiệu")], [list(t) for t in TERMS], [7.2, 7.0, 2.2])
    r.section("Subscripts", "Chỉ số dưới")
    r.table([r.t("Letter", "Chỉ số"), r.t("Meaning", "Ý nghĩa")], [
        ["1, 2, 3", r.t("pinion, gear, ring gear of a planetary set", "bánh nhỏ, bánh lớn, vành răng của bộ hành tinh")],
        ["a, f, b, w", r.t("tip, root, base circle, working (rolling)", "đỉnh, chân, cơ sở, vòng lăn")],
        ["n, t, x", r.t("normal, transverse, axial", "pháp, mặt mút, dọc trục")],
        ["H, F", r.t("contact (Hertz), root (bending)", "tiếp xúc (Hertz), chân răng (uốn)")],
        ["α, β", r.t("in the direction of the profile, along the tooth", "theo hướng biên dạng, dọc theo răng")],
    ], [3.4, 13.0])


OPEN = [
    ("KISSsoft: spur planetary, ISO 6336:2019",
     "https://www.kadkraft.com/wp-content/uploads/2022/11/Planetary-Gear.pdf",
     "contact stress and tooth root of sun, planet and ring gear: YF and YS of the ring gear within 1 %",
     "ứng suất tiếp xúc và chân răng của mặt trời, hành tinh, vành răng: YF và YS của vành răng lệch dưới 1 %"),
    ("DNV Classification Note 41.2 (2012)", "https://rules.dnv.com/docs/pdf/dnvpm/cn/2012-05/CN41-2.pdf",
     "formulas for tooth form, rim thickness and life factors", "công thức dạng răng, bề dày vành và hệ số tuổi thọ"),
    ("IRS Classification Notes: marine gears",
     "https://www.irclass.org/media/8197/10-cn-marine-gears-parallel-axis-correction-2_december-2025.pdf",
     "load factors, rim thickness factor", "các hệ số tải, hệ số bề dày vành"),
    ("ISO 6336-6:2019, preview",
     "https://cdn.standards.iteh.ai/samples/63823/1fe6242aa5ed48809a3601be0fff9f01/ISO-6336-6-2019.pdf",
     "summing up the damage of a load spectrum", "cách cộng dồn hư hại của phổ tải"),
    ("ISO 6336-3:2006, preview",
     "https://cdn.standards.iteh.ai/samples/36329/397248b516d5483e871c403b4aac2c94/ISO-6336-3-2006.pdf",
     "critical section: 30° tangents, 60° for ring gears", "tiết diện nguy hiểm: tiếp tuyến 30°, vành răng 60°"),
    ("ISO 6336-1:1996/Cor.1:1998, preview",
     "https://cdn.standards.iteh.ai/samples/30962/95298d6922654581bae2285d61f85863/ISO-6336-1-1996-Cor-1-1998.pdf",
     "table of the transverse load factors KHα and KFα", "bảng hệ số phân bố tải ngang KHα và KFα"),
    ("IACS UR M56 (Rev.4)",
     "https://www.classnk.or.jp/hp/pdf/info_service/iacs_ur_and_ui/ur_m56_rev.4_corr.3_sep_2025_ul.pdf",
     "dynamic factor up to class 8, rim thickness factor", "hệ số tải động tới cấp 8, hệ số bề dày vành"),
]


def references(r: Book) -> None:
    r.section("How the sources were used", "Nguồn được dùng thế nào")
    r.say(f"Numbers, titles and validity of the ISO standards follow the open data of ISO (checked {CHECKED['en']}). "
          "Standards are revised: look at the page of the standard before you quote it in a contract.",
          f"Số hiệu, tên và hiệu lực của tiêu chuẩn ISO lấy theo dữ liệu mở của ISO (kiểm tra {CHECKED['vi']}). Tiêu chuẩn được "
          "soát xét định kỳ: hãy xem lại trang của tiêu chuẩn trước khi dẫn trong hợp đồng.")
    r.say("The standards have to be bought, and their full text was not available for this handbook. The explanations are "
          "general engineering knowledge in our own words; the formulas are those of the program and were compared with free "
          "previews and published examples where there were any. Values from practice are marked as such.",
          "Tiêu chuẩn phải mua và sổ tay này không có toàn văn. Phần giải thích là kiến thức kỹ thuật phổ thông viết lại bằng lời "
          "của chúng tôi; công thức là công thức phần mềm đang dùng, đã đối chiếu với bản xem trước miễn phí và ví dụ công bố ở "
          "những chỗ có. Giá trị kinh nghiệm đều được ghi rõ.", "note")
    r.section("All sources", "Danh mục nguồn")
    _sources(r, tuple(SOURCES))
    r.section("Free documents that the formulas were checked with", "Tài liệu miễn phí dùng để đối chiếu công thức")
    r.table([r.t("Document", "Tài liệu"), r.t("What was compared", "Nội dung đã đối chiếu")],
            [[Link(name, url), r.t(en, vi)] for name, url, en, vi in OPEN], [6.4, 10.0])
    r.section("Withdrawn standards that are still quoted", "Tiêu chuẩn đã thu hồi nhưng còn hay được dẫn")
    r.table([r.t("Old", "Bản cũ"), r.t("Today", "Hiện nay")], [
        ["ISO 21771:2007", "ISO 21771-1:2024, ISO 21771-2:2025"],
        ["ISO 23509:2016", "ISO 23509-1:2025"],
        ["ISO/TR 10828:2015", "ISO 10828:2024"],
        ["ISO/TS 14521:2020", "ISO 14521:2026"],
        ["ISO 5294:2012, ISO 5296:2012", r.t("no successor recorded; ISO 19347:2015 covers these profiles",
                                             "ISO không ghi bản thay thế; ISO 19347:2015 có các biên dạng này")],
        ["ISO/R 773:1969, ISO 2491:1974", r.t("no successor; DIN 6885-1", "không có bản thay thế; dùng DIN 6885-1")],
        ["ISO 1340:1976, ISO 1341:1976", r.t("no successor recorded (data on gear drawings)",
                                             "ISO không ghi bản thay thế (thông số trên bản vẽ bánh răng)")],
    ], [6.4, 10.0])


def _sources(r: Book, keys: tuple[str, ...]) -> None:
    rows: list[list[Any]] = [[Link(s.name, s.url), s.title, r.t(s.en, s.vi)] for s in (SOURCES[k] for k in keys)]
    r.table([r.t("Source", "Nguồn"), r.t("Title", "Tên"), r.t("For", "Dùng cho")], rows, [3.6, 8.4, 4.4])


@dataclass(frozen=True)
class Chapter:
    key: str
    en: str
    vi: str
    write: Callable[[Book], None]
    sources: tuple[str, ...]
    kinds: tuple[Kind, ...] = ()  # of a project: where the help of the input panel leads


CHAPTERS = [
    Chapter("choosing", "Choosing and designing a drive", "Chọn và thiết kế bộ truyền", choosing,
            ("2203", "129-1", "128-3", "1328-1", "21771-1")),
    Chapter("basics", "Basics of gear teeth", "Kiến thức cơ bản về răng", basics,
            ("53", "54", "701", "1122-1", "21771-1"), ("single",)),
    Chapter("external", "External spur and helical gears", "Bánh răng trụ ăn khớp ngoài", external,
            ("21771-1", "53", "54", "2203"), ("external",)),
    Chapter("shift", "Profile shift", "Dịch chỉnh biên dạng", shifting, ("21771-1", "53", "1122-1")),
    Chapter("internal", "Ring gears", "Vành răng (ăn khớp trong)", internal, ("21771-1", "53", "6336-3"), ("internal",)),
    Chapter("rack", "Rack and pinion", "Bánh răng – thanh răng", rack, ("21771-1", "21771-2", "53"), ("rack",)),
    Chapter("planetary", "Planetary gear sets", "Bộ truyền hành tinh", planetary, ("21771-1", "6336-1", "1122-1"),
            ("planetary",)),
    Chapter("train", "Gear trains", "Hệ bánh răng", train, ("21771-1", "1122-1"), ("train",)),
    Chapter("worm", "Worm gears", "Trục vít – bánh vít", worm, ("10828", "14521", "1122-2"), ("worm",)),
    Chapter("bevel", "Bevel gears", "Bánh răng côn", bevel, ("23509-1", "677", "678", "17485", "10300-1"), ("bevel",)),
    Chapter("belt", "Timing belt drives", "Bộ truyền đai răng", belt, ("5288", "5295", "13050", "17396", "19347"),
            ("belt",)),
    Chapter("chain", "Roller chain drives", "Bộ truyền xích con lăn", chain, ("606", "10823"), ("chain",)),
    Chapter("spline", "Involute splines", "Then hoa thân khai", spline, ("4156-1", "5480", "6413"), ("spline",)),
    Chapter("shaft", "Bore, key and body of the gear", "Lỗ trục, then và thân bánh răng", shaft,
            ("6885", "286-1", "129-1")),
    Chapter("accuracy", "Accuracy, backlash and measuring", "Cấp chính xác, khe hở và đo kiểm", accuracy,
            ("1328-1", "21771-2", "10064-2", "10064-3")),
    Chapter("strength", "Strength of the teeth", "Độ bền của răng", strength,
            ("6336-1", "6336-2", "6336-3", "6336-5", "6336-6")),
    Chapter("materials", "Materials and lubrication", "Vật liệu và bôi trơn", materials,
            ("6336-5", "683-1", "683-2", "683-3")),
    Chapter("terms", "Terms and symbols", "Thuật ngữ và ký hiệu", terms, ("701", "1122-1", "1122-2", "21771-1")),
    Chapter("references", "Sources", "Tài liệu tham khảo", references, ()),
]  # fmt: skip


@lru_cache(maxsize=2 * len(CHAPTERS))
def chapter(key: str, lang: Lang) -> Book:
    """Raises KeyError for a chapter that does not exist."""
    n = next((i for i, c in enumerate(CHAPTERS, 1) if c.key == key), 0)
    if not n:
        raise KeyError(key)
    c, r = CHAPTERS[n - 1], Book(lang, n)
    r.head(c.en, c.vi)
    c.write(r)
    if c.sources:
        r.section("Sources", "Nguồn tham khảo")
        _sources(r, c.sources)
    return r


def contents(lang: Lang) -> list[dict[str, Any]]:
    return [{"key": c.key, "title": f"{i}. {c.vi if lang == 'vi' else c.en}", "example": c.key in SAMPLES,
             "kinds": list(c.kinds)} for i, c in enumerate(CHAPTERS, 1)]


def example(key: str, lang: Lang) -> Project:
    """A project of its own each time."""
    c = next(c for c in CHAPTERS if c.key == key)
    name = f"{'Ví dụ' if lang == 'vi' else 'Example'} - {(c.vi if lang == 'vi' else c.en).replace(' – ', '-')}"
    return Project.model_validate({**SAMPLES[key].model_dump(exclude={"id"}), "name": name})


def write_docx(path: Path, lang: Lang) -> None:
    title = "SỔ TAY THIẾT KẾ BÁNH RĂNG" if lang == "vi" else "GEAR DESIGN HANDBOOK"
    under = "Kiến thức, công thức, ví dụ và bản vẽ mẫu" if lang == "vi" else "Basics, formulas, examples and drawings"
    checked = f"{'nguồn kiểm tra' if lang == 'vi' else 'sources checked'} {CHECKED[lang]}"
    blocks: list[Block] = [Para(c["title"]) for c in contents(lang)]
    for c in CHAPTERS:
        blocks += chapter(c.key, lang).blocks
    blocks_docx(blocks, (title, under, f"Vulcan Gear {__version__} · {checked}"), title.capitalize(), title.capitalize(),
                path)


__all__ = ["CHAPTERS", "SAMPLES", "SOURCES", "chapter", "contents", "example", "write_docx"]

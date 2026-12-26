"""Data sheet of a design as Excel workbook or PDF."""

from __future__ import annotations

import io
import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import __version__
from .design import Design, design, gear_values, hand_of, system_of
from .drawing import Options, sheet
from .model import Project, auto_values, keyway
from .strength import LOOSE, check, levels, material
from .words import WORDS, Lang, fmt, gear_name, kind_name, module_name, unit, w

Cell = str | float | int


@dataclass
class Section:
    title: str
    header: list[str]
    rows: list[list[Cell]]


GEAR = ["z", "x", "width", "d", "da", "df", "db", "dform", "outer", "h", "tip", "delta", "delta_a", "delta_f", "zv",
        "lead", "pitch", "flange_d", "throat_r", "pins", "pin_d", "pin_l",
        "length", "height", "span_k", "span", "span_max", "span_min", "pin", "over_pins", "pins_max",
        "pins_min", "fpt", "Fp", "Fa", "ffa", "fHa", "Fb", "ffb", "fHb", "Fr", "volume"]  # fmt: skip
MESH = ["a", "a0", "ratio", "loop", "links", "loop_length", "belt_width", "wrap", "inside", "db_ref", "bearing_h",
        "bearing_l", "travel", "x2", "lead_angle", "q", "cone", "delta1", "delta2", "alpha_w", "eps_a", "eps_b",
        "eps", "c1", "c2", "jt", "jn", "efficiency"]  # fmt: skip
STRENGTH = ["ft", "v", "t2", "force_w", "chain_s", "pressure", "loss", "sh", "SH1", "SH2", "sf1", "sf2", "SF1", "SF2"]


def _round(v: float) -> Cell:
    return round(v, 4) if isinstance(v, float) else v


def _system(p: Project, label: dict[str, str]) -> list[list[Cell]]:
    if p.kind in ("belt", "chain"):
        return [[label[f"{p.kind}_size"], "", (p.belt if p.kind == "belt" else p.chain).upper()]]
    if p.kind == "spline":
        return [[label["module"], "mm", p.module], [label["pressure_angle"], "°", 30]]
    out: list[list[Cell]] = [[label[module_name(p)], "mm", p.module],
                             [label["pressure_angle"], "°", p.pressure_angle]]
    if p.kind == "bevel" and p.helix_angle:
        out.append([label["spiral_angle"], "°", p.helix_angle])
    elif p.kind not in ("worm", "bevel"):
        out.append([label["helix_angle"], "°", p.helix_angle])
    return [*out, [label["quality"], "", f"ISO 1328-1: {p.quality}"]]


def sections(p: Project, lang: Lang, d: Design | None = None) -> list[Section]:
    d = d or design(p)
    label = {k: w(k, lang) for k in WORDS}
    names = [gear_name(p.kind, g.shape, g.index, g.worm, lang, getattr(g.spec, "name", "")) for g in d.gears]

    out = [Section(label["set"], [label["value"], label["unit"], ""], [
        [label["kind"], "", kind_name(p, lang)],
        *_system(p, label),
        *([label[k], unit(k), _round(v)] for k, v in d.summary.items() if k in label),
    ])]

    values = []
    for g in d.gears:
        v = gear_values(g, system_of(d, g)) | {"width": g.spec.width}
        if g.bore:
            v["bore"] = g.spec.bore
        values.append(v)
    rows: list[list[Cell]] = []
    for k in ["z", "x", "width", "bore", *GEAR[3:]]:
        if any(k in v for v in values):
            rows.append([label[k], unit(k), *(_round(v[k]) if k in v else "" for v in values)])
    if any(g.bore and g.spec.bore_type == "keyway" for g in d.gears):
        text = "Then DIN 6885: b x t2" if lang == "vi" else "Keyway DIN 6885: b x t2"
        ways = [keyway(g.spec) if g.bore and g.spec.bore_type == "keyway" else None for g in d.gears]
        rows.insert(4, [text, "mm", *(f"{fmt(v[0])} x {fmt(v[1])}" if v else "" for v in ways)])
    if any(g.bore and g.spec.bore_type == "dcut" for g in d.gears):
        flats = [(g.spec.flat or auto_values(g.spec)["flat"]) if g.bore and g.spec.bore_type == "dcut" else None
                 for g in d.gears]
        text = "Mặt vát chữ D tới thành đối diện" if lang == "vi" else "D flat to the opposite wall"
        rows.insert(4, [text, "mm", *(v or "" for v in flats)])
    hands = [w(hand_of(g), lang) if g.beta else "–" for g in d.gears]
    if p.kind not in ("belt", "chain", "spline"):
        rows.insert(3, [label["hand"], "", *hands])
    known = [f"m_{g.spec.material}" if f"m_{g.spec.material}" in WORDS else "m_c45" for g in d.gears]
    rows.append([label["material"], "", *(label[k] + (" *" if material(g.spec).estimate else "")
                                          for k, g in zip(known, d.gears, strict=True))])
    out.append(Section(label["gears"], [label["value"], label["unit"], *names], rows))

    seen, meshes = set(), []
    for m in d.meshes:
        pair = (d.placed[m.a].part, d.placed[m.b].part)
        if pair not in seen:
            seen.add(pair)
            meshes.append((pair, m.values))
    if meshes:
        head = [f"{names[a - 1]} – {names[b - 1]}" for (a, b), _ in meshes]
        rows = [[label[k], unit(k), *(_round(v[k]) if k in v else "" for _, v in meshes)]
                for k in MESH if any(k in v for _, v in meshes)]
        out.append(Section(label["meshes"], [label["value"], label["unit"], *head], rows))
    if p.load.on and meshes:
        results = check(d)
        head = [f"{names[r['parts'][0] - 1]} – {names[r['parts'][1] - 1]}" for r in results]
        rows = [[label[k], unit(k), *(_round(r["values"][k]) if k in r["values"] else "" for r in results)]
                for k in STRENGTH if any(k in r["values"] for r in results)]
        rows.append([label["verdict"], "", *(
            "–" if r["ok"] is None else label["ok" if r["ok"] else "not_ok"] for r in results)])
        out.append(Section(label["strength"], [label["value"], label["unit"], *head], rows))
        steps = [] if p.kind in LOOSE else levels(d)
        if steps:
            out.append(Section(label["spectrum"], [label["level"], label["torque_part"], label["speed_part"],
                                                   label["time_part"]],
                               [[str(n), s.torque, s.speed, _round(s.share)] for n, (s, _) in enumerate(steps, 1)]))
    if len(d.placed) > 1:
        rows = []
        for q in d.placed:
            axis = max(range(3), key=lambda i: abs(q.frame[2][i]))
            direction = f"{'+' if q.frame[2][axis] > 0 else '-'}{'XYZ'[axis]}"
            rows.append([names[q.part - 1], *(round(v, 4) for v in q.at), direction,
                         round(math.degrees(q.phase) % 360, 4)])
        out.append(Section(label["positions"], ["", "X (mm)", "Y (mm)", "Z (mm)", label["direction"],
                                                f"{label['phase']} (°)"], rows))
    return out


def estimates(p: Project, d: Design, lang: Lang) -> str:
    if not any(material(g.spec).estimate for g in d.gears):
        return ""
    return "* Số liệu bền là ước lượng." if lang == "vi" else "* The strength data of this material are estimates."


def write_xlsx(p: Project, lang: Lang, path: Path) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    d = design(p)
    book = Workbook()
    line = Side(style="thin", color="BBBBBB")
    box = Border(left=line, right=line, top=line, bottom=line)
    for n, s in enumerate(sections(p, lang, d)):
        page = book.active if n == 0 else book.create_sheet()
        page.title = s.title[:31]
        page["A1"] = f"{w('sheet', lang)}: {p.name}"
        page["A1"].font = Font(bold=True, size=14, color="B86210")
        page["A2"] = f"{datetime.now():%Y-%m-%d %H:%M} · Vulcan Gear {__version__}"
        page["A2"].font = Font(color="777777", size=9)
        for k, text in enumerate(s.header, 1):
            c = page.cell(4, k, text)
            c.font, c.fill, c.border = Font(bold=True), PatternFill("solid", fgColor="FBEBD9"), box
            c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="left" if k == 1 else "center")
        for i, row in enumerate(s.rows, 5):
            for k, v in enumerate(row, 1):
                c = page.cell(i, k)
                c.value = v
                if isinstance(v, str) and v[:1] in "=+-@":  # a name must not become a formula
                    c.data_type = "s"
                c.border = box
                if k > 1:
                    c.alignment = Alignment(horizontal="right" if isinstance(v, (int, float)) else "center",
                                            wrap_text=isinstance(v, str))
        page.column_dimensions["A"].width = 38
        for k in range(2, len(s.header) + 1):
            page.column_dimensions[get_column_letter(k)].width = 9 if k == 2 and s.header[1] == w("unit", lang) else 22
        page.freeze_panes = "B5"
        page.page_setup.orientation = "landscape"
        page.page_setup.fitToWidth, page.page_setup.fitToHeight = 1, 0
        page.sheet_properties.pageSetUpPr.fitToPage = True
        if note := estimates(p, d, lang) if n == 1 else "":
            page.cell(len(s.rows) + 6, 1, note).font = Font(italic=True, color="777777")
    book.save(path)


def _fonts() -> tuple[str, str]:
    """A font with Vietnamese letters; the ones built into PDF have none."""
    import os

    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    folder = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    for normal, bold in (("arial.ttf", "arialbd.ttf"), ("segoeui.ttf", "segoeuib.ttf")):
        if (folder / normal).is_file() and (folder / bold).is_file():
            pdfmetrics.registerFont(TTFont("Body", str(folder / normal)))
            pdfmetrics.registerFont(TTFont("BodyBold", str(folder / bold)))
            return "Body", "BodyBold"
    return "Helvetica", "Helvetica-Bold"


def write_pdf(p: Project, lang: Lang, path: Path) -> None:
    from xml.sax.saxutils import escape

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from .report import _height, raster

    d = design(p)
    normal, bold = _fonts()
    text = ParagraphStyle("text", fontName=normal, fontSize=8.5, leading=10.5)
    right = ParagraphStyle("right", parent=text, alignment=2)
    head = ParagraphStyle("head", parent=text, fontName=bold)
    title = ParagraphStyle("title", fontName=bold, fontSize=17, leading=21, textColor=colors.HexColor("#B86210"))
    part = ParagraphStyle("part", fontName=bold, fontSize=11.5, leading=15, spaceBefore=9, spaceAfter=4)
    small = ParagraphStyle("small", parent=text, textColor=colors.HexColor("#777777"))
    wide = A4[0] - 30 * mm
    story = [Paragraph(escape(f"{w('sheet', lang)}: {p.name}"), title),
             Paragraph(f"{datetime.now():%Y-%m-%d %H:%M} · Vulcan Gear {__version__}", small), Spacer(1, 4 * mm)]
    png = raster(sheet(p, Options(table=False, lang=lang)), 1800)
    tall = _height(png)
    size = min(wide, 100 * mm / tall)
    story.append(Image(io.BytesIO(png), width=size, height=size * tall))
    for s in sections(p, lang, d):
        fixed = 1 if s.header[1:2] != [w("unit", lang)] else 2
        for at in range(fixed, len(s.header), 6 if fixed == 1 else 4):  # not more columns than the page is wide
            to = min(at + (6 if fixed == 1 else 4), len(s.header))
            rows = [[Paragraph(escape(str(c)), head) for c in [*s.header[:fixed], *s.header[at:to]]]]
            for r in s.rows:
                cells = [*r[:fixed], *r[at:to]]
                shown = [escape(fmt(c) if isinstance(c, (int, float)) else c) for c in cells]
                rows.append([Paragraph(c, text if k < fixed else right) for k, c in enumerate(shown)])
            first = [58 * mm, 16 * mm][:fixed] if fixed == 2 else [40 * mm]
            each = min((wide - sum(first)) / (to - at), 45 * mm)
            table = Table(rows, colWidths=[*first, *([each] * (to - at))], repeatRows=1, hAlign="LEFT")
            table.setStyle(TableStyle([
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#BBBBBB")),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#FBEBD9")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
            ]))
            story += [Paragraph(escape(s.title), part), table]
    if note := estimates(p, d, lang):
        story += [Spacer(1, 2 * mm), Paragraph(note, small)]

    def footer(canvas: object, doc: object) -> None:
        canvas.setFont(normal, 8)  # type: ignore[attr-defined]
        canvas.drawCentredString(A4[0] / 2, 9 * mm, f"{p.name} · {doc.page}")  # type: ignore[attr-defined]

    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=14 * mm,
                      bottomMargin=16 * mm, title=p.name, author="Vulcan Gear").build(
        story, onFirstPage=footer, onLaterPages=footer)

"""Report and data sheet as HTML, for the windows that show them before they are saved.

Made from the same blocks and tables as the files. The page puts it into its own document, so every
text goes through `escape`; the classes are in frontend/src/styles.css.
"""

from __future__ import annotations

import base64
from html import escape

from .datasheet import estimates, sections
from .design import design
from .drawing import Options, sheet, to_svg
from .model import Project
from .omml import Node, mathml
from .report import _NUMBER, Block, Formula, Head, Link, Para, Picture, Table, build, numeric, pieces, titles
from .words import Lang, fmt, w


def _top(*lines: str) -> str:
    return "".join(f'<p class="t{i}">{escape(t)}</p>' for i, t in enumerate(lines, 1))


def _text(text: str) -> str:
    return "".join(f"<sub>{escape(t)}</sub>" if low else escape(t) for t, low in pieces(text))


def _cell(v: str | Node | Link, right: bool) -> str:
    if isinstance(v, Node):
        return f"<td>{mathml(v)}</td>"
    if isinstance(v, Link):
        return f'<td><a href="{escape(v.url)}" target="_blank" rel="noreferrer">{escape(v.text)}</a></td>'
    return f"<td{' class="num"' if right and _NUMBER.fullmatch(v) else ''}>{_text(v)}</td>"


def _table(header: list[str], rows: list[list[str | float | Node]] | list[list[str | Node | Link]]) -> str:
    rows = [[v if isinstance(v, str | Node | Link) else fmt(v) for v in row] for row in rows]
    right = [numeric(rows, n) for n in range(len(header))]
    head = "".join(f"<th>{_text(t)}</th>" for t in header)
    body = "".join(f"<tr>{''.join(map(_cell, row, right))}</tr>" for row in rows)
    return f'<div class="wide"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def report_html(p: Project, lang: Lang, notes: list[str], picture: bytes | None) -> str:
    r = build(p, lang, notes, picture)
    return _top(*titles(r, p)) + blocks_html(r.blocks)


def blocks_html(blocks: list[Block]) -> str:
    out: list[str] = []
    bullets = False
    for b in blocks:
        bullet = isinstance(b, Para) and b.style == "bullet"
        if bullet != bullets:
            out.append("<ul>" if bullet else "</ul>")
            bullets = bullet
        if isinstance(b, Head):
            out.append(f"<h{b.level + 1}>{escape(b.text)}</h{b.level + 1}>")
        elif isinstance(b, Para):
            text = _text(b.text)
            out.append(f"<li>{text}</li>" if bullet else f'<p class="{b.style or "text"}">{text}</p>')
        elif isinstance(b, Formula):
            number = f"<span>({b.number})</span>" if b.number else ""
            out.append(f'<div class="formula"><div>{"".join(mathml(*line) for line in b.lines)}</div>{number}</div>')
        elif isinstance(b, Table):
            out.append(_table(b.header, b.rows))
        elif isinstance(b, Picture):
            image = (f'<img alt="" src="data:image/png;base64,{base64.b64encode(b.image).decode()}">'
                     if isinstance(b.image, bytes) else to_svg(b.image))
            out.append(f"<figure>{image}<figcaption>{_text(b.text)}</figcaption></figure>")
    return "".join(out) + ("</ul>" if bullets else "")


def sheet_html(p: Project, lang: Lang) -> str:
    d = design(p)
    out = [_top(f"{w('sheet', lang)}: {p.name}"),
           f"<figure>{to_svg(sheet(p, Options(table=False, lang=lang)))}</figure>"]
    for s in sections(p, lang, d):
        out += [f"<h2>{escape(s.title)}</h2>", _table(s.header, s.rows)]
    if note := estimates(p, d, lang):
        out.append(f'<p class="note">{escape(note)}</p>')
    return "".join(out)

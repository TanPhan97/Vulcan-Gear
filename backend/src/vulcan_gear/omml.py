r"""Formulas for Word: a small part of LaTeX -> tree -> native Word equations (OMML).

The same tree is also evaluated, so a formula in the report is the calculation and not only a picture
of it (report.py, test_report.py).

Understood: \frac{}{} \sqrt[]{} ^ _ {} \left( \right) greek letters, \cdot \pm \le \ge \approx \to
\sin \cos \tan \arcsin \arccos \arctan \inv \ln \max \min \text{}, numbers and letters. A product always needs
\cdot. A subscript written {a1} keeps its letters upright when it is made of more than one.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from xml.sax.saxutils import escape

GREEK = {
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "varepsilon": "ε", "zeta": "ζ",
    "eta": "η", "theta": "θ", "vartheta": "ϑ", "kappa": "κ", "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ",
    "pi": "π", "rho": "ρ", "varrho": "ϱ", "sigma": "σ", "tau": "τ", "phi": "φ", "varphi": "φ", "psi": "ψ",
    "omega": "ω", "Delta": "Δ", "Sigma": "Σ", "Omega": "Ω",
}  # fmt: skip
SIGNS = {"cdot": "·", "times": "×", "pm": "±", "le": "≤", "ge": "≥", "approx": "≈", "ne": "≠", "to": "→",
         "Rightarrow": "⇒", "in": "∈", "quad": "\u2003", ",": "\u2009", ";": "\u2005", "ldots": "…", "mid": "|"}
SPACES = {"\u2003": 1, "\u2009": 0.17, "\u2005": 0.28}  # em
FUNCTIONS = {"sin", "cos", "tan", "arcsin", "arccos", "arctan", "inv", "ln", "max", "min"}


@dataclass(frozen=True)
class Node:
    kind: str  # row, num, id, sign, text, frac, sqrt, script, paren, fn
    text: str = ""
    parts: tuple[Node | None, ...] = ()


# --- reading -------------------------------------------------------------------------------------

TOKEN = re.compile(r"\\text\{[^}]*\}|\\[A-Za-z]+|\\.|\d+(?:\.\d+)?|\s+|.")


def parse(text: str) -> Node:
    tokens = [t for t in TOKEN.findall(text) if not t.isspace()]
    node, rest = _row(tokens, 0, "")
    if rest != len(tokens):
        raise ValueError(f"unexpected {tokens[rest]!r} in {text!r}")
    return node


def _row(t: list[str], i: int, end: str) -> tuple[Node, int]:
    out: list[Node] = []
    while i < len(t) and t[i] != end:
        if t[i] in ("}", "\\right", "]"):
            break
        node, i = _item(t, i)
        out.append(node)
    return (out[0] if len(out) == 1 else Node("row", parts=tuple(out))), i


def _group(t: list[str], i: int) -> tuple[Node, int]:
    if t[i] != "{":
        return _atom(t, i)
    node, i = _row(t, i + 1, "}")
    if i >= len(t) or t[i] != "}":
        raise ValueError("missing }")
    return node, i + 1


def _scripts(t: list[str], i: int) -> tuple[Node | None, Node | None, int]:
    sub = sup = None
    while i < len(t) and t[i] in "_^":
        if t[i] == "_":
            sub, i = _group(t, i + 1)
        else:
            sup, i = _group(t, i + 1)
    return sub, sup, i


def _item(t: list[str], i: int) -> tuple[Node, int]:
    if t[i][0] == "\\" and t[i][1:] in FUNCTIONS:
        name = t[i][1:]
        sub, sup, i = _scripts(t, i + 1)
        argument, i = _item(t, i)
        return Node("fn", name, (argument, sup, sub)), i
    base, i = _atom(t, i)
    sub, sup, i = _scripts(t, i)
    return (Node("script", parts=(base, sub, sup)) if sub or sup else base), i


def _atom(t: list[str], i: int) -> tuple[Node, int]:
    c = t[i]
    if c.startswith("\\text{"):
        return Node("text", c[6:-1]), i + 1
    if c[0] == "\\":
        name = c[1:]
        if name == "frac":
            a, i = _group(t, i + 1)
            b, i = _group(t, i)
            return Node("frac", parts=(a, b)), i
        if name == "sqrt":
            degree = None
            if t[i + 1] == "[":
                degree, i = _row(t, i + 2, "]")
            inside, i = _group(t, i + 1)
            return Node("sqrt", parts=(inside, degree)), i
        if name == "left":
            opened = t[i + 1]
            inside, i = _row(t, i + 2, "\\right")
            if i >= len(t) or t[i] != "\\right":
                raise ValueError("missing \\right")
            return Node("paren", opened + t[i + 1], (inside,)), i + 2
        if name in GREEK:
            return Node("id", GREEK[name]), i + 1
        if name in SIGNS:
            return Node("sign", SIGNS[name]), i + 1
        raise ValueError(f"unknown command {c}")
    if c == "{":
        return _group(t, i)
    if c == "(":
        inside, i = _row(t, i + 1, ")")
        if i >= len(t):
            raise ValueError("missing )")
        return Node("paren", "()", (inside,)), i + 1
    if c[0].isdigit():
        return Node("num", c), i + 1
    if c.isalpha():
        return Node("id", c), i + 1
    return Node("sign", "−" if c == "-" else c), i + 1


# --- values --------------------------------------------------------------------------------------

def key(n: Node | None) -> str:
    """The same text for the same symbol, however it was written."""
    if n is None:
        return ""
    return f"{n.kind}:{n.text}({','.join(key(p) for p in n.parts)})"


@dataclass(frozen=True)
class Value:
    v: float
    unit: str = ""
    shown: str = ""  # LaTeX; made from v when empty

    @property
    def number(self) -> float:
        return math.radians(self.v) if self.unit == "°" else self.v


def number(v: float) -> str:
    """About five digits, as LaTeX."""
    if v == 0 or not math.isfinite(v):
        return "0" if v == 0 else "\\text{∞}"
    size = math.floor(math.log10(abs(v)))
    if size >= 6 or size < -4:
        return f"{number(v / 10**size)} \\cdot 10^{{{size}}}"
    digits = max(4 - size, 0) if size < 0 else 4 if size < 2 else 3 if size < 3 else 2 if size < 4 else 1
    text = f"{v:.{digits}f}"
    text = text.rstrip("0").rstrip(".") if "." in text else text
    return text.replace("-", "−")


class Values:
    """Symbols in LaTeX -> their values."""

    def __init__(self) -> None:
        self._of: dict[str, Value] = {}

    def __setitem__(self, symbol: str, value: Value) -> None:
        self._of[key(parse(symbol))] = value

    def __getitem__(self, symbol: str) -> Value:
        return self._of[key(parse(symbol))]

    def find(self, n: Node) -> Value | None:
        return self._of.get(key(n))


def filled(n: Node, values: Values, inside: str = "") -> Node:
    """The formula with the numbers in place of the symbols."""
    v = values.find(n)
    if v is None and n.kind == "script" and n.parts[2]:  # x_1^2: the value of x_1, squared
        v = values.find(Node("script", parts=(n.parts[0], n.parts[1], None)) if n.parts[1] else n.parts[0])
        if v is not None:
            shown = parse(v.shown or number(v.v))
            if v.v < 0 or v.unit == "°" or shown.kind == "row":
                shown = Node("paren", "()", (shown,))
            return Node("script", parts=(shown, None, filled(n.parts[2], values)))
    if v is not None:
        shown = parse(v.shown or number(v.v))
        if v.unit == "°":
            shown = Node("row", parts=(shown, Node("sign", "°")))
        big = shown.kind == "row" and v.unit != "°"
        wrap = (v.v < 0 and inside != "alone") or (big and inside == "power")
        return Node("paren", "()", (shown,)) if wrap else shown
    parts = n.parts
    if n.kind in ("frac", "paren", "sqrt"):
        return Node(n.kind, n.text, tuple(p and filled(p, values, "alone") for p in parts))
    if n.kind == "script":
        base, sub, sup = parts
        assert base
        return Node("script", parts=(filled(base, values, "power"), sub, sup and filled(sup, values, "alone")))
    return Node(n.kind, n.text, tuple(p and filled(p, values) for p in parts))


def evaluate(n: Node, values: Values) -> float:
    """Angles are radians. Raises KeyError for a symbol without a value."""
    v = values.find(n)
    if v is not None:
        return v.number
    if n.kind == "num":
        return float(n.text)
    if n.kind == "id" and n.text == "π":
        return math.pi
    if n.kind == "paren":
        assert n.parts[0]
        inner = evaluate(n.parts[0], values)
        return abs(inner) if n.text == "||" else inner
    if n.kind == "frac":
        a, b = n.parts
        assert a and b
        return evaluate(a, values) / evaluate(b, values)
    if n.kind == "sqrt":
        a, degree = n.parts
        assert a
        return evaluate(a, values) ** (1 / (evaluate(degree, values) if degree else 2))
    if n.kind == "script" and n.parts[2]:
        base, sub, sup = n.parts
        assert base and sup
        return evaluate(Node("script", parts=(base, sub, None)) if sub else base, values) ** evaluate(sup, values)
    if n.kind == "fn":
        return _call(n, values)
    if n.kind == "row":
        return _sum(n.parts, values)
    raise KeyError(f"no value for {n}")


def _call(n: Node, values: Values) -> float:
    argument, power, _ = n.parts
    assert argument
    if n.text in ("max", "min"):
        inner = argument.parts[0] if argument.kind == "paren" else argument
        assert inner
        groups: list[list[Node]] = [[]]
        for p in inner.parts if inner.kind == "row" else (inner,):
            assert p
            if p == Node("sign", ";"):
                groups.append([])
            else:
                groups[-1].append(p)
        return (max if n.text == "max" else min)(_sum(tuple(g), values) for g in groups)
    x = evaluate(argument, values)
    y = math.tan(x) - x if n.text == "inv" else {
        "sin": math.sin, "cos": math.cos, "tan": math.tan, "arcsin": math.asin, "arccos": math.acos,
        "arctan": math.atan, "ln": math.log}[n.text](x)
    return y ** evaluate(power, values) if power else y


def _sum(parts: tuple[Node | None, ...], values: Values) -> float:
    total, product, sign, divide = 0.0, None, 1.0, False
    for p in parts:
        assert p
        if p.kind == "sign" and p.text in "+−":
            if product is not None:
                total += sign * product
                product, sign = None, 1.0
            sign *= -1 if p.text == "−" else 1
        elif p.kind == "sign" and p.text in "·/":
            divide = p.text == "/"
        elif p.kind == "sign" and p.text in "\u2003\u2009\u2005":
            continue
        else:
            v = evaluate(p, values)
            product = v if product is None else product / v if divide else product * v
            divide = False
    return total + sign * (product if product is not None else 0.0)


# --- writing -------------------------------------------------------------------------------------

M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_FONT = '<w:rPr><w:rFonts w:ascii="Cambria Math" w:hAnsi="Cambria Math"/></w:rPr>'


def _run(text: str, upright: bool = False) -> str:
    style = '<m:rPr><m:sty m:val="p"/></m:rPr>' if upright else ""
    return f'<m:r>{style}{_FONT}<m:t xml:space="preserve">{escape(text)}</m:t></m:r>'


def _xml(n: Node | None, upright: bool = False) -> str:
    if n is None:
        return ""
    if n.kind == "row":
        return "".join(_xml(p, upright) for p in n.parts)
    if n.kind in ("num", "text"):
        return _run(n.text, True)
    if n.kind == "sign":
        return _run(n.text, True)
    if n.kind == "id":
        return _run(n.text, upright)
    if n.kind == "frac":
        return f"<m:f><m:num>{_xml(n.parts[0])}</m:num><m:den>{_xml(n.parts[1])}</m:den></m:f>"
    if n.kind == "sqrt":
        hide = "" if n.parts[1] else '<m:radPr><m:degHide m:val="1"/></m:radPr>'
        return f"<m:rad>{hide}<m:deg>{_xml(n.parts[1])}</m:deg><m:e>{_xml(n.parts[0])}</m:e></m:rad>"
    if n.kind == "paren":
        a, b = n.text
        ends = f'<m:dPr><m:begChr m:val="{escape(a)}"/><m:endChr m:val="{escape(b)}"/></m:dPr>'
        return f"<m:d>{ends}<m:e>{_xml(n.parts[0])}</m:e></m:d>"
    if n.kind == "script":
        base, sub, sup = n.parts
        words = sub is not None and sub.kind == "row"
        e, low, high = f"<m:e>{_xml(base)}</m:e>", f"<m:sub>{_xml(sub, words)}</m:sub>", f"<m:sup>{_xml(sup)}</m:sup>"
        if sub and sup:
            return f"<m:sSubSup>{e}{low}{high}</m:sSubSup>"
        return f"<m:sSub>{e}{low}</m:sSub>" if sub else f"<m:sSup>{e}{high}</m:sSup>"
    if n.kind == "fn":
        argument, sup, sub = n.parts
        name = _run(n.text, True)
        if sup:
            name = f"<m:sSup><m:e>{name}</m:e><m:sup>{_xml(sup)}</m:sup></m:sSup>"
        elif sub:
            name = f"<m:sSub><m:e>{name}</m:e><m:sub>{_xml(sub)}</m:sub></m:sSub>"
        return f"<m:func><m:fName>{name}</m:fName><m:e>{_xml(argument)}</m:e></m:func>"
    raise ValueError(n.kind)


def equation(*nodes: Node | str) -> str:
    """<m:oMath> of the parts, one after the other."""
    body = "".join(_xml(parse(n) if isinstance(n, str) else n) for n in nodes)
    return f'<m:oMath xmlns:m="{M}" xmlns:w="{W}">{body}</m:oMath>'


def _ml(n: Node | None, upright: bool = False) -> str:
    if n is None:
        return "<mrow></mrow>"
    if n.kind == "row":
        return f"<mrow>{''.join(_ml(p, upright) for p in n.parts)}</mrow>"
    if n.kind == "num":
        return f"<mn>{escape(n.text)}</mn>"
    if n.kind == "text":
        return f"<mtext>{escape(n.text)}</mtext>"
    if n.kind == "sign":
        if n.text in SPACES:
            return f'<mspace width="{SPACES[n.text]}em"></mspace>'
        return f"<mo>{escape(n.text)}</mo>"
    if n.kind == "id":
        return f"<mi{' mathvariant="normal"' if upright else ''}>{escape(n.text)}</mi>"
    if n.kind == "frac":
        return f"<mfrac>{_ml(n.parts[0])}{_ml(n.parts[1])}</mfrac>"
    if n.kind == "sqrt":
        inside, degree = n.parts
        return f"<mroot>{_ml(inside)}{_ml(degree)}</mroot>" if degree else f"<msqrt>{_ml(inside)}</msqrt>"
    if n.kind == "paren":
        a, b = (escape(c) for c in n.text)
        return f'<mrow><mo fence="true">{a}</mo>{_ml(n.parts[0])}<mo fence="true">{b}</mo></mrow>'
    if n.kind == "script":
        base, sub, sup = n.parts
        low = _ml(sub, sub is not None and sub.kind == "row")
        if sub and sup:
            return f"<msubsup>{_ml(base)}{low}{_ml(sup)}</msubsup>"
        return f"<msub>{_ml(base)}{low}</msub>" if sub else f"<msup>{_ml(base)}{_ml(sup)}</msup>"
    if n.kind == "fn":
        argument, sup, sub = n.parts
        name = f"<mi>{n.text}</mi>"
        if sup:
            name = f"<msup>{name}{_ml(sup)}</msup>"
        elif sub:
            name = f"<msub>{name}{_ml(sub, sub.kind == 'row')}</msub>"
        return f'<mrow>{name}<mspace width="0.17em"></mspace>{_ml(argument)}</mrow>'
    raise ValueError(n.kind)


def mathml(*nodes: Node | str) -> str:
    """The same for a web page."""
    body = "".join(_ml(parse(n) if isinstance(n, str) else n) for n in nodes)
    return f'<math display="block" class="eq">{body}</math>'

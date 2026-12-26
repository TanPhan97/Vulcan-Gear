"""Every chapter in both languages, its numbers, drawings, links and examples."""

import re
import typing
import zipfile

import pytest
from docx import Document
from fastapi.testclient import TestClient

from vulcan_gear import handbook
from vulcan_gear.app import app
from vulcan_gear.design import design
from vulcan_gear.drawing import to_svg
from vulcan_gear.figures import FIGURES, figure
from vulcan_gear.model import Kind, Project
from vulcan_gear.report import Formula, Head, Link, Para, Picture, Table, numeric, pieces

client = TestClient(app)
KEYS = [c.key for c in handbook.CHAPTERS]
VIETNAMESE = re.compile("[ăâđêôơưàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ]", re.I)


@pytest.mark.parametrize("key", KEYS)
def test_chapter(key):
    books = {lang: handbook.chapter(key, lang) for lang in ("en", "vi")}
    for lang, r in books.items():
        assert not r.mismatches, (lang, r.mismatches)
        assert not [b.text for b in r.blocks if isinstance(b, Para) and b.style == "bad"]
        numbers = [b.number for b in r.blocks if isinstance(b, Formula) and b.number]
        assert len(numbers) == len(set(numbers))
        assert isinstance(r.blocks[0], Head) and r.blocks[0].level == 1
    en, vi = books["en"], books["vi"]
    assert [type(b) for b in en.blocks] == [type(b) for b in vi.blocks]
    for b in en.blocks:
        if isinstance(b, Head | Para) and key != "terms":
            assert not VIETNAMESE.search(b.text), b.text
    for b in vi.blocks:
        if isinstance(b, Para) and len(b.text) > 60:
            assert VIETNAMESE.search(b.text), b.text
    c = next(c for c in handbook.CHAPTERS if c.key == key)
    if c.sources:  # the last table names them
        table = [b for b in en.blocks if isinstance(b, Table)][-1]
        assert all(isinstance(row[0], Link) and row[0].url.startswith("https://") for row in table.rows)


def test_every_kind_has_a_chapter_with_an_example_and_a_drawing():
    kinds = [k for c in handbook.CHAPTERS for k in c.kinds]
    assert sorted(kinds) == sorted(typing.get_args(Kind))
    for c in handbook.CHAPTERS:
        if c.kinds:
            assert handbook.SAMPLES[c.key].kind == c.kinds[0]
            assert any(isinstance(b, Picture) for b in handbook.chapter(c.key, "en").blocks)
    assert set(handbook.SAMPLES) <= set(KEYS)


@pytest.mark.parametrize("key", handbook.SAMPLES)
def test_example_has_no_problems(key):
    d = design(handbook.SAMPLES[key])
    assert not d.issues
    a, b = handbook.example(key, "en"), handbook.example(key, "vi")
    assert a.id != b.id and a.name != b.name and a.kind == b.kind


@pytest.mark.parametrize("name", FIGURES)
def test_figure(name):
    for lang in ("en", "vi"):
        svg = to_svg(figure(name, lang))
        assert svg.startswith("<svg ") and "nan" not in svg
    assert svg != to_svg(figure(name, "en")) or not VIETNAMESE.search(svg)


def test_sources():
    used = {k for c in handbook.CHAPTERS for k in c.sources}
    assert used == set(handbook.SOURCES)
    assert all(re.fullmatch(r"https://www\.iso\.org/standard/\d+\.html", s.url) or "dinmedia" in s.url
               for s in handbook.SOURCES.values())


def test_api():
    chapters = client.get("/api/handbook?lang=vi").json()
    assert [c["key"] for c in chapters] == KEYS and chapters[0]["title"].startswith("1. ")
    html = client.get("/api/handbook/worm?lang=vi").json()["html"]
    assert "<h2>9. " in html and 'rel="noreferrer"' in html and "<sub>1</sub>" in html
    assert client.get("/api/handbook/nothing").status_code == 404
    assert client.get("/api/handbook/worm?lang=xx").status_code == 422
    assert client.get("/api/handbook/terms/example").status_code == 404
    assert Project.model_validate(client.get("/api/handbook/worm/example?lang=vi").json()).kind == "worm"


@pytest.mark.parametrize("lang", ["en", "vi"])
def test_word_file(lang, tmp_path):
    path = tmp_path / "book.docx"
    r = client.post("/api/export", json={"project": Project().model_dump(), "path": str(path), "lang": lang,
                                         "handbook": True}).json()
    assert r["path"] == str(path)
    doc = Document(str(path))
    heads = [p.text for p in doc.paragraphs if p.style.name == "Heading 1"]
    assert len(heads) == len(KEYS)
    with zipfile.ZipFile(path) as z:
        body = z.read("word/document.xml").decode()
        assert body.count("<w:hyperlink ") > 60 and body.count("<m:oMath>") > 300
        assert len([n for n in z.namelist() if n.startswith("word/media/")]) > 40


def test_symbols_in_sentences():
    low = lambda s: [t for t, down in pieces(s) if down]  # noqa: E731
    assert low("tip diameter da1, x2 = 0.3 and εα") == ["a1", "2", "α"]
    assert low("σHlim, SF, KHβ, MdK, ρfP") == ["Hlim", "F", "Hβ", "dK", "fP"]
    assert not low("ISO 1328-1, T2.5, 08B, data, 3D, m/s, HTD 5M")
    assert "".join(t for t, _ in pieces("x = -0.5, ISO 1328-1")) == "x = −0.5, ISO 1328-1"
    assert numeric([["a", "1 – 8"], ["b", "–"]], 1) \
        and not numeric([["a", "20°"], ["b", "from 8 to 12"], ["c", "x"]], 1)

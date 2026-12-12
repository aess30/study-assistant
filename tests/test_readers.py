from datetime import datetime
from pathlib import Path

import pytest

from study_assistant.ingest import ingest
from study_assistant.readers import plural, read_file
from study_assistant.readers.ics import classify, parse_when, unescape, unfold

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "sample_data"
BROKEN = ROOT / "tests" / "data"


def test_pdf_one_chunk_per_page():
    r = read_file(SAMPLE / "session05_methods_sampling.pdf", "D5")
    assert r.ok and [c.id for c in r.chunks] == ["D5-p1", "D5-p2"]
    assert r.chunks[1].location == "page 2" and "385 people" in r.chunks[1].text
    assert r.summary.startswith("2 pages")


def test_docx_one_chunk_per_heading():
    r = read_file(SAMPLE / "session03_objectives_hypotheses.docx", "D3")
    assert r.ok and len(r.chunks) == 4
    hyp = next(c for c in r.chunks if "Hypotheses" in c.location)
    assert hyp.id == "D3-h4" and "testable answer" in hyp.text


def test_pptx_one_chunk_per_slide_with_notes(tmp_path):
    r = read_file(SAMPLE / "session04_variables_indicators.pptx", "D4")
    assert [c.id for c in r.chunks] == ["D4-s1", "D4-s2", "D4-s3", "D4-s4"]
    assert "minutes late per order" in r.chunks[2].text

    from pptx import Presentation
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[5])
    s.shapes.title.text = "Title only"
    s.notes_slide.notes_text_frame.text = "Say this out loud"
    prs.save(tmp_path / "n.pptx")
    r = read_file(tmp_path / "n.pptx", "D9")
    assert "Notes: Say this out loud" in r.chunks[0].text


def test_markdown_sections_and_spanish():
    r = read_file(SAMPLE / "session02_arbol_de_problemas.md", "D2")
    assert r.ok and [c.id for c in r.chunks] == ["D2-h1", "D2-h2", "D2-h3", "D2-h4"]
    assert r.chunks[0].location == 'section "2.1 Qué es"' and "árbol" in r.chunks[0].text


def test_text_without_headings_and_cp1252(tmp_path):
    f = tmp_path / "notes.txt"
    f.write_bytes("Árbol de problemas: causas y efectos.".encode("cp1252"))
    r = read_file(f, "D1")
    assert r.ok and r.chunks[0].id == "D1-h1" and r.chunks[0].location == "start"
    assert r.chunks[0].text.startswith("Árbol")


def test_ids_are_stable():
    a = [c.id for c in ingest(SAMPLE).chunks]
    b = [c.id for c in ingest(SAMPLE).chunks]
    assert a == b and len(a) == len(set(a))


def test_calendar_events():
    r = read_file(SAMPLE / "calendar.ics", "D1", "rw-101")
    assert r.ok and len(r.events) == 8
    kinds = {e.title: e.kind for e in r.events}
    assert kinds["Partial exam"] == "exam"
    assert kinds["Oral presentation of the research topic"] == "presentation"
    assert kinds["Survey draft closes"] == "delivery"
    first = r.events[0]
    assert first.due == datetime(2026, 9, 14, 23, 59) and first.opens == datetime(2026, 9, 7, 8, 0)
    assert first.course_id == "rw-101" and first.id == "rw101-e1"


@pytest.mark.parametrize("title,moodle,kind", [
    ("Examen parcial", "course", "exam"),
    ("NOTA 1 - Práctica calificada", "course", "exam"),
    ("Exposición grupal", "course", "presentation"),
    ("Cuadro diagnóstico (cierre)", "", "delivery"),
    ("Informe final", "due", "delivery"),
    ("Clase 4", "course", "class"),
    ("Feriado", "", "other"),
])
def test_classify(title, moodle, kind):
    assert classify(title, moodle) == kind


def test_ics_time_rules():
    assert parse_when("20261019T150000Z", {}) == datetime(2026, 10, 19, 10, 0)   # UTC → Peru (UTC-5)
    assert parse_when("20261019", {"VALUE": "DATE"}) == datetime(2026, 10, 19, 23, 59)
    with pytest.raises(ValueError):
        parse_when("2026-13-45", {})


def test_ics_unfold_and_unescape():
    assert unfold("SUMMARY:Long\r\n  title\r\nUID:1") == ["SUMMARY:Long title", "UID:1"]
    assert unescape(r"a\, b\; c\nd\\e") == "a, b; c\nd\\e"


def test_plural():
    assert plural(1, "delivery") == "1 delivery"
    assert plural(2, "delivery") == "2 deliveries" and plural(3, "day") == "3 days"


# ---- broken files: clear message, never a crash ----

@pytest.mark.parametrize("name,words", [
    ("empty.pdf", "empty"),
    ("not_really.pdf", "not a real PDF"),
    ("broken.docx", "not a valid Word file"),
    ("notes.exe", "not supported"),
])
def test_broken_files_give_clear_errors(name, words):
    r = read_file(BROKEN / name, "D1")
    assert not r.ok and words in r.error and r.chunks == [] and r.events == []


def test_bad_date_skips_one_event():
    r = read_file(BROKEN / "bad_date.ics", "D1")
    assert r.ok and len(r.events) == 1
    assert "Skipped \"Problem tree closes\"" in r.warnings[0] and "not valid" in r.warnings[0]


@pytest.mark.parametrize("name,data,words", [
    ("cut.pptx", b"PK\x03\x04 cut", "not a valid PowerPoint"),
    ("zip.docx", None, "damaged"),
    ("damaged.pdf", b"%PDF-1.4\n garbage", "damaged"),
    ("binary.txt", b"\x00\x01\x02text", "not a text file"),
    ("cal.ics", b"hello", "not a calendar file"),
    ("none.ics", b"BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n", "no events"),
    ("blank.md", b"   \n\n", "No text found"),
])
def test_more_bad_files(tmp_path, name, data, words):
    f = tmp_path / name
    if data is None:                                   # a real zip that is not a Word file
        import zipfile
        with zipfile.ZipFile(f, "w") as z:
            z.writestr("hello.txt", "hi")
    else:
        f.write_bytes(data)
    r = read_file(f, "D1")
    assert not r.ok and words in r.error


def test_scanned_pdf_has_no_text(tmp_path):
    import make_sample_data as gen
    f = tmp_path / "scan.pdf"
    f.write_bytes(gen._pdf([[]]))                      # one page, no text
    r = read_file(f, "D1")
    assert not r.ok and "scanned PDF" in r.error


def test_ingest_folder(capsys):
    from study_assistant.cli import main
    assert main(["ingest", str(SAMPLE)]) == 0
    out = capsys.readouterr().out
    assert "RW-101" in out and "8 of 8 files read" in out and "8 calendar events" in out
    assert main(["ingest", str(BROKEN)]) == 1
    out = capsys.readouterr().out
    assert "3 with errors" in out and "notes.exe" in out
    assert main(["ingest", "no/such/folder"]) == 2

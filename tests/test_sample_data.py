import hashlib
import re

import make_sample_data as gen


def _digest(folder):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.iterdir())}


def test_sample_is_complete(tmp_path):
    names = {p.name for p in gen.build_sample(tmp_path)}
    kinds = [n.rsplit(".", 1)[1] for n in names if n.startswith("session")]
    assert sorted(kinds) == ["docx", "md", "md", "md", "pdf", "pptx"]
    assert {"syllabus.md", "calendar.ics", "course.json"} <= names


def test_sample_is_repeatable(tmp_path):
    gen.build_sample(tmp_path / "a")
    gen.build_sample(tmp_path / "b")
    assert _digest(tmp_path / "a") == _digest(tmp_path / "b")


def test_weights_add_up_to_100(tmp_path):
    gen.build_sample(tmp_path)
    text = (tmp_path / "syllabus.md").read_text()
    weights = [int(w) for w in re.findall(r"^\| E\d \| [^|]+ \| (\d+)% \|", text, re.M)]
    assert len(weights) == 8 and sum(weights) == 100


def test_calendar_has_8_events(tmp_path):
    gen.build_sample(tmp_path)
    raw = (tmp_path / "calendar.ics").read_bytes()
    ics = raw.decode()
    assert ics.count("BEGIN:VEVENT") == 8 == ics.count("END:VEVENT")
    assert b"\r\n" in raw                      # Moodle uses CRLF line ends


def test_office_files_open(tmp_path):
    from docx import Document
    from pptx import Presentation
    from pypdf import PdfReader

    gen.build_sample(tmp_path)
    assert "general objective" in "\n".join(
        p.text for p in Document(tmp_path / "session03_objectives_hypotheses.docx").paragraphs)
    assert len(Presentation(tmp_path / "session04_variables_indicators.pptx").slides) == 4
    pdf = PdfReader(tmp_path / "session05_methods_sampling.pdf")
    assert len(pdf.pages) == 2 and "385 people" in pdf.pages[1].extract_text()


def test_no_real_data(tmp_path):
    gen.build_sample(tmp_path)
    blob = " ".join(p.read_bytes().decode("latin-1") for p in tmp_path.iterdir()).lower()
    for word in ("univirtual", "uni.pe", "ge004x", "http://", "https://"):
        assert word not in blob


def test_broken_files(tmp_path):
    names = {p.name for p in gen.build_broken(tmp_path)}
    assert {"empty.pdf", "not_really.pdf", "broken.docx", "bad_date.ics", "notes.exe"} == names
    assert (tmp_path / "empty.pdf").stat().st_size == 0

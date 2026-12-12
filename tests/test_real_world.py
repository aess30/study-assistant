"""Problems found with real files (reproduced here with invented data) and break-it-on-purpose cases."""
import io
import unicodedata
from pathlib import Path

import pytest

from study_assistant import server
from study_assistant.config import settings
from study_assistant.ingest import ingest
from study_assistant.readers import read_file
from study_assistant.server import create_app, safe_name

LOCAL = {"REMOTE_ADDR": "127.0.0.1"}
EMPTY_MOODLE = ("BEGIN:VCALENDAR\r\nMETHOD:PUBLISH\r\nPRODID:-//Example//Moodle//EN\r\n"
                "VERSION:2.0\r\nEND:VCALENDAR\r\n")
ONE_EVENT = ("BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:1@x\r\nSUMMARY:Examen parcial\r\n"
             "DTSTART:20261019T150000Z\r\nCATEGORIES:AB123X\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")


# ---- found with real files ----

def test_empty_moodle_export_explains_how_to_export(tmp_path):
    f = tmp_path / "icalexport.ics"
    f.write_text(EMPTY_MOODLE)
    r = read_file(f, "D1")
    assert not r.ok and "no events" in r.error and "Custom range" in r.error


def test_readme_is_not_course_material(tmp_path):
    (tmp_path / "README.md").write_text("Put your files here.")
    (tmp_path / "notes.md").write_text("# Tema\n\nTexto del curso.")
    assert [r.file_name for r in ingest(tmp_path).results] == ["notes.md"]


def test_course_name_comes_from_calendar(tmp_path):
    (tmp_path / "icalexport.ics").write_text(ONE_EVENT)
    lib = ingest(tmp_path)
    assert lib.course.code == "AB123X" and lib.events[0].course_id == "ab123x"


def test_course_name_without_calendar(tmp_path):
    (tmp_path / "notes.md").write_text("# A\n\ntext")
    assert ingest(tmp_path).course.name == "My course"


# ---- break it on purpose ----

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDY_HOME", str(tmp_path))
    monkeypatch.setenv("MAX_UPLOAD_MB", "1")
    monkeypatch.setattr(server, "make_client", lambda: None)
    s = settings()
    s.default = tmp_path / "no_default"         # start empty, like a new user with no course shipped
    s.sample = Path(__file__).resolve().parent.parent / "sample_data"
    app = create_app(s)
    return app.test_client(), s


MINE = "/api/courses/MY-1"


def up(c, name, data):
    c.post("/api/courses", json={"code": "MY-1", "name": "Mine"}, environ_base=LOCAL)
    return c.post(f"{MINE}/upload", data={"file": (io.BytesIO(data), name)},
                  content_type="multipart/form-data", environ_base=LOCAL)


def test_huge_upload_is_refused_and_not_saved(client):
    c, s = client
    r = up(c, "huge.pdf", b"%PDF-1.4\n" + b"0" * (3 * 1024 * 1024))
    assert r.status_code == 413 and "larger than 1 MB" in r.get_json()["error"]
    assert [p.name for p in (s.uploads / "MY-1").iterdir()] == ["course.json"]


@pytest.mark.parametrize("name", ["photo.jpg", "slides.ppt", "old.doc", "archive.zip", "script.js", "noext"])
def test_wrong_types(client, name):
    c, _ = client
    r = up(c, name, b"data")
    assert r.status_code in (400, 415) and r.get_json()["error"]


def test_empty_ics_upload_is_refused(client):
    c, s = client
    r = up(c, "icalexport.ics", EMPTY_MOODLE.encode())
    assert r.status_code == 422 and "Custom range" in r.get_json()["error"]
    assert not (s.uploads / "MY-1" / "icalexport.ics").exists()


@pytest.mark.parametrize("raw,expected", [
    ("Sesión 1 – Introducción.md", "Sesión 1 _ Introducción.md"),
    (unicodedata.normalize("NFD", "Árbol.md"), "Árbol.md"),        # macOS sends decomposed accents
    ("😀 notes.md", "_ notes.md"),
    ("a" * 300 + ".md", "a" * 100 + ".md"),
    ("   .md", ""),
    ("..", ""),
    ("con:colon?.txt", "con_colon_.txt"),
])
def test_odd_names(raw, expected):
    assert safe_name(raw) == expected


def test_odd_name_upload_round_trip(client):
    c, s = client
    name = unicodedata.normalize("NFD", "Sesión 2 (árbol).md")
    d = up(c, name, "# Árbol\n\nCausas y efectos.".encode()).get_json()
    assert d["ok"] and d["name"] == "Sesión 2 (árbol).md"
    assert c.delete(f"{MINE}/files/{d['name']}", environ_base=LOCAL).get_json()["ok"]


def test_long_and_strange_questions(client):
    c, _ = client
    for q in ["árbol " * 5000, "<script>alert(1)</script>", "¿¿¿???", "", "a", "\x00\x01"]:
        r = c.post("/api/courses/RW-101/ask", json={"question": q}, environ_base=LOCAL)
        assert r.status_code == 200 and isinstance(r.get_json()["answer"], str)
    r = c.post("/api/courses/RW-101/ask", data="not json", content_type="text/plain", environ_base=LOCAL)
    assert r.status_code == 200 and r.get_json()["answer"] == "Please type a question."


def test_bad_grade_bodies(client):
    c, _ = client
    for body in ([1, 2], {"scores": "E1"}, {"scores": {"E1": [16]}}, {"weights": {"E1": None}}, {"target": "x"}):
        r = c.post("/api/courses/RW-101/grades", json=body, environ_base=LOCAL)
        assert r.status_code == 400 and r.get_json()["error"]

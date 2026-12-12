import io
import json
from datetime import date
from pathlib import Path

import pytest

from study_assistant import assistant, server
from study_assistant.config import settings
from study_assistant.server import create_app, heat_map, safe_name

ROOT = Path(__file__).resolve().parent.parent
LOCAL = {"REMOTE_ADDR": "127.0.0.1"}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDY_HOME", str(tmp_path))
    monkeypatch.setenv("MAX_UPLOAD_MB", "1")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(server, "make_client", lambda: None)
    s = settings()
    s.sample = ROOT / "sample_data"
    s.default = tmp_path / "default_course"      # empty: tests use the sample course
    app = create_app(s)
    app.testing = True
    return app.test_client(), s


SAMPLE = "/api/courses/RW-101"
MINE = "/api/courses/MY-1"


def up(client, name, data, **kw):
    """Upload into the user's own course MY-1 (made on first use; the sample course is read-only)."""
    client.post("/api/courses", json={"code": "MY-1", "name": "My course"}, environ_base=LOCAL)
    return client.post(f"{MINE}/upload", data={"file": (io.BytesIO(data), name)},
                       content_type="multipart/form-data", environ_base=LOCAL, **kw)


def test_page_and_security_headers(env):
    c, _ = env
    r = c.get("/", environ_base=LOCAL)
    assert r.status_code == 200 and b"/static/app.js" in r.data
    assert "script-src 'self'" in r.headers["Content-Security-Policy"]
    assert c.get("/static/app.css", environ_base=LOCAL).status_code == 200


def test_only_local(env):
    c, _ = env
    assert c.get(f"{SAMPLE}/state", environ_base={"REMOTE_ADDR": "192.168.1.20"}).status_code == 403
    assert c.get(f"{SAMPLE}/state", environ_base=LOCAL, headers={"Host": "evil.example"}).status_code == 403
    r = c.post(f"{SAMPLE}/ask", json={"question": "x"}, environ_base=LOCAL, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


def test_state_sample(env):
    c, _ = env
    d = c.get(f"{SAMPLE}/state", environ_base=LOCAL).get_json()
    assert d["sample"] and d["course"]["code"] == "RW-101" and d["today"] == "2026-10-12"
    assert len(d["files"]) == 8 and len(d["events"]) == 8 and not d["editable"]
    assert d["events"][2]["title"] == "Partial exam" and d["events"][2]["days_left"] == 7
    assert d["grades"]["standing"]["status"] in ("at risk", "on track")
    assert sum(w["count"] for w in d["heat"]) == 8 and sum(w["current"] for w in d["heat"]) == 1


def test_upload_good_file_goes_to_its_course(env):
    c, s = env
    r = up(c, "Notas sesión 1.md", "# Tema\n\nEl árbol de problemas tiene causas.".encode())
    d = r.get_json()
    assert r.status_code == 200 and d["ok"] and d["name"] == "Notas sesión 1.md" and "1 section" in d["summary"]
    assert (s.uploads / "MY-1" / "Notas sesión 1.md").is_file()
    st = c.get(f"{MINE}/state", environ_base=LOCAL).get_json()
    assert not st["sample"] and st["editable"] and [f["name"] for f in st["files"]] == ["Notas sesión 1.md"]
    r = c.post(f"{SAMPLE}/upload", data={"file": (io.BytesIO(b"# A\n\nx"), "a.md")},
               content_type="multipart/form-data", environ_base=LOCAL)
    assert r.status_code == 404                                # sample course is gone once you have your own
    assert up(c, "Notas sesión 1.md", b"# New\n\ntext").get_json()["replaced"]


def test_upload_bad_files(env):
    c, s = env
    r = up(c, "virus.exe", b"MZ")
    assert r.status_code == 415 and "not supported" in r.get_json()["error"]
    r = up(c, "fake.pdf", b"MZ\x90 not a pdf")
    assert r.status_code == 422 and "not a real PDF" in r.get_json()["error"]
    r = up(c, "empty.txt", b"")
    assert r.status_code == 422 and "empty" in r.get_json()["error"]
    assert [p.name for p in (s.uploads / "MY-1").iterdir()] == ["course.json"]


def test_upload_too_big(env):
    c, s = env
    r = up(c, "big.txt", b"a " * (600 * 1024))           # 1.2 MB > 1 MB limit
    assert r.status_code == 413 and "larger than 1 MB" in r.get_json()["error"]
    assert not (s.uploads / "MY-1" / "big.txt").exists()


def test_upload_safe_names(env):
    c, s = env
    r = up(c, "../../etc/evil.md", b"# Hi\n\ntext")
    assert r.get_json()["name"] == "evil.md" and (s.uploads / "MY-1" / "evil.md").is_file()
    assert up(c, ".md", b"x").status_code == 400
    assert safe_name("C:\\Users\\me\\Árbol <b>1.PDF") == "Árbol _b_1.pdf"     # no folders, no tags
    assert safe_name("notes/</b>.md") == "b_.md"                                 # "/" always ends a folder name
    assert safe_name("..hidden.txt") == "hidden.txt" and safe_name("noext") == ""


def test_remove(env):
    c, s = env
    assert c.delete(f"{SAMPLE}/files/syllabus.md", environ_base=LOCAL).status_code == 403    # sample is read-only
    up(c, "a.md", b"# A\n\ntext")
    assert c.delete(f"{MINE}/files/a.md", environ_base=LOCAL).get_json()["ok"]
    assert not (s.uploads / "MY-1" / "a.md").exists()
    up(c, "b.md", b"# B\n\ntext")
    assert c.delete(f"{MINE}/files/missing.md", environ_base=LOCAL).status_code == 404
    assert c.delete(f"{MINE}/files/..%2Fb.md", environ_base=LOCAL).status_code in (400, 404)


def test_ask_and_passage(env):
    c, _ = env
    d = c.post(f"{SAMPLE}/ask", json={"question": "How do I cite a book?"}, environ_base=LOCAL).get_json()
    assert d["mode"] == "keyword" and d["sources"] and "Claude key" in d["message"]
    src = d["sources"][0]
    assert src["file"] == "session06_citing_sources.md"
    p = c.get(f"{SAMPLE}/passage/{src['id']}", environ_base=LOCAL).get_json()
    assert "APA" in p["text"] or "cite" in p["text"].lower()
    assert c.get(f"{SAMPLE}/passage/D99-x", environ_base=LOCAL).status_code == 404
    d = c.post(f"{SAMPLE}/ask", json={"question": "best pizza in town"}, environ_base=LOCAL).get_json()
    assert d["answer"] == "Not in your course material." and not d["found"]


def test_ask_with_fake_claude(env, monkeypatch):
    c, _ = env
    from tests.test_ask import FakeClient
    fake = FakeClient({"answer": "Use (Author, year).", "sources": [], "found": True})
    monkeypatch.setattr(server, "make_client", lambda: fake)
    d = c.post(f"{SAMPLE}/ask", json={"question": "How do I cite a book?"}, environ_base=LOCAL).get_json()
    assert d["mode"] == "claude" and d["answer"] == "Use (Author, year)."


def test_prep(env, monkeypatch):
    c, _ = env
    d = c.get(f"{SAMPLE}/prep", environ_base=LOCAL).get_json()
    assert d["exam"]["name"] == "Partial exam" and d["exam"]["days_left"] == 7 and len(d["topics"]) == 6
    d = c.post(f"{SAMPLE}/prep/quiz", environ_base=LOCAL).get_json()
    assert d["mode"] == "no-key" and d["quiz"] == []
    ids = [p["id"] for p in c.get(f"{SAMPLE}/prep", environ_base=LOCAL).get_json()["passages"]][:5]
    from tests.test_syllabus_prep import FakeClient, _quiz
    monkeypatch.setattr(server, "make_client", lambda: FakeClient(_quiz(ids)))
    d = c.post(f"{SAMPLE}/prep/quiz", environ_base=LOCAL).get_json()
    assert d["mode"] == "claude" and len(d["quiz"]) == 5 and d["quiz"][0]["source"] in ids


def test_grades(env):
    c, s = env
    d = c.post(f"{SAMPLE}/grades", json={"scores": {"E1": 16, "E2": "12"}}, environ_base=LOCAL).get_json()
    assert d["ok"] and d["standing"]["needed"] == 9.41 and d["total_weight"] == 100
    d = c.post(f"{SAMPLE}/grades", json={"weights": {"E8": 20}, "target": 12}, environ_base=LOCAL).get_json()
    assert d["total_weight"] == 110 and d["standing"]["target"] == 12
    saved = json.loads((s.data / "grades.json").read_text())["rw-101"]
    assert saved == {"grades": {"E1": 16.0, "E2": 12.0}, "weights": {"E8": 20.0}}
    d = c.post(f"{SAMPLE}/grades", json={"scores": {"E1": ""}}, environ_base=LOCAL).get_json()
    assert "E1" not in d["scores"]
    for bad in ({"scores": {"E1": 21}}, {"scores": {"E9": 10}}, {"weights": {"E1": 150}},
                {"scores": {"E1": "abc"}}, {"target": 0.0001 - 1}):
        r = c.post(f"{SAMPLE}/grades", json=bad, environ_base=LOCAL)
        assert r.status_code == 400 and r.get_json()["error"]


def test_heat_map_levels():
    from datetime import datetime

    from study_assistant.models import Event
    evs = [Event("a", "c", "Exam", "exam", datetime(2026, 10, 19, 10)),
           Event("b", "c", "Task", "delivery", datetime(2026, 10, 21, 23)),
           Event("d", "c", "Task", "delivery", datetime(2026, 11, 4, 23))]
    weeks = heat_map(evs, date(2026, 10, 20))
    assert [w["start"] for w in weeks] == ["2026-10-19", "2026-10-26", "2026-11-02"]
    assert [w["level"] for w in weeks] == [3, 0, 1] and [w["current"] for w in weeks] == [True, False, False]
    assert heat_map([], date.today()) == []


def test_no_innerhtml_in_front_end():
    js = (ROOT / "study_assistant" / "web" / "app.js").read_text()
    assert "innerHTML" not in js.replace("never innerHTML", "") and "eval(" not in js
    html = (ROOT / "study_assistant" / "web" / "index.html").read_text()
    assert "http://" not in html and "https://" not in html            # no CDN


def test_assistant_module_untouched():
    assert assistant.NOT_FOUND == "Not in your course material."


def test_front_end_details():
    js = (ROOT / "study_assistant" / "web" / "app.js").read_text()
    html = (ROOT / "study_assistant" / "web" / "index.html").read_text()
    assert "Exam prep" not in js and "#ask-bubble" in js     # no exam-prep tab; the Ask bubble replaces it
    assert html.count("data-title=") == 3                   # Home, Calendar, Grades


def test_default_course_seeds_my_courses(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDY_HOME", str(tmp_path))
    s = settings()
    s.sample = ROOT / "sample_data"
    s.default = tmp_path / "default_course"
    s.default.mkdir()
    (s.default / "notes.md").write_text("# Topic\nShipped course notes.", encoding="utf-8")
    (s.default / "course.json").write_text('{"code": "AB-1", "name": "Shipped"}', encoding="utf-8")
    c = create_app(s).test_client()
    d = c.get("/api/courses/AB-1/state", environ_base=LOCAL).get_json()
    assert d["sample"] is False and d["editable"] is True
    assert (s.uploads / "AB-1" / "notes.md").is_file()     # copied once into my_courses/AB-1/
    assert c.delete("/api/courses/AB-1", environ_base=LOCAL).get_json()["ok"]
    create_app(s)                                         # next start: not copied again after removal
    assert not (s.uploads / "AB-1").exists() and any((s.uploads / ".trash").iterdir())


def test_reviews_read_and_validated(tmp_path):
    (tmp_path / "evaluations.json").write_text(json.dumps({
        "_about": "x", "E1": {"summary": "S", "material": ["A", 3], "ask": "Q?"}, "E2": {"material": []}}),
        encoding="utf-8")
    assert server.reviews(tmp_path) == {"E1": {"summary": "S", "ask": "Q?", "material": ["A"]}}
    (tmp_path / "evaluations.json").write_text("{broken", encoding="utf-8")
    assert server.reviews(tmp_path) == {}


def test_shipped_course_has_a_review_per_evaluation():
    from study_assistant.course import load
    folder = ROOT / "default_course"
    c = load(folder, None)
    rv = server.reviews(folder)
    assert len(c.syllabus.evaluations) == 4
    assert all(e.id in rv and rv[e.id]["material"] and rv[e.id]["ask"] for e in c.syllabus.evaluations)
    assert "evaluations.json" not in {r.file_name for r in c.lib.results}


# ---- Part 1 and 2 of the redesign ----

def test_final_grade_counts_every_evaluation():
    from study_assistant.grades import standing
    from study_assistant.models import Evaluation
    evs = [Evaluation(f"E{i}", "c", f"N{i}", 25) for i in range(1, 5)]
    st = standing(evs, {"E1": 14, "E2": 15, "E3": 17})
    assert st.final == 11.5 and st.current == 15.33                  # 4 evaluations, not the 3 graded


def test_save_shows_up_everywhere(env):
    c, _ = env
    c.post(f"{SAMPLE}/grades", json={"scores": {"E1": 16}}, environ_base=LOCAL)
    st = c.get(f"{SAMPLE}/state", environ_base=LOCAL).get_json()
    home = c.get("/api/courses", environ_base=LOCAL).get_json()
    assert st["grades"]["scores"]["E1"] == 16
    assert home["courses"][0]["graded"] == 1 and home["courses"][0]["standing"]["final"] == 0.8
    assert home["overall"]["final"] == 0.8


def test_add_list_and_remove_courses(env):
    c, s = env
    assert c.get("/api/courses", environ_base=LOCAL).get_json()["courses"][0]["sample"]
    for bad in ({"code": "x", "name": "A"}, {"code": "AB CD", "name": "A"}, {"code": "AB", "name": ""}, [1]):
        assert c.post("/api/courses", json=bad, environ_base=LOCAL).status_code == 400
    assert c.post("/api/courses", json={"code": "ma-101", "name": "Maths"}, environ_base=LOCAL).status_code == 201
    assert c.post("/api/courses", json={"code": "MA-101", "name": "Again"}, environ_base=LOCAL).status_code == 409
    c.post("/api/courses", json={"code": "PH-2", "name": "Physics"}, environ_base=LOCAL)
    d = c.get("/api/courses", environ_base=LOCAL).get_json()
    assert [x["code"] for x in d["courses"]] == ["MA-101", "PH-2"]
    assert d["courses"][0]["color"] != d["courses"][1]["color"]
    assert c.delete("/api/courses/RW-101", environ_base=LOCAL).status_code == 404      # sample is gone now
    assert c.delete("/api/courses/MA-101", environ_base=LOCAL).get_json()["ok"]
    assert [x["code"] for x in c.get("/api/courses", environ_base=LOCAL).get_json()["courses"]] == ["PH-2"]
    assert (s.uploads / ".trash").is_dir() and c.get("/api/courses/MA-101/state", environ_base=LOCAL).status_code == 404


def test_overall_average_weighted_by_credits(env):
    c, s = env
    for code, credits, grade in (("AA-1", 4, 20), ("BB-1", 1, 0)):
        folder = s.uploads / code
        folder.mkdir(parents=True)
        (folder / "course.json").write_text(json.dumps({"code": code, "name": code, "credits": credits}))
        (folder / "syllabus.md").write_text(
            "# Syllabus\n\n| # | Evaluation | Weight |\n|---|---|---|\n| E1 | Exam | 100% |\n")
        c.post(f"/api/courses/{code}/grades", json={"scores": {"E1": grade}}, environ_base=LOCAL)
    d = c.get("/api/courses", environ_base=LOCAL).get_json()
    assert d["overall"] == {"final": 16.0, "courses": 2, "credits": 5.0}


def test_calendar_joins_all_courses(env):
    c, _ = env
    ev = c.get("/api/calendar", environ_base=LOCAL).get_json()["events"]
    assert len(ev) == 8 and {e["course"] for e in ev} == {"RW-101"} and ev == sorted(ev, key=lambda e: e["due"])


def test_old_loose_files_move_into_a_course(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDY_HOME", str(tmp_path))
    s = settings()
    s.default = tmp_path / "none"
    s.uploads.mkdir()
    (s.uploads / "README.md").write_text("keep me")
    (s.uploads / "notes.md").write_text("# A\n\ntext")
    (s.uploads / "course.json").write_text('{"code": "OLD-1", "name": "Old"}')
    d = create_app(s).test_client().get("/api/courses", environ_base=LOCAL).get_json()
    assert [x["code"] for x in d["courses"]] == ["OLD-1"]
    assert (s.uploads / "OLD-1" / "notes.md").is_file() and (s.uploads / "README.md").is_file()


def test_own_events_add_and_remove_but_course_events_stay(env):
    c, _ = env
    r = c.post("/api/events", json={"title": "Study group", "due": "2026-12-20T18:00", "kind": "class",
                                    "course": "RW-101"}, environ_base=LOCAL)
    assert r.status_code == 201
    eid = r.get_json()["event"]["id"]
    evs = c.get("/api/calendar", environ_base=LOCAL).get_json()["events"]
    mine = [e for e in evs if e["own"]]
    assert [e["title"] for e in mine] == ["Study group"] and mine[0]["course"] == "RW-101"
    course_ev = next(e for e in evs if not e["own"])
    assert c.delete(f"/api/events/{course_ev['id']}", environ_base=LOCAL).status_code in (403, 404)
    assert c.post("/api/events", json={"title": "", "due": "2026-12-20"}, environ_base=LOCAL).status_code == 400
    assert c.post("/api/events", json={"title": "x", "due": "tomorrow"}, environ_base=LOCAL).status_code == 400
    assert c.delete(f"/api/events/{eid}", environ_base=LOCAL).status_code == 200
    assert not [e for e in c.get("/api/calendar", environ_base=LOCAL).get_json()["events"] if e["own"]]


def test_fresh_install_ships_course_grades_and_reviews(tmp_path, monkeypatch):
    """What an evaluator sees after cloning: the shipped course with its grades, files and AI reviews."""
    monkeypatch.setenv("STUDY_HOME", str(tmp_path))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(server, "make_client", lambda: None)
    s = settings()
    s.default = ROOT / "default_course"
    c = create_app(s, today=date(2026, 12, 12)).test_client()
    home = c.get("/api/courses", environ_base=LOCAL).get_json()
    ge = next(x for x in home["courses"] if x["code"] == "GE004X")
    assert ge["standing"]["final"] == 11.5 and ge["graded"] == 3 and ge["files"] >= 3
    st = c.get("/api/courses/GE004X/state", environ_base=LOCAL).get_json()
    assert st["grades"]["scores"] == {"E1": 14.0, "E2": 15.0, "E3": 17.0}
    assert all(e["review"] for e in st["syllabus"]["evaluations"])
    assert not (s.uploads / "GE004X" / "grades.json").exists()

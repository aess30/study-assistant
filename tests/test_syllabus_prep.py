import json
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from study_assistant.course import load
from study_assistant.prep import NO_KEY, covered_weeks, next_exam, prepare
from study_assistant.syllabus import parse

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "sample_data"


class FakeClient:
    def __init__(self, reply=None, error=None):
        self.reply, self.error, self.calls = reply, error, []
        self.messages = self

    def create(self, **kw):
        self.calls.append(kw)
        if self.error:
            raise self.error
        text = self.reply if isinstance(self.reply, str) else json.dumps(self.reply)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)],
                               usage=SimpleNamespace(input_tokens=1200, output_tokens=400))


def course(today="2026-10-12"):
    return load(SAMPLE, date.fromisoformat(today))


# ---- syllabus ----

def test_sample_syllabus():
    syl = course().syllabus
    assert [e.id for e in syl.evaluations] == [f"E{i}" for i in range(1, 9)]
    assert syl.total_weight == 100 and syl.warnings == []
    assert len(syl.topics) == 16 and syl.covers == {"E3": (1, 6), "E7": (8, 14)}
    assert syl.events["E5"].kind == "presentation" and syl.events["E3"].kind == "exam"


def test_weights_warning_and_spanish_headers():
    text = """| Evaluación | Peso | Semana | Fecha |
|---|---|---|---|
| Práctica 1 | 20% | 4 | 21/09/2026 |
| Examen parcial | 30 | 8 | |
| Informe | | 12 | |

| Semana | Tema |
|---|---|
| 1 | Introducción |
"""
    syl = parse(text)
    assert [e.weight for e in syl.evaluations] == [20, 30, 0]
    assert syl.evaluations[0].when == date(2026, 9, 21)
    assert any("no weight" in w for w in syl.warnings)
    assert any("add up to 50%" in w for w in syl.warnings)
    assert syl.topics[0].title == "Introducción"


def test_no_table():
    assert "No evaluation table" in parse("Just some text.").warnings[0]


def test_calendar_date_wins_and_warns():
    from datetime import datetime

    from study_assistant.models import Event
    from study_assistant.syllabus import match_events
    syl = parse("| Evaluation | Weight | Date |\n|---|---|---|\n| Final exam | 100% | 2026-12-10 |\n")
    match_events(syl, [Event("x", "c", "Final exam", "exam", datetime(2026, 12, 14, 10))])
    assert syl.evaluations[0].when == date(2026, 12, 14) and "calendar date is used" in syl.warnings[0]


# ---- exam prep ----

def test_next_exam_and_weeks():
    c = course()
    exam = next_exam(c.syllabus, c.today)
    assert exam.name == "Partial exam" and covered_weeks(exam, c.syllabus) == (1, 6)
    later = course("2026-10-20")
    assert next_exam(later.syllabus, later.today).name == "Final exam"
    assert next_exam(course("2026-12-20").syllabus, date(2026, 12, 20)) is None


def test_weeks_fall_back_to_previous_exam():
    c = course()
    c.syllabus.covers.clear()
    final = c.syllabus.by_id("E7")
    assert covered_weeks(final, c.syllabus) == (8, 14)          # after the partial exam (week 7)


def test_no_key_lists_topics_and_skips_quiz():
    c = course()
    p = prepare(c.syllabus, c.lib, c.today, None)
    assert p.days_left == 7 and len(p.topics) == 6 and p.chunks
    assert p.quiz == [] and p.mode == "no-key" and p.message == NO_KEY
    files = {r.file_name for r in c.lib.results for ch in r.chunks if ch in p.chunks}
    assert files == {"session01_research_topic.md", "session02_arbol_de_problemas.md",
                     "session03_objectives_hypotheses.docx"}


def _quiz(ids):
    q = lambda src, n: {"question": f"Question {n}?", "options": ["a", "b", "c", "d"],  # noqa: E731
                        "answer": n % 4, "source": src}
    return {"questions": [q(s, n) for n, s in enumerate(ids)]}


def test_quiz_keeps_only_cited_questions():
    c = course()
    good = prepare(c.syllabus, c.lib, c.today, None).chunks
    ids = [good[0].id, good[1].id, "D99-p1", good[2].id, good[3].id, good[4].id]
    fake = FakeClient(_quiz(ids))
    p = prepare(c.syllabus, c.lib, c.today, fake, model="claude-haiku-5-5")
    assert p.mode == "claude" and len(p.quiz) == 5 and p.dropped == 1
    assert "Removed 1 question" in p.message and all(q.source != "D99-p1" for q in p.quiz)
    call = fake.calls[0]
    assert "English" in call["system"] and "Partial exam" in call["messages"][0]["content"]
    assert "D7-" not in call["messages"][0]["content"]          # nothing from later weeks


def test_quiz_rejects_malformed_questions():
    c = course()
    src = prepare(c.syllabus, c.lib, c.today, None).chunks[0].id
    bad = {"questions": [
        {"question": "No options", "answer": 0, "source": src},
        {"question": "Answer out of range", "options": ["a", "b"], "answer": 5, "source": src},
        {"question": "Same options", "options": ["a", "a"], "answer": 0, "source": src},
        {"question": "Fine", "options": ["a", "b", "c", "d"], "answer": "1", "source": src},
    ]}
    p = prepare(c.syllabus, c.lib, c.today, FakeClient(bad))
    assert [q.question for q in p.quiz] == ["Fine"] and p.dropped == 3
    assert "Only 1 of 5" in p.message


def test_quiz_bad_json_and_api_error():
    c = course()
    p = prepare(c.syllabus, c.lib, c.today, FakeClient("no json here"))
    assert p.mode == "error" and "not valid JSON" in p.message and p.topics
    p = prepare(c.syllabus, c.lib, c.today, FakeClient(error=TimeoutError()))
    assert p.mode == "error" and "too long" in p.message


def test_dry_run_never_calls():
    c = course()
    fake = FakeClient(_quiz([]))
    p = prepare(c.syllabus, c.lib, c.today, fake, dry_run=True)
    assert fake.calls == [] and p.mode == "dry-run" and p.tokens_in > 500


# ---- command line ----

def test_cli_grades_and_prep(tmp_path, monkeypatch, capsys):
    from study_assistant.cli import main
    monkeypatch.setenv("STUDY_HOME", str(tmp_path))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert main(["grades", "--set", "E1=16", "--set", "e2=12"]) == 0
    out = capsys.readouterr().out
    assert "needs" not in out and "9.41" in out and "ON TRACK" in out
    assert json.loads((tmp_path / "data" / "grades.json").read_text())["rw-101"]["grades"] == {"E1": 16, "E2": 12}
    assert main(["grades", "--set", "E9=10"]) == 2
    assert main(["grades", "--set", "E1=25"]) == 2
    assert main(["grades", "--target", "14"]) == 0 and "reach 14" in capsys.readouterr().out
    assert main(["prep"]) == 0
    out = capsys.readouterr().out
    assert "Next exam: Partial exam" in out and "in 7 days" in out and "Quiz skipped" in out
    assert main(["prep", "--today", "2026-12-20"]) == 0
    assert "No upcoming exam" in capsys.readouterr().out

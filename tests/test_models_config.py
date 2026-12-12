from datetime import datetime

import pytest

from study_assistant import config
from study_assistant.models import Evaluation, Event, Grade, QuizItem


def test_grade_range():
    Grade("E1", 0)
    Grade("E1", 20)
    with pytest.raises(ValueError):
        Grade("E1", 21)


def test_weight_and_event_type():
    with pytest.raises(ValueError):
        Evaluation("E1", "rw-101", "Exam", 120)
    with pytest.raises(ValueError):
        Event("x", "rw-101", "Party", "party", datetime(2026, 9, 1))


def test_quiz_answer_must_exist():
    QuizItem("Q?", ["a", "b"], 1, "D1-s1")
    with pytest.raises(ValueError):
        QuizItem("Q?", ["a", "b"], 2, "D1-s1")


def test_allowed_types():
    s = config.Settings
    assert s.allowed("Slides.PPTX") and s.allowed("cal.ics")
    assert not s.allowed("virus.exe") and not s.allowed("noext")


def test_env_loading(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDY_HOME", str(tmp_path))
    monkeypatch.delenv("STUDY_LLM_MODEL", raising=False)
    monkeypatch.delenv("MAX_UPLOAD_MB", raising=False)
    (tmp_path / ".env").write_text("ANTHROPIC_API_KEY=\nMAX_UPLOAD_MB=5  # small\n# comment\n")
    s = config.settings()
    assert s.max_upload_mb == 5 and s.max_upload_bytes == 5 * 1024 * 1024
    assert s.model == "claude-haiku-5-5"            # empty value falls back to default
    assert s.uploads == tmp_path / "my_courses"


def test_bad_limit_falls_back(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDY_HOME", str(tmp_path))
    monkeypatch.setenv("MAX_UPLOAD_MB", "lots")
    assert config.settings().max_upload_mb == config.MAX_UPLOAD_MB

"""Load one course folder: files, syllabus (matched to the calendar), and the date to use as "today"."""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from study_assistant.ingest import Library, ingest
from study_assistant.syllabus import Syllabus, is_syllabus, match_events, parse


@dataclass
class Loaded:
    folder: Path
    lib: Library
    syllabus: Syllabus
    today: date


def load(folder: Path, today: date | None = None) -> Loaded:
    lib = ingest(folder)
    syl = Syllabus()
    for r in lib.results:
        if r.ok and r.chunks and is_syllabus(r.file_name):
            syl = parse("\n".join(c.text for c in r.chunks), r.file_name)
            break
    else:
        syl.warnings.append("No syllabus found. Name the file with \"syllabus\" or \"silabo\" in it.")
    for e in syl.evaluations:
        e.course_id = lib.course.id
    match_events(syl, lib.events)
    return Loaded(folder, lib, syl, today or demo_today(folder) or date.today())


def demo_today(folder: Path) -> date | None:
    """The sample course fixes "today" so the demo always looks the same."""
    meta = folder / "course.json"
    try:
        return date.fromisoformat(json.loads(meta.read_text(encoding="utf-8"))["demo_today"])
    except (OSError, ValueError, KeyError, TypeError):
        return None

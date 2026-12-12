"""Read every supported file in a folder. Document ids (D1, D2, …) follow the sorted file names."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from study_assistant.config import ALLOWED_TYPES
from study_assistant.models import Course
from study_assistant.readers import ReadResult, read_file


@dataclass
class Library:
    course: Course
    results: list[ReadResult] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)      # files of a type we do not read

    @property
    def chunks(self):
        return [c for r in self.results for c in r.chunks]

    @property
    def events(self):
        return sorted((e for r in self.results for e in r.events), key=lambda e: e.due)


def course_for(folder: Path) -> Course | None:
    """Course from course.json, or None when there is no such file."""
    info = {}
    meta = folder / "course.json"
    if meta.is_file():
        try:
            info = json.loads(meta.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            info = {}
    if not info.get("code"):
        return None
    code = str(info["code"])
    return Course(id=code.lower(), code=code, name=str(info.get("name") or code))


def ingest(folder: Path) -> Library:
    known = course_for(folder)
    lib = Library(known or Course("my-course", "My course", "My course"))
    files = sorted(p for p in folder.iterdir() if p.is_file() and not p.name.startswith("."))
    n = 0
    for path in files:
        if path.name in ("course.json", "evaluations.json") or path.stem.lower() == "readme":  # app notes
            continue
        if path.suffix.lower() not in ALLOWED_TYPES:
            lib.skipped.append(path.name)
            continue
        n += 1
        lib.results.append(read_file(path, f"D{n}", known.id if known else ""))
    if known is None:                     # no course.json: take the course code Moodle puts in the calendar
        codes = [e.course_id for e in lib.events if e.course_id]
        if codes:
            code = max(set(codes), key=codes.count).upper()
            lib.course = Course(code.lower(), code, code)
        for r in lib.results:
            for e in r.events:
                e.course_id = lib.course.id
    return lib

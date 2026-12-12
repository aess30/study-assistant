"""Courses on disk: one folder per course in my_courses/<CODE>/, each with its files and a course.json.

- Folders that start with "." or "_" are not courses (.trash/, private notes).
- Old layout (files loose in my_courses/) is moved into a course folder on start-up.
- On the very first run the course shipped with the app (default_course/) is copied in, once.
- Removing a course moves its folder to my_courses/.trash/; nothing is deleted for good.
"""
from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from study_assistant.config import ALLOWED_TYPES
from study_assistant.ingest import ingest

CODE_RE = re.compile(r"^[A-Za-z0-9-]{2,12}$")
COLORS = ["#4f46e5", "#0d9488", "#c2410c", "#be123c", "#7c3aed", "#0369a1", "#4d7c0f", "#a16207"]
APP_FILES = ("course.json", "evaluations.json")       # our own notes, kept with the course
SEEDED = ".seeded"                                     # marker: the default course was copied once


@dataclass
class CourseInfo:
    code: str
    name: str
    folder: Path
    color: str
    credits: float
    editable: bool
    sample: bool = False


def has_course_files(folder: Path) -> bool:
    return folder.is_dir() and any(p.suffix.lower() in ALLOWED_TYPES and p.stem.lower() != "readme"
                                   for p in folder.iterdir() if p.is_file() and not p.name.startswith("."))


def read_meta(folder: Path) -> dict:
    try:
        data = json.loads((folder / "course.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write_meta(folder: Path, meta: dict) -> None:
    (folder / "course.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def clean_code(raw: str) -> str:
    code = re.sub(r"[^A-Za-z0-9-]", "", raw or "").upper()[:12]
    return code if CODE_RE.match(code) else ""


def info_for(folder: Path, n: int, editable: bool, sample: bool = False) -> CourseInfo:
    meta = read_meta(folder)
    code = clean_code(str(meta.get("code") or "")) or clean_code(folder.name) or "COURSE"
    try:
        credits = max(0.0, float(meta.get("credits") or 1))
    except (TypeError, ValueError):
        credits = 1.0
    color = str(meta.get("color") or "")
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        color = COLORS[n % len(COLORS)]
    return CourseInfo(code, str(meta.get("name") or code)[:80], folder, color, credits, editable, sample)


def course_dirs(uploads: Path) -> list[Path]:
    if not uploads.is_dir():
        return []
    return sorted(p for p in uploads.iterdir() if p.is_dir() and not p.name.startswith((".", "_")))


def _unique(folder: Path) -> Path:
    out, n = folder, 2
    while out.exists():
        out, n = folder.with_name(f"{folder.name}-{n}"), n + 1
    return out


def migrate(uploads: Path) -> Path | None:
    """Move files left loose in my_courses/ (old single-course layout) into my_courses/<CODE>/."""
    if not has_course_files(uploads):
        return None
    lib = ingest(uploads)
    code = clean_code(lib.course.code) or "MY-COURSE"
    target = _unique(uploads / code)
    target.mkdir(parents=True)
    for p in list(uploads.iterdir()):
        if p.is_file() and not p.name.startswith(".") and p.stem.lower() != "readme" and (
                p.suffix.lower() in ALLOWED_TYPES or p.name in APP_FILES):
            shutil.move(str(p), target / p.name)
    if not read_meta(target):
        write_meta(target, {"code": code, "name": lib.course.name})
    (uploads / SEEDED).touch()
    return target


SEED_GRADES = "grades.json"                          # shipped grades; go to data/, not into the course folder


def seed(uploads: Path, default: Path, grades_file: Path | None = None) -> Path | None:
    """First run only: copy the course shipped with the app into my_courses/<CODE>/,
    and its grades (default_course/grades.json) into data/grades.json, so nothing starts blank."""
    if (uploads / SEEDED).exists() or course_dirs(uploads) or not has_course_files(default):
        return None
    code = clean_code(str(read_meta(default).get("code") or "")) or "COURSE"
    target = uploads / code
    shutil.copytree(default, target, ignore=shutil.ignore_patterns(SEED_GRADES))
    (uploads / SEEDED).touch()
    shipped = default / SEED_GRADES
    if grades_file is not None and shipped.is_file():
        from study_assistant import grades as G
        try:
            data = json.loads(shipped.read_text(encoding="utf-8"))
            old_grades, old_weights = G.load(grades_file, code.lower())
            if not old_grades:                       # never overwrite grades the user already has
                G.save(grades_file, code.lower(),
                       {k: float(v) for k, v in data.get("grades", {}).items()},
                       {k: float(v) for k, v in data.get("weights", {}).items()} or old_weights)
        except (ValueError, OSError, AttributeError):
            pass                                     # bad shipped file: the course still works, just no grades
    return target


def add(uploads: Path, code: str, name: str) -> CourseInfo:
    code = (code or "").strip()
    name = " ".join((name or "").split())
    if not CODE_RE.match(code):
        raise ValueError("The course code must be 2–12 letters, digits or dashes.")
    if not 1 <= len(name) <= 80:
        raise ValueError("The course name must be 1–80 characters.")
    code = code.upper()
    if any(read_meta(d).get("code", d.name).upper() == code or d.name.upper() == code for d in course_dirs(uploads)):
        raise FileExistsError(f"You already have a course {code}.")
    folder = uploads / code
    folder.mkdir(parents=True)
    write_meta(folder, {"code": code, "name": name, "color": COLORS[len(course_dirs(uploads)) % len(COLORS)]})
    (uploads / SEEDED).touch()
    return info_for(folder, 0, editable=True)


def remove(uploads: Path, folder: Path) -> Path:
    """Move a course folder to my_courses/.trash/<CODE>-<time>/ (can be restored by hand)."""
    trash = uploads / ".trash"
    trash.mkdir(exist_ok=True)
    target = _unique(trash / f"{folder.name}-{datetime.now():%Y%m%d-%H%M%S}")
    shutil.move(str(folder), target)
    return target

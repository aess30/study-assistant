"""Calendar (.ics, Moodle export): one Event per VEVENT. Bad events are skipped with a warning."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from study_assistant.models import Event
from study_assistant.readers import ReadError, ReadResult, plural
from study_assistant.readers.text import decode

LIMA = timezone(timedelta(hours=-5))     # Peru has no daylight saving time

EXAM_WORDS = ("exam", "examen", "parcial", "midterm", "quiz", "test", "práctica", "practica", "nota ")
PRESENTATION_WORDS = ("presentation", "presentación", "presentacion", "exposición", "exposicion",
                      "sustentación", "sustentacion", "oral")
DELIVERY_WORDS = ("closes", "cierra", "cierre", "due", "vence", "entrega", "upload", "subir", "tarea", "assignment")
CLASS_WORDS = ("class", "clase", "session", "sesión", "sesion", "lecture")


def unfold(text: str) -> list[str]:
    """RFC 5545: a line that starts with a space or tab continues the previous line."""
    out: list[str] = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if line[:1] in (" ", "\t") and out:
            out[-1] += line[1:]
        elif line:
            out.append(line)
    return out


def parse_line(line: str) -> tuple[str, dict[str, str], str]:
    head, _, value = line.partition(":")
    name, *params = head.split(";")
    return name.upper(), dict(p.split("=", 1) for p in params if "=" in p), value


def unescape(value: str) -> str:
    """Undo .ics escapes (backslash + n, comma, semicolon or backslash)."""
    out, i = [], 0
    while i < len(value):
        if value[i] == "\\" and i + 1 < len(value):
            nxt = value[i + 1]
            out.append("\n" if nxt in "nN" else nxt)
            i += 2
        else:
            out.append(value[i])
            i += 1
    return "".join(out)


def parse_when(value: str, params: dict[str, str]) -> datetime:
    """Return a naive datetime in Peru time. Raises ValueError on a bad date."""
    value = value.strip()
    if params.get("VALUE") == "DATE" or re.fullmatch(r"\d{8}", value):
        return datetime.strptime(value, "%Y%m%d").replace(hour=23, minute=59)
    if value.endswith("Z"):
        utc = datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        return utc.astimezone(LIMA).replace(tzinfo=None)
    return datetime.strptime(value, "%Y%m%dT%H%M%S")   # TZID=America/Lima or floating: already local


def classify(title: str, moodle_type: str) -> str:
    t = f" {title.lower()} "
    if any(w in t for w in PRESENTATION_WORDS):
        return "presentation"
    if any(w in t for w in EXAM_WORDS):
        return "exam"
    if moodle_type in ("due", "close", "gradingdue") or any(w in t for w in DELIVERY_WORDS):
        return "delivery"
    if any(w in t for w in CLASS_WORDS):
        return "class"
    return "other"


def read(path: Path, doc_id: str, course_id: str, result: ReadResult) -> None:
    lines = unfold(decode(path.read_bytes()))
    if not lines or lines[0].strip().upper() != "BEGIN:VCALENDAR":
        raise ReadError("This is not a calendar file (.ics). In Moodle use Calendar → Export calendar.")
    current: dict | None = None
    n_seen = 0
    for i, line in enumerate(lines, start=1):
        name, params, value = parse_line(line)
        if name == "BEGIN" and value.upper() == "VEVENT":
            current = {"line": i}
            n_seen += 1
        elif name == "END" and value.upper() == "VEVENT" and current is not None:
            _finish(current, path, course_id, result)
            current = None
        elif current is not None:
            current[name] = (params, value)
    if n_seen == 0:
        raise ReadError("The calendar has no events. In Moodle, export again: Calendar → Export calendar, "
                        "choose your course and the time period \"Custom range\" (or the whole semester).")
    by_kind: dict[str, int] = {}
    for e in result.events:
        by_kind[e.kind] = by_kind.get(e.kind, 0) + 1
    detail = ", ".join(plural(v, k) for k, v in sorted(by_kind.items()))
    result.summary = f"{plural(len(result.events), 'event')}" + (f" ({detail})" if detail else "")


def _finish(ev: dict, path: Path, course_id: str, result: ReadResult) -> None:
    title = unescape(ev.get("SUMMARY", ({}, ""))[1]).strip() or "(no title)"
    try:
        if "DTSTART" not in ev:
            raise ValueError("no date")
        due = parse_when(ev["DTSTART"][1], ev["DTSTART"][0])
        opens = parse_when(ev["X-MOODLE-OPENS"][1], ev["X-MOODLE-OPENS"][0]) if "X-MOODLE-OPENS" in ev else None
    except ValueError:
        result.warnings.append(f"Skipped \"{title}\" (line {ev['line']}): the date is not valid.")
        return
    uid = ev.get("UID", ({}, ""))[1].split("@")[0] or f"{path.stem}-{ev['line']}"
    course = course_id or ev.get("CATEGORIES", ({}, ""))[1].split(",")[0].strip().lower()
    moodle_type = ev.get("X-MOODLE-EVENTTYPE", ({}, ""))[1].lower()
    result.events.append(Event(uid, course, title, classify(title, moodle_type), due, opens, path.name))

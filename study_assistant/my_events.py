"""Your own calendar events (study sessions, reminders, group meetings).

They live in data/events.json, apart from the course files. Course events come from the
.ics and syllabus files and are read-only; only these own events can be added or removed.
"""
from __future__ import annotations

import json
import secrets
from datetime import datetime
from pathlib import Path

KINDS = ("exam", "delivery", "presentation", "class", "other")
MAX_EVENTS = 500


def load(path: Path) -> list[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [e for e in data if isinstance(e, dict) and {"id", "title", "due", "kind"} <= e.keys()] \
        if isinstance(data, list) else []


def _save(path: Path, events: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(events, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def add(path: Path, title: str, due: str, kind: str = "other", course: str | None = None,
        note: str = "") -> dict:
    """Check the input and store a new event. Raises ValueError with a message the user can read."""
    title = " ".join(str(title or "").split())[:120]
    if not title:
        raise ValueError("Write a title for the event.")
    try:
        when = datetime.fromisoformat(str(due))
    except ValueError:
        raise ValueError("Give a valid date (and time, if you want).") from None
    if len(str(due)) == 10:                        # date only: end of the day, like a deadline
        when = when.replace(hour=23, minute=59)
    if kind not in KINDS:
        kind = "other"
    events = load(path)
    if len(events) >= MAX_EVENTS:
        raise ValueError(f"You already have {MAX_EVENTS} events. Remove some first.")
    e = {"id": "my-" + secrets.token_hex(4), "title": title, "kind": kind,
         "due": when.isoformat(timespec="minutes"), "course": course or None,
         "note": " ".join(str(note or "").split())[:300]}
    events.append(e)
    _save(path, events)
    return e


def remove(path: Path, event_id: str) -> bool:
    events = load(path)
    keep = [e for e in events if e["id"] != event_id]
    if len(keep) == len(events):
        return False
    _save(path, keep)
    return True

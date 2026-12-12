"""Read the syllabus: evaluation table (name, weight, week, date), topics by week, and which
weeks each exam covers. Match evaluations to calendar events. Warn about weights clearly."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime

from study_assistant.models import Evaluation, Event
from study_assistant.search import fold, tokens

SYLLABUS_NAMES = ("syllabus", "silabo", "sílabo", "programa")
HEAD = {
    "id": ("#", "id", "code", "codigo", "cod"),
    "name": ("evaluation", "evaluacion", "name", "nombre", "assessment", "actividad"),
    "weight": ("weight", "peso", "%", "porcentaje", "ponderacion"),
    "week": ("week", "semana", "wk", "sem"),
    "date": ("date", "fecha", "due"),
    "topic": ("topic", "tema", "contenido", "content", "unit", "unidad"),
    "material": ("material", "file", "archivo", "reading", "lectura"),
}
COVERS = re.compile(r"(?P<who>[^.\n]*?)\s+(?:covers|abarca|comprende|incluye|evalua)\s+"
                    r"(?:the\s+)?(?:weeks?|semanas?)\s+(?P<a>\d+)\s*(?:-|–|to|a|al|hasta)\s*(?P<b>\d+)", re.I)


@dataclass
class Topic:
    week: int
    title: str
    material: str = ""          # file name named in the syllabus, if any


@dataclass
class Syllabus:
    source: str = ""                                    # file it came from
    evaluations: list[Evaluation] = field(default_factory=list)
    topics: list[Topic] = field(default_factory=list)
    weeks: dict[str, int] = field(default_factory=dict)          # evaluation id → week
    covers: dict[str, tuple[int, int]] = field(default_factory=dict)  # evaluation id → (first, last) week
    events: dict[str, Event] = field(default_factory=dict)       # evaluation id → matched calendar event
    warnings: list[str] = field(default_factory=list)

    @property
    def total_weight(self) -> float:
        return round(sum(e.weight for e in self.evaluations), 2)

    def by_id(self, eid: str) -> Evaluation | None:
        return next((e for e in self.evaluations if e.id == eid), None)


def _col(header: list[str]) -> dict[str, int]:
    found: dict[str, int] = {}
    for i, h in enumerate(header):
        h = fold(h).strip()
        for key, names in HEAD.items():
            if key not in found and (h in names or any(h.startswith(n) for n in names if len(n) > 2)):
                found[key] = i
                break
    return found


def _tables(text: str) -> list[list[list[str]]]:
    """Markdown/pipe tables → list of rows (cells). Separator rows (---) are removed."""
    tables, current = [], []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("|") or line.count("|") >= 2:
            cells = [c.strip() for c in line.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c) or not c for c in cells):
                continue
            current.append(cells)
        elif current:
            tables.append(current)
            current = []
    if current:
        tables.append(current)
    return tables


def _date(value: str) -> date | None:
    value = value.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            pass
    return None


def _number(value: str) -> float | None:
    m = re.search(r"\d+(?:[.,]\d+)?", value)
    return float(m.group(0).replace(",", ".")) if m else None


def parse(text: str, source: str = "") -> Syllabus:
    syl = Syllabus(source=source)
    for table in _tables(text):
        if len(table) < 2:
            continue
        cols = _col(table[0])
        rows = table[1:]
        if "weight" in cols and "name" in cols:
            for n, row in enumerate(rows, start=1):
                def cell(k: str, row: list[str] = row, cols: dict[str, int] = cols) -> str:
                    return row[cols[k]] if k in cols and cols[k] < len(row) else ""

                name = cell("name")
                if not name:
                    continue
                eid = cell("id") if re.fullmatch(r"[A-Za-z]{0,3}\d+", cell("id")) else f"E{n}"
                weight = _number(cell("weight"))
                if weight is None:
                    syl.warnings.append(f"\"{name}\" has no weight. Enter it in the Grades screen.")
                    weight = 0.0
                if not 0 <= weight <= 100:
                    syl.warnings.append(f"\"{name}\" has a weight of {weight:g}%, which is not possible.")
                    weight = 0.0
                week = _number(cell("week"))
                if week is not None:
                    syl.weeks[eid] = int(week)
                syl.evaluations.append(Evaluation(eid, "", name, weight, _date(cell("date"))))
        elif "week" in cols and "topic" in cols:
            for row in rows:
                week = _number(row[cols["week"]]) if cols["week"] < len(row) else None
                title = row[cols["topic"]] if cols["topic"] < len(row) else ""
                material = row[cols["material"]] if "material" in cols and cols["material"] < len(row) else ""
                if week is not None and title:
                    syl.topics.append(Topic(int(week), title, "" if material in ("-", "–") else material))

    for m in COVERS.finditer(text):
        ev = _best_name_match(m.group("who"), syl.evaluations)
        if ev:
            syl.covers[ev.id] = (int(m.group("a")), int(m.group("b")))

    if not syl.evaluations:
        syl.warnings.append("No evaluation table found in the syllabus. Enter evaluations in the Grades screen.")
    elif abs(syl.total_weight - 100) > 0.01:
        syl.warnings.append(f"The weights add up to {syl.total_weight:g}%, not 100%. Check the syllabus.")
    return syl


def _best_name_match(text: str, evaluations: list[Evaluation]) -> Evaluation | None:
    words = set(tokens(text))
    best, score = None, 0
    for e in evaluations:
        s = len(words & set(tokens(e.name)))
        if s > score:
            best, score = e, s
    return best


def match_events(syl: Syllabus, events: list[Event]) -> None:
    """Link each evaluation to a calendar event: same day first, then shared title words."""
    free = list(events)
    for ev in syl.evaluations:
        hit = None
        if ev.when:
            hit = next((e for e in free if e.due.date() == ev.when), None)
        if hit is None:
            best, score = None, 0
            for e in free:
                s = len(set(tokens(e.title)) & set(tokens(ev.name)))
                if s > score:
                    best, score = e, s
            hit = best if score >= 1 else None
        if hit:
            syl.events[ev.id] = hit
            free.remove(hit)
            if ev.when is None:
                ev.when = hit.due.date()
            elif ev.when != hit.due.date():
                syl.warnings.append(f"\"{ev.name}\": the syllabus says {ev.when}, the calendar says "
                                    f"{hit.due.date()}. The calendar date is used.")
                ev.when = hit.due.date()


def is_syllabus(file_name: str) -> bool:
    return any(n in fold(file_name) for n in (fold(x) for x in SYLLABUS_NAMES))

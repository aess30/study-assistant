"""Grade maths. Pure code, no model. Scale 0–20, pass mark 10.

final = Σ(weight × score) / Σ(weight)   over ALL evaluations of the course (weights in %).
An evaluation without a grade yet counts as 0 in the current final grade.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from study_assistant.config import PASS_MARK, SCALE_MAX
from study_assistant.models import Evaluation, Grade


@dataclass
class Standing:
    graded_weight: float          # % already graded
    remaining_weight: float       # % still to come
    current: float | None         # weighted average of graded work only (None if nothing graded)
    final: float                  # current final grade over ALL evaluations (missing grades count as 0)
    worst: float                  # final grade if every remaining evaluation gets 0
    best: float                   # final grade if every remaining evaluation gets 20
    target: float
    needed: float | None          # average needed in the remaining work (None when nothing remains)
    status: str                   # "already passed", "on track", "at risk", "cannot reach it", "passed", "failed"
    message: str


def _r(x: float) -> float:
    return round(x + 1e-9, 2)


def standing(evaluations: list[Evaluation], grades: dict[str, float], target: float = PASS_MARK) -> Standing:
    if not 0 < target <= SCALE_MAX:
        raise ValueError(f"target must be between 0 and {SCALE_MAX}")
    for eid, score in grades.items():
        if not 0 <= score <= SCALE_MAX:
            raise ValueError(f"grade for {eid} must be 0-{SCALE_MAX}, got {score}")
    total = sum(e.weight for e in evaluations)
    if total <= 0:
        raise ValueError("no evaluation has a weight yet")
    graded = [e for e in evaluations if e.id in grades]
    gw = sum(e.weight for e in graded)
    rw = total - gw
    points = sum(e.weight * grades[e.id] for e in graded)
    current = _r(points / gw) if gw else None
    worst = _r(points / total)
    best = _r((points + SCALE_MAX * rw) / total)

    if rw <= 0:
        final = worst
        ok = final >= target
        return Standing(_r(gw), 0.0, current, final, final, final, target, None,
                        "passed" if ok else "failed",
                        f"Final grade {final:g}. " + ("You reached the target." if ok else
                                                      f"You did not reach {target:g}."))
    needed = _r((target * total - points) / rw)
    if worst >= target:
        status, msg = "already passed", f"Already passed: even with 0 in the rest you end with {worst:g}."
    elif best < target:
        status, msg = "cannot reach it", (f"Cannot reach it: even with 20 in the rest the final grade is "
                                         f"{best:g}, below {target:g}.")
    else:
        status = "on track" if current is not None and current >= needed else "at risk"
        msg = f"You need an average of {needed:g} in the remaining {_r(rw):g}% to reach {target:g}."
    return Standing(_r(gw), _r(rw), current, worst, worst, best, target, needed, status, msg)


# ---- local storage: data/grades.json (git-ignored) ----

def load(path: Path, course_id: str) -> tuple[dict[str, float], dict[str, float]]:
    """Return (grades, weight overrides) for a course."""
    if not path.is_file():
        return {}, {}
    try:
        data = json.loads(path.read_text(encoding="utf-8")).get(course_id, {})
    except (ValueError, OSError, AttributeError):
        return {}, {}
    return ({k: float(v) for k, v in data.get("grades", {}).items()},
            {k: float(v) for k, v in data.get("weights", {}).items()})


def save(path: Path, course_id: str, grades: dict[str, float], weights: dict[str, float]) -> None:
    for eid, score in grades.items():
        Grade(eid, score)                       # validates 0–20
    data = {}
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            data = {}
    data[course_id] = {"grades": grades, "weights": weights}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")

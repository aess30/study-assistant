"""Local web app: a small JSON API plus static files in web/. Listens on 127.0.0.1 only.

Courses (see courses.py):
- `--data folder` → only that folder, read-only;
- else every course folder in my_courses/<CODE>/ (the course shipped with the app is copied in on first run);
- else the sample course (read-only) until you add a course.
Every course API lives under /api/courses/<CODE>/...; /api/courses and /api/calendar cover all courses.
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path

from flask import Flask, abort, jsonify, request, send_from_directory

from study_assistant import courses as C
from study_assistant import grades as G
from study_assistant import my_events as M
from study_assistant.assistant import ask, make_client
from study_assistant.config import ALLOWED_TYPES, PASS_MARK, SCALE_MAX, Settings, settings
from study_assistant.course import Loaded, load
from study_assistant.courses import CourseInfo
from study_assistant.prep import prepare
from study_assistant.readers import read_file
from study_assistant.search import Index

WEB = Path(__file__).resolve().parent / "web"
LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost"}


def safe_name(name: str) -> str:
    """Keep only the file name: no folders, no hidden files, no odd characters. '' if nothing is left."""
    name = unicodedata.normalize("NFC", name.replace("\\", "/").split("/")[-1])
    name = re.sub(r"[^\w\s.()\-]", "_", name, flags=re.UNICODE).strip().lstrip(".")
    name = re.sub(r"\s+", " ", name)
    stem, dot, ext = name.rpartition(".")
    if not dot or not stem.strip(" ._"):
        return ""
    return f"{stem[:100]}.{ext.lower()}"


class Registry:
    """All courses. A course is read again only when its files change (names, sizes, times)."""

    def __init__(self, s: Settings, fixed: Path | None, today: date | None):
        self.s, self.fixed, self.today_override = s, fixed, today
        self._cache: dict[Path, tuple[tuple, Loaded, Index]] = {}
        if not fixed:
            C.migrate(s.uploads)
            C.seed(s.uploads, s.default, s.data / "grades.json")

    def all(self) -> list[CourseInfo]:
        if self.fixed:
            return [C.info_for(self.fixed, 0, editable=False)]
        found = [C.info_for(d, n, editable=True) for n, d in enumerate(C.course_dirs(self.s.uploads))]
        return found or [C.info_for(self.s.sample, 0, editable=False, sample=True)]

    def get(self, code: str) -> CourseInfo:
        for info in self.all():
            if info.code.upper() == (code or "").upper():
                return info
        abort(404)

    def load(self, info: CourseInfo) -> tuple[Loaded, Index]:
        sig = tuple(sorted((p.name, p.stat().st_mtime_ns, p.stat().st_size)
                           for p in info.folder.iterdir() if p.is_file())) if info.folder.is_dir() else ()
        hit = self._cache.get(info.folder)
        if hit and hit[0] == sig:
            return hit[1], hit[2]
        c = load(info.folder, self.today_override)
        idx = Index(c.lib.chunks)
        self._cache[info.folder] = (sig, c, idx)
        return c, idx


def _event_json(e, today: date) -> dict:
    return {"id": e.id, "title": e.title, "kind": e.kind, "due": e.due.isoformat(timespec="minutes"),
            "opens": e.opens.isoformat(timespec="minutes") if e.opens else None,
            "days_left": (e.due.date() - today).days}


def heat_map(events, today: date) -> list[dict]:
    """One cell per week (Monday start) from the first to the last event; level 0–4 by events that week."""
    if not events:
        return []
    start = min(e.due.date() for e in events)
    start -= timedelta(days=start.weekday())
    end = max(e.due.date() for e in events)
    weeks, d = [], start
    while d <= end:
        items = [e for e in events if d <= e.due.date() < d + timedelta(days=7)]
        weight = sum(2 if e.kind in ("exam", "presentation") else 1 for e in items)
        weeks.append({"start": d.isoformat(), "count": len(items), "level": min(4, weight),
                      "items": [f"{e.title} ({e.due:%a %d %b})" for e in items],
                      "current": d <= today < d + timedelta(days=7)})
        d += timedelta(days=7)
    return weeks


STANDING_KEYS = ("graded_weight", "remaining_weight", "current", "final", "worst", "best", "target", "needed",
                 "status", "message")


def _standing_json(c: Loaded, scores: dict, target: float) -> dict | None:
    try:
        st = G.standing(c.syllabus.evaluations, scores, target)
    except ValueError as e:
        return {"error": str(e)}
    return {k: getattr(st, k) for k in STANDING_KEYS}


def body_dict() -> dict:
    """The JSON body if it is an object; {} for anything else (list, text, broken JSON)."""
    body = request.get_json(silent=True)
    return body if isinstance(body, dict) else {}


def reviews(folder: Path) -> dict:
    """AI-written review per evaluation (evaluations.json in the course folder): summary, material, question."""
    f = folder / "evaluations.json"
    try:
        data = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    except (OSError, ValueError):
        return {}
    out = {}
    for k, v in (data.items() if isinstance(data, dict) else []):
        if isinstance(v, dict) and isinstance(v.get("summary"), str):
            out[k] = {"summary": v["summary"], "ask": str(v.get("ask") or ""),
                      "material": [str(m) for m in v.get("material", []) if isinstance(m, str)]}
    return out


def create_app(s: Settings | None = None, data: Path | None = None, today: date | None = None) -> Flask:
    s = s or settings()
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = s.max_upload_bytes + 64 * 1024
    reg = Registry(s, data, today)
    grades_file = s.data / "grades.json"
    events_file = s.data / "events.json"

    def course_scores(c: Loaded) -> dict:
        scores, weights = G.load(grades_file, c.lib.course.id)
        for e in c.syllabus.evaluations:
            if e.id in weights:
                e.weight = weights[e.id]
        return scores

    def names_of(c: Loaded) -> dict:
        return {r.chunks[0].document_id: r.file_name for r in c.lib.results if r.chunks}

    def summary(info: CourseInfo) -> dict:
        """One course in a few numbers: for Home, the menu and the global Grades page."""
        c, _ = reg.load(info)
        scores = course_scores(c)
        evs = c.syllabus.evaluations
        st = _standing_json(c, scores, PASS_MARK) if evs else None
        upcoming = [e for e in c.lib.events if (e.due.date() - c.today).days >= 0]
        return {"code": info.code, "name": info.name, "color": info.color, "credits": info.credits,
                "editable": info.editable, "sample": info.sample, "today": c.today.isoformat(),
                "files": len(c.lib.results), "evaluations": len(evs),
                "taken": sum(1 for e in evs if e.when and e.when < c.today),
                "graded": sum(1 for e in evs if e.id in scores),
                "standing": st if st and "error" not in st else None,
                "next": _event_json(upcoming[0], c.today) if upcoming else None}

    # ---- safety: local only, same-origin writes, strict content policy ----
    @app.before_request
    def local_only():
        if request.remote_addr not in LOCAL_HOSTS:
            abort(403)
        host = (request.host or "").rsplit(":", 1)[0].strip("[]")
        if host not in LOCAL_HOSTS:                      # blocks DNS-rebinding pages
            abort(403)
        if request.method in ("POST", "PUT", "DELETE"):
            origin = request.headers.get("Origin")
            if origin and re.sub(r"^https?://|:\d+$", "", origin).strip("[]") not in LOCAL_HOSTS:
                abort(403)

    @app.after_request
    def headers(resp):
        resp.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data:; "
                                                   "style-src 'self'; script-src 'self'; frame-ancestors 'none'")
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.errorhandler(413)
    def too_big(_e):
        return jsonify(ok=False, error=f"The file is larger than {s.max_upload_mb} MB."), 413

    @app.errorhandler(403)
    def forbidden(_e):
        return jsonify(ok=False, error="Only this computer can use the app."), 403

    @app.errorhandler(404)
    def not_found(_e):
        return jsonify(ok=False, error="Not found."), 404

    # ---- pages ----
    @app.get("/")
    def index():
        return send_from_directory(WEB, "index.html")

    @app.get("/static/<path:name>")
    def static_file(name):
        return send_from_directory(WEB, name)

    # ---- all courses ----
    @app.get("/api/courses")
    def api_courses():
        items = [summary(i) for i in reg.all()]
        rated = [(x["standing"]["final"], x["credits"]) for x in items if x["standing"]]
        credits = sum(w for _, w in rated)
        overall = round(sum(g * w for g, w in rated) / credits + 1e-9, 2) if credits else None
        return jsonify(courses=items, overall={"final": overall, "courses": len(rated), "credits": credits},
                       today=items[0]["today"] if items else date.today().isoformat(),
                       can_add=not reg.fixed, has_key=make_client() is not None, model=s.model,
                       limits={"max_mb": s.max_upload_mb, "types": list(ALLOWED_TYPES)}, pass_mark=PASS_MARK)

    @app.post("/api/courses")
    def api_add_course():
        if reg.fixed:
            return jsonify(ok=False, error="This app was started with one fixed folder."), 403
        b = body_dict()
        try:
            info = C.add(s.uploads, str(b.get("code", "")), str(b.get("name", "")))
        except FileExistsError as e:
            return jsonify(ok=False, error=str(e)), 409
        except ValueError as e:
            return jsonify(ok=False, error=str(e)), 400
        return jsonify(ok=True, code=info.code, name=info.name), 201

    @app.delete("/api/courses/<code>")
    def api_remove_course(code):
        info = reg.get(code)
        if not info.editable:
            return jsonify(ok=False, error="This course cannot be removed."), 403
        moved = C.remove(s.uploads, info.folder)
        return jsonify(ok=True, code=info.code, moved_to=str(moved.relative_to(s.home))
                       if moved.is_relative_to(s.home) else moved.name)

    @app.get("/api/calendar")
    def api_calendar():
        events = []
        for info in reg.all():
            c, _ = reg.load(info)
            for e in c.lib.events:
                events.append({**_event_json(e, c.today), "course": info.code, "color": info.color, "own": False})
        now = today or date.today()
        colors = {i.code: i.color for i in reg.all()}
        for e in M.load(events_file):
            due = datetime.fromisoformat(e["due"])
            course = e.get("course") if e.get("course") in colors else None
            events.append({**e, "opens": None, "days_left": (due.date() - now).days, "own": True,
                           "course": course, "color": colors.get(course, "#94a3b8")})
        events.sort(key=lambda e: e["due"])
        return jsonify(events=events)

    @app.post("/api/events")
    def api_add_event():
        body = request.get_json(silent=True) or {}
        course = body.get("course") or None
        if course and not any(i.code == course for i in reg.all()):
            return jsonify(error="That course does not exist."), 400
        try:
            e = M.add(events_file, body.get("title", ""), body.get("due", ""), body.get("kind", "other"),
                      course, body.get("note", ""))
        except ValueError as err:
            return jsonify(error=str(err)), 400
        return jsonify(ok=True, event=e), 201

    @app.delete("/api/events/<event_id>")
    def api_remove_event(event_id):
        if not event_id.startswith("my-"):
            return jsonify(error="Events from a course calendar cannot be removed here."), 403
        if not M.remove(events_file, event_id):
            return jsonify(error="That event was not found."), 404
        return jsonify(ok=True)

    # ---- one course ----
    @app.get("/api/courses/<code>/state")
    def api_state(code):
        info = reg.get(code)
        c, _ = reg.load(info)
        scores = course_scores(c)
        files = []
        for r in c.lib.results:
            p = c.folder / r.file_name
            files.append({"name": r.file_name, "kind": r.kind, "size": p.stat().st_size if p.exists() else 0,
                          "ok": r.ok, "summary": r.summary, "error": r.error, "warnings": r.warnings,
                          "modified": datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="minutes")
                          if p.exists() else None})
        events = c.lib.events
        rv = reviews(c.folder)
        return jsonify(
            course={"code": info.code, "name": info.name, "color": info.color, "credits": info.credits},
            today=c.today.isoformat(), sample=info.sample, editable=info.editable,
            files=files, skipped=c.lib.skipped,
            events=[_event_json(e, c.today) for e in events],
            heat=heat_map(events, c.today),
            syllabus={"source": c.syllabus.source, "warnings": c.syllabus.warnings,
                      "evaluations": [{"id": e.id, "name": e.name, "weight": e.weight,
                                       "date": e.when.isoformat() if e.when else None,
                                       "kind": (c.syllabus.events[e.id].kind if e.id in c.syllabus.events
                                                else None),
                                       "review": rv.get(e.id)} for e in c.syllabus.evaluations]},
            grades={"scores": scores, "scale": SCALE_MAX, "pass": PASS_MARK,
                    "standing": _standing_json(c, scores, PASS_MARK) if c.syllabus.evaluations else None},
        )

    @app.post("/api/courses/<code>/upload")
    def api_upload(code):
        info = reg.get(code)
        f = request.files.get("file")
        if f is None or not f.filename:
            return jsonify(ok=False, error="No file was sent."), 400
        name = safe_name(f.filename)
        if not name:
            return jsonify(ok=False, error="The file name is not valid."), 400
        if Path(name).suffix.lower() not in ALLOWED_TYPES:
            return jsonify(ok=False, name=name, error="This file type is not supported. "
                           "Use PDF, DOCX, PPTX, TXT, MD or ICS."), 415
        if not info.editable:
            return jsonify(ok=False, name=name, error="This course is read-only. Add your own course first."), 403
        tmp = info.folder / f".upload-{name}"
        f.save(tmp)
        if tmp.stat().st_size > s.max_upload_bytes:
            tmp.unlink()
            return jsonify(ok=False, name=name, error=f"The file is larger than {s.max_upload_mb} MB."), 413
        result = read_file(tmp, "D0")
        if not result.ok:
            tmp.unlink()
            return jsonify(ok=False, name=name, error=result.error), 422
        final = info.folder / name
        replaced = final.exists()
        tmp.replace(final)
        return jsonify(ok=True, name=name, kind=result.kind, summary=result.summary,
                       warnings=result.warnings, replaced=replaced)

    @app.delete("/api/courses/<code>/files/<path:name>")
    def api_remove(code, name):
        info = reg.get(code)
        clean = safe_name(name)
        if not clean or clean != name:
            return jsonify(ok=False, error="The file name is not valid."), 400
        if not info.editable:
            return jsonify(ok=False, error="Files of this course cannot be removed."), 403
        p = info.folder / clean
        if not p.is_file():
            return jsonify(ok=False, error="File not found."), 404
        p.unlink()
        return jsonify(ok=True, name=clean)

    @app.post("/api/courses/<code>/ask")
    def api_ask(code):
        c, idx = reg.load(reg.get(code))
        q = str(body_dict().get("question", ""))[:1000]
        a = ask(q, idx, make_client(), model=s.model)
        names = names_of(c)
        sources = [{"id": ch.id, "file": names.get(ch.document_id, ""), "location": ch.location}
                   for ch in a.sources]
        answer = a.text
        if a.mode == "keyword" and a.found:              # show passages as quotes, not one block of text
            answer = "These passages in your material match your question best:"
            for src, ch in zip(sources, a.sources, strict=True):
                src["text"] = ch.text[:600].strip()
        return jsonify(question=a.question, answer=answer, found=a.found, mode=a.mode, message=a.message,
                       sources=sources)

    @app.get("/api/courses/<code>/passage/<cid>")
    def api_passage(code, cid):
        c, _ = reg.load(reg.get(code))
        for r in c.lib.results:
            for ch in r.chunks:
                if ch.id == cid:
                    return jsonify(id=ch.id, file=r.file_name, location=ch.location, text=ch.text)
        return jsonify(error="Passage not found."), 404

    def _prep_json(p, c: Loaded) -> dict:
        names = names_of(c)
        return {
            "exam": None if p.exam is None else {"id": p.exam.id, "name": p.exam.name, "weight": p.exam.weight,
                                                 "date": p.exam.when.isoformat(), "days_left": p.days_left},
            "weeks": p.weeks, "topics": [{"week": t.week, "title": t.title, "material": t.material}
                                         for t in p.topics],
            "passages": [{"id": ch.id, "file": names.get(ch.document_id, ""), "location": ch.location}
                         for ch in p.chunks],
            "quiz": [{"question": q.question, "options": q.options, "answer": q.answer, "source": q.source}
                     for q in p.quiz],
            "mode": p.mode, "message": p.message,
        }

    @app.get("/api/courses/<code>/prep")
    def api_prep(code):
        c, _ = reg.load(reg.get(code))
        return jsonify(_prep_json(prepare(c.syllabus, c.lib, c.today, None, make_quiz=False), c))

    @app.post("/api/courses/<code>/prep/quiz")
    def api_quiz(code):
        c, _ = reg.load(reg.get(code))
        p = prepare(c.syllabus, c.lib, c.today, make_client(), model=s.model)
        return jsonify(_prep_json(p, c))

    @app.post("/api/courses/<code>/grades")
    def api_grades(code):
        info = reg.get(code)
        raw = request.get_json(silent=True)
        if not isinstance(raw, dict):
            return jsonify(ok=False, error="Send the grades as a JSON object."), 400
        body = raw
        c, _ = reg.load(info)
        scores = course_scores(c)
        _, weights = G.load(grades_file, c.lib.course.id)
        ids = {e.id for e in c.syllabus.evaluations}
        try:
            for part in ("scores", "weights"):
                if not isinstance(body.get(part) or {}, dict):
                    raise ValueError(f"{part} must be a list of evaluation: value pairs")
            for eid, v in (body.get("scores") or {}).items():
                if eid not in ids:
                    raise ValueError(f"unknown evaluation {eid}")
                if v in (None, ""):
                    scores.pop(eid, None)
                else:
                    v = float(v)
                    if not 0 <= v <= SCALE_MAX:
                        raise ValueError(f"grade for {eid} must be 0-{SCALE_MAX}")
                    scores[eid] = v
            for eid, v in (body.get("weights") or {}).items():
                if eid not in ids:
                    raise ValueError(f"unknown evaluation {eid}")
                v = float(v)
                if not 0 <= v <= 100:
                    raise ValueError(f"weight for {eid} must be 0-100")
                weights[eid] = v
            target = float(body.get("target") or PASS_MARK)
            if not 0 < target <= SCALE_MAX:
                raise ValueError(f"target must be between 1 and {SCALE_MAX}")
        except (TypeError, ValueError) as e:
            return jsonify(ok=False, error=str(e).replace("could not convert string to float", "not a number")), 400
        G.save(grades_file, c.lib.course.id, scores, weights)
        scores = course_scores(c)
        total = round(sum(e.weight for e in c.syllabus.evaluations), 2)
        return jsonify(ok=True, scores=scores, total_weight=total,
                       weights={e.id: e.weight for e in c.syllabus.evaluations},
                       standing=_standing_json(c, scores, target))

    return app


def serve(data: Path | None, port: int, open_browser: bool = True, today: date | None = None) -> None:
    import threading
    import webbrowser

    app = create_app(data=data, today=today)
    url = f"http://127.0.0.1:{port}/"
    print(f"StudyAssistant is running at {url}  (press Ctrl+C to stop)")
    if open_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False)

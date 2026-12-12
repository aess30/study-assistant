"""Command line: `study-assistant check | serve | ingest`."""
from __future__ import annotations

import argparse
import importlib.util
import os
import sys
import tempfile
from pathlib import Path

from study_assistant import __version__
from study_assistant.config import settings

OK, WARN, FAIL = "✓", "!", "✗"


def _rel(path: Path, base: Path) -> str:
    try:
        return str(path.resolve().relative_to(base.resolve())) or "."
    except ValueError:
        return path.name


def check() -> int:
    """Check the setup and say how to fix each problem. Exit code 1 if anything must be fixed."""
    s = settings()
    rows: list[tuple[str, str, str]] = []

    def add(state: str, what: str, fix: str = "") -> None:
        rows.append((state, what, fix))

    py = sys.version_info
    add(OK if py >= (3, 10) else FAIL, f"Python {py.major}.{py.minor}", "" if py >= (3, 10) else "install Python 3.10+")
    for module, package in (("flask", "flask"), ("pypdf", "pypdf"), ("docx", "python-docx"), ("pptx", "python-pptx")):
        found = importlib.util.find_spec(module) is not None
        add(OK if found else FAIL, f"package {package}", "" if found else "pip install -r requirements.txt")
    has_sdk = importlib.util.find_spec("anthropic") is not None
    add(OK if has_sdk else WARN, "package anthropic (optional, for Ask and quizzes)",
        "" if has_sdk else "pip install anthropic")

    env = s.home / ".env"
    add(OK if env.is_file() else WARN, ".env file", "" if env.is_file() else "copy .env.example to .env")
    key = bool(os.environ.get("ANTHROPIC_API_KEY"))
    add(OK if key else WARN, "Claude key (optional)",
        "" if key else "set ANTHROPIC_API_KEY in .env; without it Ask uses keyword search and quizzes are off")
    add(OK, f"model {s.model}")

    sample_ok = (s.sample / "syllabus.md").is_file() and (s.sample / "calendar.ics").is_file()
    add(OK if sample_ok else FAIL, f"sample course in {_rel(s.sample, s.home)}/",
        "" if sample_ok else "run: python scripts/make_sample_data.py")
    for folder in (s.uploads, s.data):
        try:
            folder.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=folder):
                pass
            add(OK, f"can write to {_rel(folder, s.home)}/")
        except OSError:
            add(FAIL, f"can write to {_rel(folder, s.home)}/", "check the folder permissions")
    add(OK, f"upload limit {s.max_upload_mb} MB per file")

    for state, what, fix in rows:
        print(f"  {state} {what}" + (f"  → {fix}" if fix else ""))
    fails = sum(r[0] == FAIL for r in rows)
    warns = sum(r[0] == WARN for r in rows)
    print(f"\n{fails} problem{'s' if fails != 1 else ''} to fix, {warns} warning{'s' if warns != 1 else ''}.")
    return 1 if fails else 0


def ingest_cmd(folder: str) -> int:
    from study_assistant.ingest import ingest

    path = Path(folder)
    if not path.is_dir():
        print(f"Folder not found: {folder}", file=sys.stderr)
        return 2
    lib = ingest(path)
    print(f"Course {lib.course.code} – {lib.course.name}\n")
    width = max([len(r.file_name) for r in lib.results] + [10])
    for r in lib.results:
        line = f"  {OK if r.ok else FAIL} {r.file_name:<{width}}  {r.summary if r.ok else r.error}"
        print(line)
        for w in r.warnings:
            print(f"      {WARN} {w}")
    for name in lib.skipped:
        print(f"  {WARN} {name:<{width}}  skipped: this file type is not supported")
    bad = sum(not r.ok for r in lib.results)
    from study_assistant.readers import plural

    print(f"\n{len(lib.results) - bad} of {plural(len(lib.results), 'file')} read · "
          f"{plural(len(lib.chunks), 'text chunk')} · {plural(len(lib.events), 'calendar event')}"
          + (f" · {bad} with errors" if bad else ""))
    return 1 if bad else 0


def ask_cmd(question: str, data: str | None, dry_run: bool, no_claude: bool) -> int:
    import textwrap

    from study_assistant.assistant import ask, make_client
    from study_assistant.ingest import ingest
    from study_assistant.search import Index

    s = settings()
    folder = Path(data) if data else s.sample
    if not folder.is_dir():
        print(f"Folder not found: {folder}", file=sys.stderr)
        return 2
    lib = ingest(folder)
    client = None if (dry_run or no_claude) else make_client()
    a = ask(question, Index(lib.chunks), client, use_claude=not no_claude, dry_run=dry_run, model=s.model)
    print(f"Q: {a.question}\n")
    if a.mode == "dry-run":
        print("--- prompt that would be sent ---")
        print(a.prompt or "(none)")
        print("---------------------------------")
        print(f"Model {s.model} · about {a.tokens_in:,} input tokens + up to {a.tokens_out:,} output tokens")
    else:
        for para in a.text.split("\n\n"):
            print(textwrap.fill(para, 100, subsequent_indent="   " if para.startswith("[") else ""))
            print()
    if a.sources:
        names = {r.chunks[0].document_id: r.file_name for r in lib.results if r.chunks}
        print("Passages that would be sent:" if a.mode == "dry-run" else "Sources:")
        for c in a.sources:
            print(f"  · {c.id}  {names.get(c.document_id, '?')} – {c.location}")
    if a.message:
        print(f"\n{WARN} {a.message}")
    if a.mode == "claude":
        print(f"\n(Claude {s.model} · {a.tokens_in:,} in / {a.tokens_out:,} out tokens)")
    return 0


def _folder(data: str | None) -> Path | None:
    folder = Path(data) if data else settings().sample
    if not folder.is_dir():
        print(f"Folder not found: {folder}", file=sys.stderr)
        return None
    return folder


def _today(value: str | None):
    from datetime import date
    return date.fromisoformat(value) if value else None


def grades_cmd(data: str | None, sets: list[str], target: float, today: str | None) -> int:
    from study_assistant import grades as G
    from study_assistant.course import load

    folder = _folder(data)
    if folder is None:
        return 2
    c = load(folder, _today(today))
    s = settings()
    store = s.data / "grades.json"
    scores, weights = G.load(store, c.lib.course.id)
    for e in c.syllabus.evaluations:
        if e.id in weights:
            e.weight = weights[e.id]
    if sets:
        ids = {e.id.upper(): e.id for e in c.syllabus.evaluations}
        for item in sets:
            key, _, value = item.partition("=")
            eid = ids.get(key.strip().upper())
            if eid is None:
                print(f"Unknown evaluation {key!r}. Use one of: {', '.join(ids.values())}", file=sys.stderr)
                return 2
            try:
                if value.strip() == "":
                    scores.pop(eid, None)
                else:
                    scores[eid] = float(value)
                G.save(store, c.lib.course.id, scores, weights)
            except ValueError as e:
                print(f"Bad grade for {eid}: {e}", file=sys.stderr)
                return 2
    print(f"Course {c.lib.course.code} – {c.lib.course.name} · today {c.today}\n")
    for w in c.syllabus.warnings:
        print(f"  {WARN} {w}")
    if not c.syllabus.evaluations:
        return 1
    print(f"  {'':3} {'Evaluation':<28} {'Weight':>6}  {'Date':<10}  Grade")
    for e in c.syllabus.evaluations:
        g = f"{scores[e.id]:g}" if e.id in scores else ("–" if e.when and e.when < c.today else "")
        print(f"  {e.id:<3} {e.name[:28]:<28} {e.weight:>5g}%  {str(e.when or ''):<10}  {g}")
    try:
        st = G.standing(c.syllabus.evaluations, scores, target)
    except ValueError as e:
        print(f"\n{FAIL} {e}")
        return 1
    print()
    print(f"  Graded so far: {st.graded_weight:g}% · current average: "
          f"{'–' if st.current is None else f'{st.current:g}'}")
    print(f"  Final grade range: {st.worst:g} (0 in the rest) to {st.best:g} (20 in the rest)")
    print(f"  Status: {st.status.upper()} – {st.message}")
    return 0


def prep_cmd(data: str | None, today: str | None, dry_run: bool, no_claude: bool) -> int:
    from study_assistant.assistant import make_client
    from study_assistant.course import load
    from study_assistant.prep import prepare

    folder = _folder(data)
    if folder is None:
        return 2
    c = load(folder, _today(today))
    s = settings()
    client = None if (dry_run or no_claude) else make_client()
    p = prepare(c.syllabus, c.lib, c.today, client, model=s.model, dry_run=dry_run)
    if p.exam is None:
        print(p.message)
        return 0
    print(f"Next exam: {p.exam.name} – {p.exam.when} (in {p.days_left} days, weight {p.exam.weight:g}%)")
    if p.weeks:
        print(f"Covers weeks {p.weeks[0]}–{p.weeks[1]}\n")
    print("Topics:")
    for t in p.topics:
        print(f"  · week {t.week:>2}  {t.title}" + (f"  ({t.material})" if t.material else ""))
    print(f"\nStudy material: {len(p.chunks)} passages")
    if p.mode == "dry-run":
        print(f"Model {s.model} · about {p.tokens_in:,} input tokens + up to {p.tokens_out:,} output tokens")
    for n, q in enumerate(p.quiz, start=1):
        print(f"\nQ{n}. {q.question}  [{q.source}]")
        for i, o in enumerate(q.options):
            print(f"    {'ABCD'[i] if i < 4 else i}) {o}" + ("   ✓" if i == q.answer else ""))
    if p.message:
        print(f"\n{WARN} {p.message}")
    if p.mode == "claude":
        print(f"\n(Claude {s.model} · {p.tokens_in:,} in / {p.tokens_out:,} out tokens)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="study-assistant", description="Local study assistant.")
    parser.add_argument("--version", action="version", version=f"study-assistant {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="check the setup and explain how to fix each problem")
    p = sub.add_parser("serve", help="start the web app on this computer")
    p.add_argument("--data", help="course folder (default: my_courses/ if it has files, else the sample course)")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--today", help="use this date as today (YYYY-MM-DD)")
    p.add_argument("--no-browser", action="store_true", help="do not open the browser")
    p = sub.add_parser("ingest", help="read a folder and report what was read")
    p.add_argument("folder")
    p = sub.add_parser("ask", help="ask a question about your course material")
    p.add_argument("question")
    p.add_argument("--data", help="folder with your course files (default: sample course)")
    p.add_argument("--dry-run", action="store_true", help="show the prompt and token estimate; do not call Claude")
    p.add_argument("--no-claude", action="store_true", help="keyword search only, even if a key is set")
    p = sub.add_parser("grades", help="show grades, the final grade range and what you need to pass")
    p.add_argument("--data", help="course folder (default: sample course)")
    p.add_argument("--set", action="append", default=[], metavar="E3=14",
                   help="save a grade (0-20); repeat for more; E3= removes it")
    p.add_argument("--target", type=float, default=10, help="target final grade (default 10, the pass mark)")
    p.add_argument("--today", help="use this date as today (YYYY-MM-DD)")
    p = sub.add_parser("prep", help="next exam: topics and a practice quiz")
    p.add_argument("--data", help="course folder (default: sample course)")
    p.add_argument("--today", help="use this date as today (YYYY-MM-DD)")
    p.add_argument("--dry-run", action="store_true", help="show the token estimate; do not call Claude")
    p.add_argument("--no-claude", action="store_true", help="topics only, even if a key is set")
    args = parser.parse_args(argv)
    if args.cmd == "check":
        return check()
    if args.cmd == "ingest":
        return ingest_cmd(args.folder)
    if args.cmd == "serve":
        from study_assistant.server import serve
        folder = _folder(args.data) if args.data else None
        if args.data and folder is None:
            return 2
        serve(folder, args.port, not args.no_browser, _today(args.today))
        return 0
    if args.cmd == "grades":
        return grades_cmd(args.data, args.set, args.target, args.today)
    if args.cmd == "prep":
        return prep_cmd(args.data, args.today, args.dry_run, args.no_claude)
    if args.cmd == "ask":
        return ask_cmd(args.question, args.data, args.dry_run, args.no_claude)
    return 2

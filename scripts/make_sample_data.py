"""Build the invented sample course RW-101 Research Workshop, and broken files for tests.

    python scripts/make_sample_data.py [--out sample_data] [--broken tests/data]

Every run gives byte-identical files. All names and text are invented.
"""
from __future__ import annotations

import argparse
import io
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXED = datetime(2026, 9, 1, 8, 0, 0)          # stamped into docx/pptx/zip metadata
COURSE = "RW-101"

SYLLABUS = """# RW-101 Research Workshop – Syllabus

Semester: 2026-2 (7 September – 18 December 2026)
Teacher: Dr. Ana Example (invented)
Credits: 3 · Pass mark: 10 out of 20

## Course goal

Students plan a small applied research project: they choose a topic, define the
problem, set objectives and hypotheses, pick variables and methods, and write a
short research proposal with correct citations.

## Evaluations

| # | Evaluation | Weight | Week | Date |
|---|---|---|---|---|
| E1 | Research topic form | 5% | 2 | 2026-09-14 |
| E2 | Problem tree | 10% | 4 | 2026-09-28 |
| E3 | Partial exam | 25% | 7 | 2026-10-19 |
| E4 | Objectives and hypotheses | 10% | 8 | 2026-10-26 |
| E5 | Oral presentation | 10% | 9 | 2026-11-02 |
| E6 | Survey draft | 10% | 11 | 2026-11-16 |
| E7 | Final exam | 20% | 15 | 2026-12-14 |
| E8 | Final report | 10% | 16 | 2026-12-18 |

The partial exam covers weeks 1–6. The final exam covers weeks 8–14.

## Topics by week

| Week | Topic | Material |
|---|---|---|
| 1 | Choosing a research topic | session01_research_topic.md |
| 2 | Choosing a research topic (practice) | session01_research_topic.md |
| 3 | The problem tree | session02_arbol_de_problemas.md |
| 4 | The problem tree (practice) | session02_arbol_de_problemas.md |
| 5 | Objectives and hypotheses | session03_objectives_hypotheses.docx |
| 6 | Objectives and hypotheses (practice) | session03_objectives_hypotheses.docx |
| 7 | Partial exam | – |
| 8 | Variables and indicators | session04_variables_indicators.pptx |
| 9 | Oral presentations | – |
| 10 | Research methods and sampling | session05_methods_sampling.pdf |
| 11 | Surveys and questionnaires | session05_methods_sampling.pdf |
| 12 | Citing sources (APA 7) | session06_citing_sources.md |
| 13 | Writing the proposal | session06_citing_sources.md |
| 14 | Review | – |
| 15 | Final exam | – |
| 16 | Final report | – |
"""

SESSION1 = """# Session 1 – Choosing a research topic

## 1.1 What makes a good topic

A good research topic is specific, useful and possible to finish in one semester.
It names a place, a group and a problem. "Delays in the dispatch area of a small
bakery in Lima" is better than "logistics".

## 1.2 The three-question test

Before you choose, answer three questions:
1. Is there a real problem that someone wants solved?
2. Can you get data (interviews, records, surveys) in eight weeks?
3. Can you explain the topic in one sentence?

If one answer is "no", narrow the topic.

## 1.3 Writing the title

A title has four parts: the variable, the action, the place and the time.
Example: "Reducing order delays in the dispatch area of Bakery Example, 2026".
Keep it under 20 words and avoid abbreviations.
"""

SESSION2 = """# Sesión 2 – El árbol de problemas

## 2.1 Qué es

El árbol de problemas es un diagrama que ordena un problema en tres niveles:
las causas (raíces), el problema central (tronco) y los efectos (ramas).

## 2.2 Cómo se construye

1. Escribe el problema central en una frase negativa y concreta.
2. Pregunta "¿por qué ocurre?" para encontrar las causas directas e indirectas.
3. Pregunta "¿qué provoca?" para encontrar los efectos.
4. Revisa que cada causa sea verificable con datos.

## 2.3 Errores comunes

- Escribir una solución como problema ("falta de un software").
- Mezclar causas y efectos en el mismo nivel.
- Poner más de un problema central.

## 2.4 Del árbol a los objetivos

Cada causa del árbol se convierte en un objetivo específico cuando se escribe en
positivo. El problema central se convierte en el objetivo general.
"""

SESSION3 = [  # (heading, paragraphs) → docx
    ("Session 3 – Objectives and hypotheses", []),
    ("3.1 The general objective", [
        "The general objective states what the study will achieve. It starts with a verb in the "
        "infinitive (to reduce, to describe, to compare) and answers the central problem.",
    ]),
    ("3.2 Specific objectives", [
        "Specific objectives are the steps that reach the general objective. Write two to four. "
        "Each one comes from a cause in the problem tree and must be measurable.",
    ]),
    ("3.3 Hypotheses", [
        "A hypothesis is a testable answer to the research question. It links an independent "
        "variable to a dependent variable, for example: 'A daily picking list reduces order "
        "delays by at least 20%'.",
        "Descriptive studies may not need a hypothesis. Explanatory studies always do.",
    ]),
]

SESSION4 = [  # slides → pptx
    ("Session 4 – Variables and indicators", ["RW-101 Research Workshop", "Week 8"]),
    ("What is a variable?", ["A feature that changes and can be measured",
                             "Independent variable: the cause you change",
                             "Dependent variable: the effect you measure"]),
    ("From variable to indicator", ["Dimension: a part of the variable",
                                    "Indicator: a number that shows the dimension",
                                    "Example: order delay → minutes late per order"]),
    ("The operationalization table", ["Columns: variable, dimension, indicator, tool",
                                      "Every indicator needs a data source",
                                      "Check that the unit of measure is clear"]),
]

SESSION5 = [  # pages → pdf
    ["Session 5 - Research methods and sampling",
     "",
     "5.1 Approach",
     "Quantitative studies measure with numbers; qualitative studies explore",
     "meanings with interviews. Mixed studies use both.",
     "",
     "5.2 Design",
     "Experimental designs change a variable on purpose. Non-experimental",
     "designs observe what already happens, at one time or over time."],
    ["5.3 Population and sample",
     "The population is the whole group you study. The sample is the part you",
     "actually measure. A random sample gives every member the same chance.",
     "",
     "5.4 Sample size",
     "For a large population, 95% confidence and a 5% margin of error need",
     "about 385 people. Small populations need fewer.",
     "",
     "5.5 Surveys",
     "Use short, clear questions and one idea per question. Test the survey",
     "with five people before you send it."],
]

SESSION6 = """# Session 6 – Citing sources (APA 7)

## 6.1 Why we cite

Citing shows where an idea comes from, lets readers check it and avoids plagiarism.

## 6.2 In-text citations

Use the author's last name and the year: (Example, 2024). For a direct quote, add
the page: (Example, 2024, p. 15). Two authors: (Example & Sample, 2023).

## 6.3 Reference list

Order the list by the first author's last name. A book looks like this:
Example, A. (2024). *Small research projects*. Invented Press.

## 6.4 Common mistakes

- A citation in the text with no entry in the reference list.
- An entry in the list that is never cited.
- Missing year or page for quotes.
"""

# (uid, summary, kind tag, start, end-or-None, description)
EVENTS = [
    ("rw101-e1", "Research topic form closes", "due", "20260914T235900", "20260907T080000",
     "Fill in the research topic form (E1)."),
    ("rw101-e2", "Problem tree closes", "due", "20260928T235900", "20260921T080000",
     "Upload your problem tree (E2)."),
    ("rw101-e3", "Partial exam", "course", "20261019T100000", None, "Partial exam (E3): weeks 1-6."),
    ("rw101-e4", "Objectives and hypotheses closes", "due", "20261026T235900", "20261019T080000",
     "Upload your objectives and hypotheses (E4)."),
    ("rw101-e5", "Oral presentation of the research topic", "course", "20261102T100000", None,
     "Oral presentation (E5), 7 minutes per group."),
    ("rw101-e6", "Survey draft closes", "due", "20261116T235900", "20261109T080000",
     "Upload your survey draft (E6)."),
    ("rw101-e7", "Final exam", "course", "20261214T100000", None, "Final exam (E7): weeks 8-14."),
    ("rw101-e8", "Final report closes", "due", "20261218T235900", "20261207T080000",
     "Upload the final research proposal (E8)."),
]


def _ics(events: list[tuple]) -> str:
    lines = ["BEGIN:VCALENDAR", "METHOD:PUBLISH", "PRODID:-//Example University//Moodle//EN", "VERSION:2.0"]
    for uid, summary, tag, start, opens, desc in events:
        lines += ["BEGIN:VEVENT", f"UID:{uid}@moodle.example.edu", f"SUMMARY:{summary}",
                  f"DESCRIPTION:{desc}", "CLASS:PUBLIC", "LAST-MODIFIED:20260901T080000Z",
                  "DTSTAMP:20260901T080000Z", f"DTSTART;TZID=America/Lima:{start}",
                  f"DTEND;TZID=America/Lima:{start}", f"CATEGORIES:{COURSE}",
                  f"X-MOODLE-EVENTTYPE:{tag}"]
        if opens:
            lines.append(f"X-MOODLE-OPENS;TZID=America/Lima:{opens}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def _freeze_zip(data: bytes) -> bytes:
    """Rewrite an Office zip with fixed timestamps so every run is byte-identical."""
    src = zipfile.ZipFile(io.BytesIO(data))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            fixed = zipfile.ZipInfo(info.filename, date_time=FIXED.timetuple()[:6])
            fixed.compress_type = zipfile.ZIP_DEFLATED
            fixed.external_attr = 0o644 << 16
            dst.writestr(fixed, src.read(info.filename))
    return out.getvalue()


def _docx(sections: list[tuple[str, list[str]]]) -> bytes:
    from docx import Document

    doc = Document()
    for i, (heading, paragraphs) in enumerate(sections):
        doc.add_heading(heading, level=0 if i == 0 else 1)
        for p in paragraphs:
            doc.add_paragraph(p)
    cp = doc.core_properties
    cp.author = cp.last_modified_by = "RW-101 sample"
    cp.created = cp.modified = FIXED
    cp.revision = 1
    buf = io.BytesIO()
    doc.save(buf)
    return _freeze_zip(buf.getvalue())


def _pptx(slides: list[tuple[str, list[str]]]) -> bytes:
    from pptx import Presentation

    prs = Presentation()
    for i, (title, bullets) in enumerate(slides):
        slide = prs.slides.add_slide(prs.slide_layouts[0 if i == 0 else 1])
        slide.shapes.title.text = title
        body = slide.placeholders[1].text_frame
        body.text = bullets[0]
        for b in bullets[1:]:
            body.add_paragraph().text = b
    cp = prs.core_properties
    cp.author = cp.last_modified_by = "RW-101 sample"
    cp.created = cp.modified = FIXED
    cp.revision = 1
    buf = io.BytesIO()
    prs.save(buf)
    return _freeze_zip(buf.getvalue())


def _pdf(pages: list[list[str]]) -> bytes:
    """A small, valid PDF with one text block per page (Helvetica, no extra library)."""
    def esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    objects: list[bytes] = []
    n_pages = len(pages)
    font_id = 3 + 2 * n_pages
    kids = " ".join(f"{3 + 2 * i} 0 R" for i in range(n_pages))
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {n_pages} >>".encode())
    for i, lines in enumerate(pages):
        body = "BT /F1 12 Tf 15 TL 60 780 Td " + " ".join(f"({esc(t)}) Tj T*" for t in lines) + " ET"
        stream = body.encode("latin-1")
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {4 + 2 * i} 0 R "
                       f"/Resources << /Font << /F1 {font_id} 0 R >> >> >>".encode())
        objects.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for n, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % n + obj + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


def build_sample(out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    files = {
        "syllabus.md": SYLLABUS.encode(),
        "session01_research_topic.md": SESSION1.encode(),
        "session02_arbol_de_problemas.md": SESSION2.encode(),
        "session03_objectives_hypotheses.docx": _docx(SESSION3),
        "session04_variables_indicators.pptx": _pptx(SESSION4),
        "session05_methods_sampling.pdf": _pdf(SESSION5),
        "session06_citing_sources.md": SESSION6.encode(),
        "calendar.ics": _ics(EVENTS).encode(),
        "course.json": (b'{\n  "code": "RW-101",\n  "name": "Research Workshop",\n'
                        b'  "demo_today": "2026-10-12"\n}\n'),
    }
    written = []
    for name, data in files.items():
        (out / name).write_bytes(data)
        written.append(out / name)
    return written


def build_broken(out: Path) -> list[Path]:
    """Files that must give a clear error, never a crash."""
    out.mkdir(parents=True, exist_ok=True)
    bad_ics = _ics(EVENTS[:2]).replace("DTSTART;TZID=America/Lima:20260928T235900",
                                       "DTSTART;TZID=America/Lima:2026-13-45")
    files = {
        "empty.pdf": b"",
        "not_really.pdf": b"MZ\x90\x00 this is a program, not a PDF",
        "broken.docx": b"PK\x03\x04 cut off",
        "bad_date.ics": bad_ics.encode(),
        "notes.exe": b"MZ\x90\x00",
    }
    written = []
    for name, data in files.items():
        (out / name).write_bytes(data)
        written.append(out / name)
    return written


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=ROOT / "sample_data")
    ap.add_argument("--broken", type=Path, default=ROOT / "tests" / "data")
    a = ap.parse_args(argv)
    sample = build_sample(a.out)
    broken = build_broken(a.broken)
    print(f"Sample course: {len(sample)} files in {a.out.name}/")
    where = a.broken.relative_to(ROOT) if a.broken.is_relative_to(ROOT) else a.broken.name
    print(f"Broken test files: {len(broken)} files in {where}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

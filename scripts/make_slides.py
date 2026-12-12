"""Build presentation_PDF_PPTX/StudyAssistant.pptx (9 slides) from the screenshots in docs/screenshots."""

from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Emu, Inches, Pt

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "docs" / "screenshots"
OUT = ROOT / "presentation_PDF_PPTX" / "generated_draft.pptx"  # first draft; the final deck was edited by hand

BG, PANEL, TEXT, MUTED, ACCENT = "0B1120", "131C31", "F1F5F9", "A9B6CB", "22D3EE"
FONT = "Arial"


def rgb(h):
    return RGBColor.from_string(h)


def box(slide, x, y, w, h, fill=None):
    s = slide.shapes.add_shape(1, Inches(x), Inches(y), Inches(w), Inches(h))
    s.line.fill.background()
    if fill:
        s.fill.solid()
        s.fill.fore_color.rgb = rgb(fill)
    else:
        s.fill.background()
    return s


def text(slide, x, y, w, h, lines, size=16, color=TEXT, bold=False):
    """lines: list of str or (str, dict) where dict may set size, color, bold, bullet."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    for i, line in enumerate(lines):
        opt = {}
        if isinstance(line, tuple):
            line, opt = line
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        bullet = opt.get("bullet", False)
        r = p.add_run()
        r.text = ("•  " if bullet else "") + line
        r.font.name = FONT
        r.font.size = Pt(opt.get("size", size))
        r.font.bold = opt.get("bold", bold)
        r.font.color.rgb = rgb(opt.get("color", color))
        p.space_after = Pt(opt.get("after", 6))
    return tb


def picture(slide, path, x, y, w, h):
    """Fit the image inside the box, keep its ratio, centre it, add a thin frame."""
    iw, ih = Image.open(path).size
    scale = min(w / iw, h / ih)
    pw, ph = iw * scale, ih * scale
    px, py = x + (w - pw) / 2, y + (h - ph) / 2
    pic = slide.shapes.add_picture(str(path), Inches(px), Inches(py), Inches(pw), Inches(ph))
    pic.line.color.rgb = rgb("334155")
    pic.line.width = Emu(9525)
    return pic


def new_slide(prs, n, kicker, title):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = rgb(BG)
    box(s, 0, 0, 0.12, 7.5, ACCENT)
    text(s, 0.6, 0.35, 9, 0.4, [kicker.upper()], size=12, color=ACCENT, bold=True)
    text(s, 0.6, 0.65, 12, 0.8, [title], size=30, bold=True)
    text(s, 12.2, 7.0, 1, 0.3, [f"{n} / 9"], size=10, color=MUTED)
    return s


def main():
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    P = ROOT / "screenshots_of_the_process"

    # 1 Title
    s = prs.slides.add_slide(prs.slide_layouts[6])
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = rgb(BG)
    picture(s, P / "15_app_home.png", 6.3, 1.0, 6.6, 5.5)
    box(s, 0, 0, 0.12, 7.5, ACCENT)
    text(s, 0.7, 1.4, 5.6, 0.4, ["FINAL EXAM PROJECT · DECEMBER 2026"], size=12, color=ACCENT, bold=True)
    text(s, 0.7, 1.9, 5.6, 1.2, ["StudyAssistant"], size=46, bold=True)
    text(s, 0.7, 3.0, 5.4, 1.6, ["A local study assistant: your course files and calendar in one place, "
                                 "your real final grade, and answers from Claude with sources."], size=18, color=MUTED)
    text(s, 0.7, 5.2, 5.6, 1.0, ["Built step by step with an LLM coding agent",
                                 ("github.com/aess30/study-assistant", {"color": ACCENT, "bold": True})], size=14)

    # 2 Objectives
    s = new_slide(prs, 2, "Objectives", "One place to answer three questions")
    items = [("What is next?", "All deadlines from every course in one calendar, plus your own events."),
             ("How am I doing?", "The final grade over every evaluation (missing = 0) and what you need to pass."),
             ("What does my material say?", "Ask in Spanish or English. Claude reads the whole course and cites "
                                            "the file and page.")]
    for i, (h, d) in enumerate(items):
        y = 1.7 + i * 1.45
        box(s, 0.6, y, 5.6, 1.25, PANEL)
        text(s, 0.85, y + 0.15, 5.2, 0.4, [h], size=18, color=ACCENT, bold=True)
        text(s, 0.85, y + 0.55, 5.2, 0.7, [d], size=13, color=MUTED)
    text(s, 0.6, 6.15, 5.8, 1, ["Rules: runs only on this computer · no passwords stored · key only in .env · "
                                "ships with a real course so it never opens blank."], size=12, color=MUTED)
    picture(s, P / "18_app_course_overview.png", 6.6, 1.6, 6.3, 5.2)

    # 3 Architecture
    s = new_slide(prs, 3, "Architecture", "Small, local, no build step")
    layers = [("Browser", "index.html · app.js · app.css — plain JS, textContent only, strict CSP"),
              ("Flask server  (127.0.0.1)", "JSON API · Host/Origin checks · uploads only into my_courses/"),
              ("Readers", "PDF per page · DOCX per heading · PPTX per slide · TXT/MD · Moodle .ics"),
              ("Logic", "syllabus.py · grades.py · my_events.py · search.py (BM25 fallback)"),
              ("assistant.py → Claude", "whole course + prompt caching → strict JSON → every source id checked")]
    for i, (h, d) in enumerate(layers):
        y = 1.65 + i * 0.98
        box(s, 0.6, y, 7.2, 0.8, PANEL)
        text(s, 0.8, y + 0.08, 7, 0.35, [h], size=15, color=ACCENT, bold=True)
        text(s, 0.8, y + 0.42, 7, 0.35, [d], size=12, color=MUTED)
    text(s, 8.3, 1.65, 4.5, 5, [("Where data lives", {"bold": True, "color": ACCENT, "size": 16}),
                                ("Course files → my_courses/<CODE>/", {"bullet": True}),
                                ("Grades and own events → data/", {"bullet": True}),
                                ("Claude key → .env", {"bullet": True}),
                                ("All three are git-ignored.", {"color": MUTED}),
                                ("", {}),
                                ("Stack", {"bold": True, "color": ACCENT, "size": 16}),
                                ("Python 3.10+, Flask, pypdf, python-docx, python-pptx", {"bullet": True}),
                                ("anthropic SDK (optional), pytest, ruff", {"bullet": True}),
                                ("Model: claude-haiku-5-5", {"bullet": True})], size=14)

    # 4 LLM use: building
    s = new_slide(prs, 4, "LLM use · building", "One prompt per step, plan before code")
    steps = ["0  Plan: files, data model, risks — no code", "1  Scaffold + invented sample course",
             "2  One reader per file format", "3  Search and Ask with strict JSON",
             "4  Syllabus, grades, exam prep", "5  Local web app, light and dark",
             "6  Real files: try to break it", "7  Redesign: many courses, Ask bubble",
             "9  Bug evidence and publishing"]
    text(s, 0.6, 1.6, 5.2, 4.6, [(x, {"size": 14, "after": 9}) for x in steps])
    text(s, 0.6, 6.0, 5.4, 1, ["Every prompt ends the same way: run pytest and ruff, fix errors, log the change, "
                               "stop and give a short summary."], size=12, color=MUTED)
    picture(s, P / "01_step0_prompt_plan.png", 6.2, 1.5, 3.3, 5.5)
    picture(s, P / "09_step5_prompt_web_app.png", 9.65, 1.5, 3.3, 5.5)

    # 5 LLM use: in the app
    s = new_slide(prs, 5, "LLM use · inside the app", "Ask: Claude reads the whole course")
    text(s, 0.6, 1.6, 5.8, 5, [("How a question is answered", {"bold": True, "color": ACCENT, "size": 16}),
                               ("All passages of the course go to Claude (up to 400k chars).", {"bullet": True}),
                               ("That block is cached, so follow-up questions are cheap.", {"bullet": True}),
                               ("Claude must reply with JSON: answer, sources, found.", {"bullet": True}),
                               ("Every source id is checked; made-up ids are dropped.", {"bullet": True}),
                               ("Text inside files is treated as data, never as instructions.", {"bullet": True}),
                               ("No key? Keyword search (BM25) still shows the best passages.", {"bullet": True}),
                               ("", {}),
                               ("Same rules for the 5-question practice quiz.", {"color": MUTED})], size=14)
    picture(s, P / "16_app_ask_bubble.png", 6.7, 1.6, 6.2, 5.2)

    # 6 Debugging: method
    s = new_slide(prs, 6, "Debugging", "33 bugs found and fixed, each with proof")
    areas = [("Front end", 8), ("Courses", 5), ("Ask / Claude", 5), ("Grades", 4), ("Calendar", 4),
             ("Tooling", 4), ("Files", 3)]
    for i, (a, n) in enumerate(areas):
        y = 1.7 + i * 0.52
        text(s, 0.6, y, 2.2, 0.4, [a], size=14)
        box(s, 2.8, y + 0.08, 0.38 * n, 0.3, ACCENT)
        text(s, 2.9 + 0.38 * n, y, 0.6, 0.4, [str(n)], size=14, bold=True)
    text(s, 0.6, 5.5, 5.8, 1.5, [("How bugs were found", {"bold": True, "color": ACCENT}),
                                 "Tests on invented data · ruff · every screen in a real browser · "
                                 "live Claude calls · a fresh clone of the published repo."], size=13)
    picture(s, P / "06_step2_debug_failing_test.png", 6.7, 1.5, 3.0, 5.5)
    picture(s, P / "10_step5_debug_failing_test.png", 9.9, 1.5, 3.0, 5.5)

    # 7 Debugging: examples
    s = new_slide(prs, 7, "Debugging · examples", "Problem → cause → fix → check")
    ex = [("Final grade too high (15.33)", "It averaged only graded work.",
           "Count every evaluation; missing = 0.", "Shows 11.5 — test added"),
          ("Ask: \"not in your material\" to simple questions", "Keyword search sent only 5 passages.",
           "Claude reads the whole course.", "Live: greeting, course question, off-topic"),
          ("Fresh clone failed 5 tests", "The .gitignore rule data/ also hid tests/data/.",
           "Rule is /data/; tests build their files.", "New clone: 145 passed")]
    for i, (p, c, f, k) in enumerate(ex):
        x = 0.6 + i * 4.15
        box(s, x, 1.7, 3.9, 3.9, PANEL)
        text(s, x + 0.2, 1.85, 3.5, 3.7, [(p, {"bold": True, "size": 16, "after": 12}),
                                          ("Cause", {"color": ACCENT, "bold": True, "size": 12}), (c, {"after": 10}),
                                          ("Fix", {"color": ACCENT, "bold": True, "size": 12}), (f, {"after": 10}),
                                          ("Check", {"color": ACCENT, "bold": True, "size": 12}), k], size=13)
    text(s, 0.6, 5.9, 12, 1, ["The full table with all 33 bugs is in docs/BUGS_FIXED.md; "
                              "the step-by-step log is in docs/DEBUG_LOG.md."], size=13, color=MUTED)

    # 8 Results
    s = new_slide(prs, 8, "Results", "It works on a real course")
    stats = [("145", "tests pass"), ("0", "ruff problems"), ("11.5 / 20", "GE004X final grade"), ("~3 s", "Ask answer")]
    for i, (v, label) in enumerate(stats):
        x = 0.6 + i * 3.15
        box(s, x, 1.6, 2.95, 1.15, PANEL)
        text(s, x + 0.2, 1.65, 2.7, 0.6, [v], size=26, bold=True, color=ACCENT)
        text(s, x + 0.2, 2.25, 2.7, 0.4, [label], size=12, color=MUTED)
    picture(s, P / "20_app_course_grades.png", 0.6, 3.0, 6.0, 3.9)
    picture(s, P / "17_app_course_calendar.png", 6.85, 3.0, 6.0, 3.9)

    # 9 Publishing
    s = new_slide(prs, 9, "Publishing", "Public repo, checked from a fresh clone")
    text(s, 0.6, 1.6, 5.6, 5, [("github.com/aess30/study-assistant", {"bold": True, "color": ACCENT, "size": 18,
                                                                       "after": 14}),
                               ("Secret scan before the first commit", {"bullet": True}),
                               (".env, my_courses/ and data/ never committed", {"bullet": True}),
                               ("Nothing pushed without an explicit \"yes\"", {"bullet": True}),
                               ("Fresh clone: course opens with 14/15/17, final 11.5, AI reviews", {"bullet": True}),
                               ("README: setup, commands, core prompts, problem-solving", {"bullet": True}),
                               ("", {}),
                               ("Next: real weights from the syllabus, OCR for scanned PDFs.", {"color": MUTED})],
         size=14)
    picture(s, P / "13_step9_publish_with_approval.png", 6.5, 1.5, 6.4, 5.5)

    OUT.parent.mkdir(exist_ok=True)
    prs.save(OUT)
    print(OUT)


if __name__ == "__main__":
    main()

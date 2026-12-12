# Prompt: multi-course redesign, bug fixes and deeper Claude use

Paste this to the coding agent. Same rules as before: simple English, tests after every part,
one line per fix in docs/DEBUG_LOG.md, screenshots of each new screen (light and dark),
no real data outside default_course/, never store keys outside .env.

---

Redesign StudyAssistant into a multi-course app, fix the bugs below, and use Claude in more places.
Work in the parts below, in order. After each part: run `pytest -q` and `ruff check .`, open the app,
and check the screen yourself.

## Part 1 – Bugs

1. **Final grade ignores ungraded evaluations.** With 3 of 4 grades entered, "average" shows the mean of the
   3 grades. The syllabus says the course has 4 evaluations, so the main number must be the weighted grade
   over ALL evaluations: `sum(grade × weight) / 100`, where a missing grade counts as 0 for now.
   Show it as "Current final grade (out of 20)". Keep "Average of graded work" as a smaller second line.
   Add tests: 3 of 4 graded (25% each: 14, 15, 17, none) → final 11.5, average 15.33.
2. **Saving grades does not update other screens.** After Save, Home still shows the old numbers.
   After any change (save grades, upload, remove a file, add an event), reload the shared state once and
   re-draw every view from it. Add a test that /api/state returns the new grades right after a save.

## Part 2 – Courses (new structure)

3. Support several courses. Each course is one folder in `my_courses/<CODE>/` with its files, its
   `course.json` (code, name, color) and its own grades in `data/grades.json` (key = course code).
   On first run, copy `default_course/` into `my_courses/GE004X/` (as today, once only).
4. API: `GET /api/courses`, `POST /api/courses` (code + name; validate: letters, digits, dash, 2–12 chars),
   `DELETE /api/courses/<code>` (asks to confirm in the UI; moves the folder to `my_courses/.trash/`, never
   deletes for good). All other endpoints take the course code: `/api/courses/<code>/state`, `/upload`, ...
5. Migrate old single-course data (files loose in `my_courses/`) into a course folder on start-up.

## Part 3 – Layout

6. **Top level** (left menu): only **Home**, **Calendar** (all courses) and **Grades** (all courses),
   then a "My courses" list with one link per course, a "+ Add course" button and a remove (✕) per course.
7. **Home**: one card per course: code, name, color dot, current final grade, next activity with days left,
   and a red/green progress bar of evaluations taken. At the top: the overall weighted average of all courses
   (each course weighted by its credits from course.json; equal if missing).
8. **Course page** (`#course/<CODE>`), with tabs: **Overview**, **Material**, **Calendar**, **Exam prep**, **Grades**.
   - Overview: what the course is, next 3 deadlines, grade so far.
   - Material: the list of uploaded files (name, type, size, date, ✕ remove) and the upload drop zone.
9. **Ask bubble**: on every course page, a round floating button at the bottom right ("Ask about <CODE>").
   It opens a medium chat panel (about 420×560 px, closes with Esc or ✕) that asks only that course's
   material and shows sources as chips. The chat history stays while you move between tabs of the course.
   Remove the old Ask page.

## Part 4 – Calendar: add events with an AI summary

10. Calendar (global and per course) gets a "+ Add activity" button: course, title, type
    (delivery/exam/presentation/class/other), opens, due date and time, and a free-text "What is asked".
    Save to `my_courses/<CODE>/events.json`. Allow edit and delete of added events (not of .ics events).
11. When an activity is added, call Claude once with the activity and the most relevant course passages,
    and store a short summary (max 80 words): what is asked, what to deliver, what to study.
    Show it in a text box on the event (click an event to open it), with an "Ask the AI for more detail"
    button that opens the Ask bubble with a prepared question. Without a key, store a keyword-only summary
    and say so.

## Part 5 – Exam prep, filled in from the start

12. Exam prep lists every evaluation of the course at once (no "generate" button needed):
    **red** = still to take, **green** = already taken. The color is set automatically from the date
    (today > date → taken). Each item shows: AI summary of what it covers and what is required,
    suggested study material (files of the course that match its weeks), and the "Ask the AI" button.
13. When a file is uploaded to a course, refresh those summaries with Claude (one call per evaluation whose
    weeks the new file touches). Store them in `my_courses/<CODE>/evaluations.json` with a time stamp,
    so they are not made again on every page load. Show "Updated with AI on <date>".
14. The practice quiz stays, as a button inside each red (not yet taken) item.

## Part 6 – Grades

15. Course Grades tab: the weighted final grade over all evaluations of the system (Part 1), status, and
    what you need in the rest. Saving updates Home, the course page and the global Grades at once.
16. Global Grades page: one row per course with its final grade and status, and the overall average.

## Claude use – rules

- Model from STUDY_LLM_MODEL (default claude-haiku-5-5). Short prompts, strict JSON answers, only the
  ids of passages sent are accepted; answers in English.
- Cache every summary on disk; never call Claude on page load. Show token use in the server log.
- Clear messages on no key, timeout and rate limit; the app must keep working without a key.

## Done when

- All tests pass (old + new: multi-course, migration, final grade, add event, summary cache, delete to trash).
- Screenshots in docs/screenshots/step8_*: home, course overview, material, calendar with an added event and
  its summary, exam prep red/green, grades, ask bubble open — light and dark.
- README "Features" and docs/PROMPT_LOG.md updated with this prompt.

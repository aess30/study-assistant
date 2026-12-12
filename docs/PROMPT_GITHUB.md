# Prompt: bug-fix evidence + publish StudyAssistant to GitHub

Paste everything below the line to the coding agent.

---

Step 9 – Write the bug-fix evidence, then publish the project to GitHub.

## Part A – Compact every bug we found into one evidence page

The goal: one clear page that a screenshot can show, proving that problems were found, understood and fixed.

1. Read `docs/DEBUG_LOG.md` (table + dated lines) and `docs/PROMPT_LOG.md`. Collect every problem found while
   building the app, including these from the redesign:
   - Final grade averaged only the graded work (14, 15, 17 → 15.33) instead of all evaluations (→ 11.5).
   - Saving grades did not update Home and the other screens.
   - The default course was duplicated in `my_courses/` (two copies of GE004X).
   - After the multi-course API, the old front end still called removed endpoints (`/api/state`).
   - The browser kept the old CSS until a hard reload.
   - Ask answered "Not in your course material" to a greeting or any question the keyword search (RAG,
     top 5 passages) missed → now the whole course is sent to Claude with prompt caching.
   - Course events could be deleted by mistake → only your own events (★) can be removed; the API returns 403
     for course events.
   - A fresh clone opened with no grades (they lived in the git-ignored `data/`) → grades now ship in
     `default_course/grades.json` and load on the first run.
   - Low contrast text over a busy background → dark shade behind the hero text, white text, AAA contrast.
2. Create `docs/BUGS_FIXED.md` in simple English:
   - A short intro: how bugs were found (tests, ruff, browser checks, live Claude calls) and the final result
     (number of tests passing, `ruff check .` clean).
   - ONE table, newest first, grouped by area (Grades, Courses, Ask / Claude, Calendar, Front end, Files,
     Security, Tooling): `# | Area | Problem (what the user saw) | Cause | Fix | How it was checked`.
   - "How it was checked" names the test (e.g. `test_final_grade_counts_every_evaluation`), a browser check or
     a live call.
   - Keep each cell to one short sentence. No secrets, no real names, no student codes.
   - End with a "Totals" line: bugs fixed per area.
3. Turn `docs/DEBUG_LOG.md` into a clean table only (move the dated lines into rows), and link to
   `BUGS_FIXED.md` from the README section "Problem-solving process".
4. Run `pytest -q` and `ruff check .`, and put the real numbers in the intro of `BUGS_FIXED.md`.
5. Take the evidence screenshots and save them in `docs/screenshots/`:
   - `bugs_fixed.png`: `BUGS_FIXED.md` rendered (open it in the browser preview or on GitHub).
   - `tests_passing.png`: the terminal with `pytest -q` and `ruff check .` both green.
   - `app_home.png`, `app_grades.png`, `app_ask.png`: the app showing the fixed behaviour
     (final grade 11.5, Save updates Home, Ask bubble answering with sources).

## Part B – Publish to GitHub

Before anything:
1. Run `pytest -q` and `ruff check .`. Stop if anything fails.
2. Run `git init` (if needed) and `git status --ignored`. Show me the files that WILL be committed and the
   ones that are ignored. These must NEVER be committed: `.env`, `my_courses/` (except its README.md),
   `data/`, `output/`, `.venv/`, caches.
3. Search the files to commit for secrets: `sk-ant-`, `api_key=`, `password`, `token`, private calendar links
   (`/calendar/export_execute.php`). Stop and tell me if anything is found.
4. `default_course/` (GE004X: files, AI reviews, `grades.json`) IS committed on purpose: it is the course
   shipped with the app, so the evaluator never sees a blank app. Confirm it holds no classmates' names or
   student codes. `study_assistant/web/fonts/` (OFL fonts + licences) is also committed.

Then:
5. Make the first commit: "StudyAssistant: local study assistant for course files", with the co-author line.
6. Create a PUBLIC repo named `study-assistant` with `gh repo create`
   (description: "Local study assistant: course files + calendar, Claude answers with sources").
   Ask me before creating it and before pushing.
7. Push `main`. Add topics: python, flask, claude, study, moodle.
8. If the repo must be private instead, add `king-wss` as a collaborator with read access.
9. Open the repo page and check: README renders, `docs/BUGS_FIXED.md` renders, screenshots show,
   `requirements.txt` is there.
10. Fresh-clone test: clone the repo into a temporary folder, install, run the app, and confirm GE004X opens
    with grades 14 / 15 / 17, final 11.5 and the AI reviews. Then delete the temporary folder.
11. Give me the final repo URL to submit.

Rules: never push without my "yes"; never commit `.env`, `my_courses/` or `data/`; no force-push;
answer me in Spanish, write the repo files in simple English.

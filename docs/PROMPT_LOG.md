# Prompt log

The prompts given to the coding agent, in order, with what came out.

## Step 0 – Plan first, no code
Asked for: folder structure, data model, screens, commands, sample data and a plan up to the presentation; at most 3 questions.
Result: plan approved. Answers: grades 0–20, pass mark 10; Ask and quizzes answer in English; the Claude key is added later, so everything must work without it.

## Step 1 – Scaffold and sample data
Asked for: package skeleton (models, config, `check`), pyproject, requirements, .env.example, .gitignore, MIT license, a repeatable generator for the invented course RW-101, broken files for tests, first tests, logs.
Result: 15 tests pass, ruff clean, `study-assistant check` shows 0 problems and 2 warnings (no .env, no key). Two small bugs fixed (see DEBUG_LOG).

## Step 2 – Readers
Asked for: one reader per format (PDF per page, DOCX per heading, PPTX per slide with notes, TXT/MD per heading, ICS events with type from Moodle type and title words), stable chunk ids, clear errors for bad files, `study-assistant ingest <folder>`.
Result: 46 tests pass, ruff clean. Sample course: 8 of 8 files, 25 chunks, 8 events. Broken files: 3 clear errors, 1 skipped type, 1 bad event skipped with a warning.

## Step 3 – Search and Ask
Asked for: BM25 search (accent-insensitive, Spanish and English), Ask with strict JSON from Claude, source check, "Not in your course material", one clear message per error, `--dry-run`, `study-assistant ask`, tests with a fake client.
Result: 72 tests pass, ruff clean, no real API calls. Without a key, Ask shows the best passages with sources. Unknown source ids are dropped; a question with no match never calls Claude.

## Step 4 – Syllabus, grades and exam prep
Asked for: syllabus evaluation table and topics by week, matched to the calendar; grade maths in pure code (0–20, pass 10, current average, best and worst final, average needed, "already passed" / "cannot reach it"); next exam with its topics and a 5-question quiz from Claude with checked sources; `grades` and `prep` commands with `--dry-run`.
Result: 95 tests pass, ruff clean. Sample: E1=16 and E2=12 give 13.33 now and 9.41 needed in the remaining 85%. Next exam (Partial exam, 7 days) covers weeks 1–6, with 11 passages from 3 files; the quiz is skipped without a key.

## Step 5 – Web app
Asked for: Flask server on localhost, six screens (Home, Upload, Calendar with heat map, Ask, Exam prep, Grades), light and dark mode, safe file names, no HTML injection, uploads only from this computer, no maths in JavaScript, API tests, screenshots of every screen.
Result: 110 tests pass, ruff clean. Security: listens on 127.0.0.1 only, rejects other hosts and origins, strict Content-Security-Policy, all file text shown with textContent. Bad uploads are checked by the readers and never saved. Screenshots: docs/screenshots/step5_*.

## Step 6 – Real files test
Asked for: run everything on my real course files (never copying their content into the repo), try every screen in the browser including upload and remove, fix problems with tests on invented data, then try to break it on purpose.
Result: the real calendar export was empty (an export setting, not a bug), plus 7 bugs fixed (see DEBUG_LOG). Upload, wrong type, empty calendar and remove were tried in a real browser. New tests cover huge files, wrong types, empty .ics, odd names (accents, emoji, very long), long and strange questions and bad API bodies. The real text summaries were not available yet.

## Step 7 – Redesign and fixes (docs/PROMPT_REDESIGN.md)
Asked for: final grade over all evaluations (missing = 0), Save updates every screen, many courses with add/remove, Home cards, course tabs, an Ask bubble, own calendar events, a high-contrast design, and Ask that reads the whole course instead of keyword search.
Result: 145 tests pass, ruff clean. GE004X shows 11.5 (14/15/17, E4 missing). Claude answers greetings and course questions with sources. The shipped course now includes its grades and AI reviews.

## Step 9 – Evidence and publishing (docs/PROMPT_GITHUB.md)
Asked for: one page with every bug, its cause, fix and check; screenshots; secret scan; public repo; fresh-clone test.
Result: docs/BUGS_FIXED.md (33 bugs). Published at github.com/aess30/study-assistant. The fresh-clone test found one more bug (a .gitignore rule hid the test files), fixed and pushed.

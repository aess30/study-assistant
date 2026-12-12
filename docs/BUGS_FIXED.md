# Bugs found and fixed

StudyAssistant was built with an LLM coding agent. Bugs were found in four ways:

- **Automated tests:** `pytest`, with fake Claude clients and invented sample data.
- **Lint:** `ruff check .`.
- **Browser checks:** every screen was tried in a real browser, in light and dark mode.
- **Live calls:** real questions were sent to Claude with the shipped course.

Each fix has a test or a recorded check.

**Final result:** 145 tests pass (also in a fresh clone), `ruff check .` is clean, and a fresh install opens with the course, grades and AI reviews.

| # | Area | Problem (what the user saw) | Cause | Fix | How it was checked |
|---|---|---|---|---|---|
| 1 | Grades | The final grade showed 15.33 when E4 was still missing. | It averaged only the graded work. | The final grade counts every evaluation and a missing grade counts as 0 (11.5); the average of graded work is shown as a second number. | `test_final_grade_counts_every_evaluation` |
| 2 | Grades | Saving grades did not change Home or the other screens. | Each screen kept its own old copy of the data. | After any save, upload or delete, the app reloads all data and redraws every screen. | `test_save_shows_up_everywhere` + browser |
| 3 | Grades | A fresh clone opened with no grades. | Grades lived only in `data/`, which git ignores. | Grades ship in `default_course/grades.json` and load on the first run, never over existing grades. | `test_fresh_install_ships_course_grades_and_reviews` |
| 4 | Grades | The grades API crashed (500) when the body was a JSON list. | The code called `.get()` on any JSON. | The body must be a JSON object; anything else gets a clear 400. | `test_bad_grade_bodies` |
| 5 | Courses | The default course appeared twice. | The shipped course was copied again next to the user's copy. | One folder per course, and a `.seeded` marker stops a second copy. | `test_default_course_seeds_my_courses` |
| 6 | Courses | Old loose files had no course after the multi-course change. | Files sat directly in `my_courses/`. | On start they move into `my_courses/<CODE>/`. | `test_old_loose_files_move_into_a_course` |
| 7 | Courses | The course was shown as "my_courses – my_courses". | Without `course.json` the folder name was used. | The code comes from the calendar; otherwise "My course" is used. | `test_course_name_comes_from_calendar` |
| 8 | Courses | The label read "My course · My course". | The code and the name were always both shown. | The name is shown once when the two are equal. | Browser |
| 9 | Courses | A README was read as course material. | Ingest read every `.md` file. | Files named README are skipped. | `test_readme_is_not_course_material` |
| 10 | Ask / Claude | "Hello" or simple questions got "Not in your course material". | Keyword search (RAG) sent only the top 5 passages, and none matched. | With a key, the whole course goes to Claude with prompt caching; sources are still checked. | `test_no_rag_claude_reads_every_file` + live calls |
| 11 | Ask / Claude | A greeting showed the warning "no valid source". | Every answer without a source got the warning. | The warning appears only when Claude cites ids that do not exist. | `test_only_fake_sources_warns` + live call |
| 12 | Ask / Claude | English questions missed Spanish notes. | Keyword search needs the same words. | A small English–Spanish glossary was added for course words. | `test_english_question_finds_spanish_notes` |
| 13 | Ask / Claude | The error tests could not start ("No module named httpx"). | SDK 2.x builds its errors on `httpx2`. | The test imports `httpx2`, with a fallback to `httpx`. | `test_api_errors_give_one_clear_message` |
| 14 | Ask / Claude | Without a key, passages came as one raw block of text. | The server joined them into plain text. | Each passage is shown as a quote with a source chip. | `test_ask_and_passage` + browser |
| 15 | Calendar | Course events could be deleted by mistake. | There was no difference between course events and the user's own events. | Only your own events (★) can be removed; the API returns 403 for course events. | `test_own_events_add_and_remove_but_course_events_stay` |
| 16 | Calendar | An empty Moodle export only said "no events". | Moodle exports only the chosen period. | The message explains how to export again with a custom range. | `test_empty_moodle_export_explains_how_to_export` |
| 17 | Calendar | Python warned about an invalid escape in the .ics reader. | A `"\;"` string in the unescape code. | Unescape was rewritten as a loop. | `test_ics_unfold_and_unescape` |
| 18 | Calendar | The CRLF test failed although the file had CRLF. | `read_text()` turns `\r\n` into `\n`. | The test reads the file as bytes. | `test_calendar_has_8_events` |
| 19 | Front end | The app showed errors after the multi-course change. | The front end still called the removed `/api/state`. | `app.js` was rewritten for the per-course API. | Browser, no console errors |
| 20 | Front end | Changes did not show after a restart. | The browser kept the old CSS and JS. | A hard reload, now noted in the README. | Browser |
| 21 | Front end | Text was hard to read over the busy hero background. | White text sat directly on bright colours. | A dark shade sits behind the text, with white text at AAA contrast. | Browser, light and dark |
| 22 | Front end | Inline styles would be blocked. | The app's Content-Security-Policy allows only `app.css`. | Styles are set through `el.style`. | `test_page_and_security_headers` |
| 23 | Front end | One calendar column grew wide. | Long titles set the column's minimum width. | Columns use `minmax(0, 1fr)` and long titles end with "…". | Browser |
| 24 | Front end | The tab title showed the menu icon ("⇪Upload"). | The title used the link text. | Each menu link has a `data-title`. | `test_front_end_details` |
| 25 | Front end | The sidebar broke on narrow windows. | There was no small-screen layout. | Below 960 px the sidebar becomes a top bar. | Browser at 800 px |
| 26 | Front end | Exam prep showed an old exam after files changed. | The prep result was cached in the browser. | The cache is cleared on every reload (the tab was later removed). | Browser |
| 27 | Files | Ingest printed "5 deliverys". | The plural helper only added "s". | `plural()` handles "y" → "ies". | `test_plural` |
| 28 | Files | A damaged PDF gave the wrong message. | The test expected "No text found". | It now says "damaged", which is clearer. | `test_broken_files_give_clear_errors` |
| 29 | Files | The safe file name test failed. | The test input `</b>` contains "/". | The test input was fixed and that case is documented. | `test_upload_safe_names` |
| 30 | Tooling | Ruff E501, B905 and B023. | Long lines, `zip()` without `strict`, and late-bound loop variables. | Lines were wrapped, `strict=True` added, and default arguments used. | `ruff check .` |
| 31 | Tooling | The server did not answer for the first screenshots. | It was started in a shell that ended. | It runs as a background task. | Browser |
| 32 | Tooling | Prep said "topics below" when they were above. | Wrong word in the message. | Changed to "above". | `test_no_key_lists_topics_and_skips_quiz` |
| 33 | Tooling | A fresh clone from GitHub failed 5 tests. | The `.gitignore` rule `data/` also hid `tests/data/` (the broken test files). | The rule is now `/data/`, and the tests generate their broken files when they are missing. | Fresh clone: all tests pass |

**Totals:** Grades 4 · Courses 5 · Ask / Claude 5 · Calendar 4 · Front end 8 · Files 3 · Tooling 4 = **33 bugs fixed**.

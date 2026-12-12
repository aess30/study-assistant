# Debug log

One line per problem: what broke, why, and the fix. Summary with checks: [BUGS_FIXED.md](BUGS_FIXED.md).

| Step | Problem | Cause | Fix |
|---|---|---|---|
| 1 | Test "calendar uses CRLF" failed although the file had CRLF | `read_text()` turns `\r\n` into `\n` | Read the file as bytes in the test |
| 1 | Ruff E501 in the sample generator | One print line was 137 characters | Split it into two lines |
| 2 | Python warned about an invalid escape in the .ics reader | A `"\;"` string in the unescape code and its docstring | Rewrote unescape as a loop and removed escapes from the docstring |
| 2 | Ingest printed "5 deliverys" and "1 calendar events" | The plural helper only added "s" | `plural()` now handles "y" → "ies" and singular counts |
| 2 | Test for a damaged PDF failed | The test expected "No text found"; the reader rightly says "damaged" | Fixed the test, kept the clearer message |
| 3 | Error tests could not start: "No module named httpx" | The Anthropic SDK 2.x builds its errors on `httpx2`, not `httpx` | The test imports `httpx2` and falls back to `httpx` for older SDKs |
| 3 | An English question could miss Spanish notes | Keyword search only matches the same words | Added a small English ↔ Spanish glossary for course words; tested with "problem tree" → "árbol de problemas" |
| 3 | Search test failed although the result was right | The test expected a word that the best section does not contain | The test now checks the document and section instead |
| 3 | Ruff B905 in search | `zip()` without `strict=` | Added `strict=True` |
| 4 | Ruff B023: the table-cell helper did not bind the loop variables | A lambda inside the loop used `row` and `cols` late | Turned it into a small function with `row` and `cols` as default arguments |
| 4 | `prep` said "study the topics below" but the topics are printed above | Wrong word in the message | Changed it to "above" |
| 5 | Calendar: one column grew wide and squeezed the others | Long event titles set the grid column's minimum width | Columns use `minmax(0, 1fr)` and titles end with "…" (full title on hover) |
| 5 | Inline `style="…"` would be blocked by the app's own security policy | The Content-Security-Policy allows only styles from app.css | The JS helper sets styles through `el.style`, which the policy allows |
| 5 | Ask without a key showed passages as one raw block with ids in brackets | The keyword answer was plain text joined by the server | The API returns each passage with its text; the chat shows them as quotes with a source chip |
| 5 | Server did not answer during the first screenshot run | It was started in a shell that ended right away | Ran it as a proper background task |
| 5 | Test for safe file names failed | Test input `</b>` contains "/", which is (correctly) a folder separator | Changed the test input and added a case that documents this |
| 6 | A real Moodle export had no events; the message only said "no events" | Moodle exports only the chosen time period, which can be empty | The message now says how to export again (course + "Custom range") |
| 6 | The private-folder note README.md was read as course material | Ingest read every .md file | Files named README are skipped |
| 6 | Course shown as "my_courses – my_courses" | Without course.json the folder name was used | The course code comes from the calendar (CATEGORIES); else "My course" |
| 6 | Grades API crashed (500) when the body was a JSON list | The code called `.get()` on any JSON | Bodies must be JSON objects; anything else gets a clear 400 |
| 6 | Browser tab title showed the menu icon ("⇪Upload") | The title used the link text, icon included | Each menu link has a `data-title` |
| 6 | Course label showed "My course · My course" | Code and name were always both shown | Show the name once when they are equal |
| 6 | Exam prep kept the old exam after files changed | The browser cached the prep result | The cache is cleared every time the app state is reloaded |
| 6 | On a narrow window (800 px) the sidebar wrapped into a messy block | No real small-screen layout | Below 960 px the sidebar becomes a top bar with a scrolling menu |
| 7 | Final grade 15.33 with E4 missing | Averaged only graded work | Weighted over all evaluations, missing = 0 (11.5) |
| 7 | Save did not update Home | Screens kept old data | Reload all data after every change |
| 7 | GE004X shown twice | Shipped course copied next to the user's copy | One folder per course + `.seeded` marker |
| 7 | Front end errors after the API change | `app.js` called removed `/api/state` | Rewrote `app.js` for per-course routes |
| 7 | New CSS not visible | Browser cache | Hard reload |
| 7 | Low-contrast hero text | White text on bright ink | Dark shade behind text, AAA contrast |
| 7 | Course events deletable | No own/course distinction | Own events only (★); 403 for course events |
| 7 | "Not in your course material" for greetings | RAG sent only top 5 passages | Whole course to Claude with prompt caching |
| 7 | Fresh clone had no grades | Grades only in git-ignored `data/` | `default_course/grades.json` loaded on first run |
| 9 | Fresh clone failed 5 tests | `.gitignore` `data/` hid `tests/data/` | `/data/` + tests generate the broken files |

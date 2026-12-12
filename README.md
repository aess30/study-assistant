# StudyAssistant

A local study assistant. It reads your course material (PDF, Word, PowerPoint, text) and the course calendar (.ics from Moodle), shows what is coming, answers questions from your material with sources, makes quizzes for the next exam, and tells you the grade you need to pass.

> Work in progress (step 1 of 9). Full README comes in step 7.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python scripts/make_sample_data.py   # invented course RW-101
study-assistant check
pytest -q
```

Run the app with `study-assistant serve` and open http://127.0.0.1:8000. After an update, do a hard reload
(Cmd+Shift+R / Ctrl+Shift+R) so the browser does not keep the old CSS and JS.

## Privacy

- Your files go in `my_courses/`. Git ignores this folder.
- No passwords are stored. The optional Claude key lives only in `.env` (git-ignored).

## Problem-solving process

Every bug found while building the app is listed with its cause, fix and the test or check that proves it in
[docs/BUGS_FIXED.md](docs/BUGS_FIXED.md) (32 bugs). The step-by-step log is in [docs/DEBUG_LOG.md](docs/DEBUG_LOG.md).

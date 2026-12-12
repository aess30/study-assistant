import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

# The broken test files (empty PDF, fake .exe, cut-off DOCX…) are generated, not committed:
# a fresh clone builds them here before any test runs.
if not (ROOT / "tests" / "data" / "bad_date.ics").exists():
    from make_sample_data import build_broken
    build_broken(ROOT / "tests" / "data")

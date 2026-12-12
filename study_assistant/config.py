"""Settings: folders, limits and .env values. No passwords are ever stored."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # source checkout (sample data lives here)
ALLOWED_TYPES = (".pdf", ".docx", ".pptx", ".txt", ".md", ".ics")
MAX_UPLOAD_MB = 20
SCALE_MAX = 20
PASS_MARK = 10
DEFAULT_MODEL = "claude-haiku-5-5"
ANSWER_LANGUAGE = "English"


def home() -> Path:
    """Folder that holds .env, my_courses/ and data/. $STUDY_HOME, or the current folder."""
    return Path(os.environ.get("STUDY_HOME") or Path.cwd())


def load_env(path: Path | None = None) -> dict[str, str]:
    """Read KEY=value lines from .env into os.environ (existing values win). Empty values are skipped."""
    path = path or home() / ".env"
    found: dict[str, str] = {}
    if not path.is_file():
        return found
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.split(" #", 1)[0].strip().strip('"').strip("'")
        if value:
            found[key.strip()] = value
            os.environ.setdefault(key.strip(), value)
    return found


@dataclass
class Settings:
    home: Path
    uploads: Path        # my_courses/  (private, git-ignored)
    data: Path           # data/        (local database, git-ignored)
    sample: Path         # sample_data/ (invented course, committed)
    default: Path        # default_course/ (course shipped with the app)
    max_upload_mb: int
    model: str

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @staticmethod
    def allowed(file_name: str) -> bool:
        return Path(file_name).suffix.lower() in ALLOWED_TYPES


def settings() -> Settings:
    load_env()
    h = home()
    try:
        limit = int(os.environ.get("MAX_UPLOAD_MB") or MAX_UPLOAD_MB)
    except ValueError:
        limit = MAX_UPLOAD_MB
    sample = h / "sample_data" if (h / "sample_data").is_dir() else ROOT / "sample_data"
    default = h / "default_course" if (h / "default_course").is_dir() else ROOT / "default_course"
    return Settings(home=h, uploads=h / "my_courses", data=h / "data", sample=sample, default=default,
                    max_upload_mb=max(1, limit), model=os.environ.get("STUDY_LLM_MODEL") or DEFAULT_MODEL)

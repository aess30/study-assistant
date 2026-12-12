"""Data model. Every answer and quiz question points back to a Chunk id."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

EVENT_TYPES = ("delivery", "exam", "presentation", "class", "other")


@dataclass
class Course:
    id: str                 # e.g. "rw-101"
    code: str               # e.g. "RW-101"
    name: str               # e.g. "Research Workshop"


@dataclass
class Document:
    id: str                 # e.g. "D3"
    course_id: str
    file_name: str
    kind: str               # pdf, docx, pptx, txt, md, ics
    size: int               # bytes
    status: str = "ok"      # "ok" or "error"
    message: str = ""       # what was read ("12 slides, 3,410 words") or the error
    uploaded_at: datetime | None = None


@dataclass
class Chunk:
    id: str                 # e.g. "D3-p5" (document D3, page 5)
    document_id: str
    location: str           # "page 5", "slide 3", "section 2.1"
    text: str


@dataclass
class Event:
    id: str                 # UID from the .ics file
    course_id: str
    title: str
    kind: str               # one of EVENT_TYPES
    due: datetime
    opens: datetime | None = None
    source: str = ""        # file name it came from

    def __post_init__(self) -> None:
        if self.kind not in EVENT_TYPES:
            raise ValueError(f"unknown event type: {self.kind!r}")


@dataclass
class Evaluation:
    id: str                 # e.g. "E3"
    course_id: str
    name: str
    weight: float           # percent, 0-100
    when: date | None = None
    topics: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not 0 <= self.weight <= 100:
            raise ValueError(f"weight must be 0-100, got {self.weight}")


@dataclass
class Grade:
    evaluation_id: str
    score: float            # 0-20
    entered_at: datetime | None = None

    def __post_init__(self) -> None:
        if not 0 <= self.score <= 20:
            raise ValueError(f"score must be 0-20, got {self.score}")


@dataclass
class QuizItem:
    question: str
    options: list[str]
    answer: int             # index into options
    source: str             # Chunk id

    def __post_init__(self) -> None:
        if not 0 <= self.answer < len(self.options):
            raise ValueError("answer must point to one of the options")

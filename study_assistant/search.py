"""BM25 keyword search over chunks. Accent-insensitive; Spanish and English.

A small bilingual glossary links common course words (tree ↔ árbol), so an English
question can still find Spanish notes.
"""
from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

from study_assistant.models import Chunk

STOP = set("""
a an and are as at be by can do does for from how i in is it its me my of on or should that the this to
was we what when where which who why will with you your about into than then there these those
el la los las un una unos unas y o de del al en con por para que es son se su sus lo le les como
mas pero si no ya muy cual cuales cuando donde quien este esta estos estas ese esa eso hay ser
""".split())

GLOSSARY = {  # English ↔ Spanish stems for course words
    "tree": "arbol", "problem": "problema", "cause": "causa", "effect": "efecto", "root": "raiz",
    "objective": "objetivo", "goal": "objetivo", "hypothesi": "hipotesi", "variable": "variable",
    "indicator": "indicador", "sample": "muestra", "survey": "encuesta", "question": "pregunta",
    "method": "metodo", "design": "diseno", "population": "poblacion", "source": "fuente",
    "citation": "cita", "cite": "citar", "reference": "referencia", "exam": "examen", "topic": "tema",
    "title": "titulo", "research": "investigacion", "solution": "solucion", "mistake": "error",
    "general": "general", "specific": "especifico", "diagram": "diagrama", "trunk": "tronco",
    "branch": "rama", "level": "nivel", "build": "construye", "central": "central",
}
_REVERSE = {v: k for k, v in GLOSSARY.items()}


def fold(text: str) -> str:
    """Lower case, no accents: 'Árbol' → 'arbol'."""
    norm = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in norm if not unicodedata.combining(c))


def stem(word: str) -> str:
    """Very light stemming that works for both languages: drop plural endings."""
    for end in ("iones", "ion", "es", "s"):
        if word.endswith(end) and len(word) - len(end) >= 4:
            return word[: -len(end)] + ("ion" if end == "iones" else "")
    return word


def tokens(text: str) -> list[str]:
    return [stem(w) for w in re.findall(r"[a-z0-9]+", fold(text)) if w not in STOP and len(w) > 1]


def expand(query_tokens: list[str]) -> list[str]:
    out = list(query_tokens)
    for t in query_tokens:
        other = GLOSSARY.get(t) or _REVERSE.get(t)
        if other and other not in out:
            out.append(other)
    return out


@dataclass
class Hit:
    chunk: Chunk
    score: float


class Index:
    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75):
        self.chunks = chunks
        self.k1, self.b = k1, b
        self.docs = [Counter(tokens(c.text + " " + c.location)) for c in chunks]
        self.lengths = [sum(d.values()) for d in self.docs]
        self.avg = (sum(self.lengths) / len(self.lengths)) if chunks else 0.0
        df: Counter = Counter()
        for d in self.docs:
            df.update(d.keys())
        n = len(chunks)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def search(self, query: str, k: int = 5, min_score: float = 0.5) -> list[Hit]:
        terms = expand(tokens(query))
        hits = []
        for chunk, doc, length in zip(self.chunks, self.docs, self.lengths, strict=True):
            score = 0.0
            for t in terms:
                f = doc.get(t, 0)
                if f:
                    score += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * length / self.avg))
            if score >= min_score:
                hits.append(Hit(chunk, round(score, 3)))
        hits.sort(key=lambda h: (-h.score, h.chunk.id))
        return hits[:k]

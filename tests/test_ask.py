import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from study_assistant import assistant
from study_assistant.assistant import KEYWORD_ONLY, NOT_FOUND, ask, parse_json
from study_assistant.ingest import ingest
from study_assistant.search import Index, fold, tokens

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def index():
    return Index(ingest(ROOT / "sample_data").chunks)


class FakeClient:
    """Stands in for anthropic.Anthropic. Records calls; never touches the network."""

    def __init__(self, reply=None, error=None):
        self.reply, self.error, self.calls = reply, error, []
        self.messages = self

    def create(self, **kw):
        self.calls.append(kw)
        if self.error:
            raise self.error
        text = self.reply if isinstance(self.reply, str) else json.dumps(self.reply)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)],
                               usage=SimpleNamespace(input_tokens=500, output_tokens=60))


# ---- search ----

def test_fold_and_tokens():
    assert fold("Árbol HIPÓTESIS") == "arbol hipotesis"
    assert tokens("Las hipótesis de los árboles") == ["hipotesi", "arbol"]


def test_english_question_finds_spanish_notes(index):
    hits = index.search("How do I build a problem tree?")
    assert hits and {h.chunk.document_id for h in hits[:3]} == {"D3"}     # session02_arbol_de_problemas.md
    assert hits[0].chunk.location == 'section "2.2 Cómo se construye"'


def test_accents_do_not_matter(index):
    a = [h.chunk.id for h in index.search("hipótesis")]
    b = [h.chunk.id for h in index.search("hipotesis")]
    assert a == b and a


def test_unrelated_question_finds_nothing(index):
    assert index.search("best pizza recipe in town") == []


def test_scores_are_sorted(index):
    scores = [h.score for h in index.search("sample size survey")]
    assert scores == sorted(scores, reverse=True)


# ---- ask without a key ----

def test_no_key_gives_passages_and_message(index):
    a = ask("How do I write the research title?", index, client=None)
    assert a.mode == "keyword" and a.found and a.message == KEYWORD_ONLY
    assert a.sources and all(c.id in a.text for c in a.sources)


def test_no_rag_claude_reads_every_file(index):
    """With a key there is no retrieval step: even an unrelated question sends the whole course."""
    fake = FakeClient({"answer": "The material has no pizza recipe.", "sources": [], "found": False})
    a = ask("best pizza recipe in town", index, fake)
    sent = fake.calls[0]["messages"][0]["content"]
    assert sent[0]["text"].count("<passage") == len(index.chunks) and sent[0]["cache_control"]
    assert sent[1]["text"].endswith("best pizza recipe in town")
    assert a.text.startswith("The material has no") and not a.found


def test_no_key_and_no_match_is_not_found(index):
    a = ask("best pizza recipe in town", index, None)
    assert a.text == NOT_FOUND and not a.found


def test_empty_question(index):
    assert not ask("   ", index).found


# ---- ask with a (fake) key ----

def test_claude_answer_with_sources(index):
    hits = index.search("sample size")
    good = hits[0].chunk.id
    fake = FakeClient({"answer": "About 385 people for 95% confidence.", "sources": [good, "D99-p1"], "found": True})
    a = ask("sample size", index, fake, model="claude-haiku-5-5")
    assert a.mode == "claude" and a.text.startswith("About 385")
    assert [c.id for c in a.sources] == [good]
    assert a.dropped == ["D99-p1"] and "Removed 1 source" in a.message
    call = fake.calls[0]
    assert call["model"] == "claude-haiku-5-5" and "English" in call["system"]
    sent = call["messages"][0]["content"]
    assert len(call["messages"]) == 1 and sent[0]["text"].count("<passage") == len(index.chunks)
    assert (a.tokens_in, a.tokens_out) == (500, 60)


def test_claude_says_not_found(index):
    fake = FakeClient({"answer": "", "sources": [], "found": False})
    a = ask("What is a hypothesis?", index, fake)
    assert a.text == NOT_FOUND and not a.found and a.sources == []


def test_only_fake_sources_warns(index):
    fake = FakeClient({"answer": "Something.", "sources": ["X1"], "found": True})
    a = ask("What is a hypothesis?", index, fake)
    assert a.sources == [] and "no valid source" in a.message


def test_code_fenced_json_is_accepted(index):
    fake = FakeClient('```json\n{"answer": "Yes.", "sources": [], "found": true}\n```')
    assert ask("What is a hypothesis?", index, fake).text == "Yes."


@pytest.mark.parametrize("reply", ["Sure! Here is the answer.", '{"answer": 5}', "[1, 2]"])
def test_bad_json_falls_back_to_keywords(index, reply):
    a = ask("What is a hypothesis?", index, FakeClient(reply))
    assert a.mode == "keyword" and a.sources
    assert "Claude's reply" in a.message and "keyword search results instead" in a.message


def _api_errors():
    import importlib

    import anthropic
    try:                                   # anthropic 2.x uses httpx2, older versions httpx
        httpx = importlib.import_module("httpx2")
    except ImportError:
        httpx = importlib.import_module("httpx")
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")

    def status(cls, code):
        return cls("x", response=httpx.Response(code, request=req), body=None)
    return [
        (anthropic.APITimeoutError(request=req), "took too long"),
        (anthropic.APIConnectionError(request=req), "internet connection"),
        (status(anthropic.AuthenticationError, 401), "rejected the key"),
        (status(anthropic.RateLimitError, 429), "Too many requests"),
        (status(anthropic.InternalServerError, 500), "error (500)"),
        (TimeoutError(), "took too long"),
        (RuntimeError("boom"), "RuntimeError"),
    ]


@pytest.mark.parametrize("error,words", _api_errors())
def test_api_errors_give_one_clear_message(index, error, words):
    a = ask("What is a hypothesis?", index, FakeClient(error=error))
    assert words in a.message and a.mode == "keyword" and a.sources


def test_parse_json_strict():
    assert parse_json('{"answer": "a", "sources": ["D1-h1"], "found": true}')["sources"] == ["D1-h1"]


# ---- dry run and command line ----

def test_dry_run_never_calls(index):
    fake = FakeClient({"answer": "x"})
    a = ask("sample size", index, fake, dry_run=True)
    assert fake.calls == [] and a.mode == "dry-run" and "<passage" in a.prompt and a.tokens_in > 100


def test_cli_ask(capsys, monkeypatch, tmp_path):
    from study_assistant.cli import main
    monkeypatch.setenv("STUDY_HOME", str(tmp_path))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert main(["ask", "How do I cite a book?"]) == 0
    out = capsys.readouterr().out
    assert "Sources:" in out and "session06_citing_sources.md" in out and KEYWORD_ONLY in out
    assert main(["ask", "sample size", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "input tokens" in out and "nothing was sent" in out


def test_cli_uses_claude_when_key(monkeypatch, capsys, tmp_path):
    from study_assistant import cli
    monkeypatch.setenv("STUDY_HOME", str(tmp_path))
    fake = FakeClient({"answer": "Use (Author, year).", "sources": [], "found": True})
    monkeypatch.setattr(assistant, "make_client", lambda: fake)
    assert cli.main(["ask", "How do I cite a book?"]) == 0
    out = capsys.readouterr().out
    assert "Use (Author, year)." in out and "Claude claude-haiku-5-5" in out and fake.calls

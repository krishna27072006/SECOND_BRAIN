from pydantic import SecretStr
from test_chat import THREADS, ask, note
from test_chat import reader as reader  # noqa: PLC0414

from app.ai import provider, routing
from app.config import settings

RAW = '{"blocks":[{"label":"","evidence":[{"id":"S1.1"}],"answer":"42 seconds."}],"suggestions":[]}'


def test_consent_and_fallback(reader, monkeypatch):
    note(reader)
    calls = []

    def alternate(*args):
        calls.append("other")
        if calls.count("other") > 1:
            raise routing.Failure("rate")
        return RAW

    async def gemini(*args):
        calls.append("default")
        yield RAW

    monkeypatch.setattr(provider, "generate", gemini)
    monkeypatch.setattr(settings, "groq_api_key", SecretStr("test"))
    monkeypatch.setattr(routing, "alternate", alternate)
    monkeypatch.setattr(routing.usage, "reserve", lambda *args: None)
    assert ask(reader)[-1]["generated_by"].startswith("Gemini")
    res = ask(reader, allow_groq=True)[-1]
    assert res["generated_by"].startswith("Groq")
    assert (
        reader.get(THREADS + "/" + res["thread"]["id"]).json()["messages"][-1][
            "generated_by"
        ]
        == res["generated_by"]
    )
    for _ in range(2):
        assert ask(reader, allow_groq=True)[-1]["generated_by"].startswith("Gemini")
    assert calls == ["default", "other", "other", "default", "default"]

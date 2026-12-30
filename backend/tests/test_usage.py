import asyncio
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

from app.ai import embeddings, usage
from app.config import settings


def test_reuse(monkeypatch):
    calls = []

    def fake(texts, query=False):
        calls.append((texts, query))
        model, dim = embeddings.profile()
        return model, [[1] * dim for t in texts]

    monkeypatch.setattr(embeddings, "embed", fake)
    workspace = uuid4()
    with ThreadPoolExecutor(4) as pool:
        list(
            pool.map(
                lambda _: embeddings.cached(workspace, ["topic"], query=True), range(8)
            )
        )
    embeddings.cached(workspace, ["topic", "topic"])
    embeddings.cached(workspace, ["topic", "new"])
    embeddings.cached(uuid4(), ["topic"], query=True)
    assert calls == [
        (["topic"], True),
        (["topic"], False),
        (["new"], False),
        (["topic"], True),
    ]


def test_reserve(monkeypatch):
    name = str(uuid4())
    monkeypatch.setattr(settings, "gemini_embedding_model", name)
    monkeypatch.setattr(settings, "gemini_embed_rpd", 3)
    monkeypatch.setattr(settings, "gemini_embed_tpm", 10)
    usage.reserve(name, 2, 8, 0)
    with pytest.raises(usage.Limit, match="minute"):
        usage.reserve(name, 1, 3, 0)
    usage.reserve(name, 1, 2, 0)
    with pytest.raises(usage.Limit, match="perday"):
        usage.reserve(name, 1, 1, 0)
    monkeypatch.setattr(settings, "gemini_chat_rpm", 1)
    usage.reserve(name + "chat", 1, 1, 0)
    with pytest.raises(usage.Limit):
        usage.reserve(name + "chat", 1, 1, 0)


def test_backoff(monkeypatch):
    attempts = []
    waits = []

    async def wait(n):
        waits.append(n)

    class Down(Exception):
        code = 503

    async def call():
        raise Down()

    monkeypatch.setattr(usage, "reserve", lambda *args: attempts.append(args[-1]))
    monkeypatch.setattr(asyncio, "sleep", wait)
    with pytest.raises(Down):
        asyncio.run(usage.guarded("test", 1, 12, call))
    assert attempts == [0, 1, 2] and 1 <= waits[0] < 2 <= waits[1] < 3

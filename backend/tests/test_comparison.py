import json

import httpx
import pytest
from test_chat import ask, note
from test_chat import reader as reader  # noqa: PLC0414

from app.ai import provider
from evaluation.compare import grade
from evaluation.generation import Failure, Provider
from evaluation.suite import CASES, EVIDENCE, PREF


@pytest.mark.parametrize("name", ["gemini", "groq", "nvidia"])
def test_stream(name):
    def handler(request):
        assert request.url.scheme == "https"
        assert "secret" not in str(request.url)
        data = {
            "choices": [{"delta": {"content": "{}"}, "finish_reason": "stop"}],
            "usage": {"total_tokens": 18},
        }
        if name == "gemini":
            data = {
                "candidates": [
                    {
                        "content": {
                            "parts": [{"thought": True, "text": "omit"}, {"text": "{}"}]
                        },
                        "finishReason": "STOP",
                    }
                ],
                "usageMetadata": {"totalTokenCount": 18},
            }
        return httpx.Response(200, text=f"data: {json.dumps(data)}\n\ndata: [DONE]\n")

    received = []
    p = Provider(name, "test", "secret", transport=httpx.MockTransport(handler))
    with p.client:
        result = p.generate("system", "prompt", {}, received.append)
    assert received == ["{}"] and result.tokens == 18


def test_stop(monkeypatch):
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            raise httpx.ReadTimeout("do not reveal")
        return httpx.Response(429, text="sensitive")

    monkeypatch.setattr("evaluation.generation.time.sleep", lambda _: None)
    p = Provider("groq", "test", "secret", transport=httpx.MockTransport(handler))
    with p.client:
        with pytest.raises(Failure, match="^rate$"):
            p.generate("", "", {}, retries=20)
        with pytest.raises(Failure, match="^stopped$"):
            p.generate("", "", {})
    assert len(calls) == 2


def test_cases():
    assert len(CASES) == 30
    for c in CASES:
        assert set(c.expected) <= set(c.payload()["passages"])
        assert grade(c, "invalid")["score"] == 0
        assert not grade(c, '{"answer":"","sources":["Z"]}')["exact"]


@pytest.mark.parametrize("ids", ["EF", "HIEMFL"])
def test_evidence_survives_sampling(reader, monkeypatch, ids):
    docs = [note(reader, EVIDENCE[k]) for k in ids]

    async def fake(system, payload, schema):
        refs = {p["text"]: {"id": p["id"]} for p in payload["passages"]}
        a, b = EVIDENCE["E"], EVIDENCE["F"]
        yield json.dumps(
            {
                "findings": [],
                "conflicts": [
                    {
                        "a": refs[a],
                        "b": refs[b],
                        "claim_a": a,
                        "claim_b": b,
                        "classification": "Direct contradiction",
                        "context": "Same split and seed.",
                        "explanation": "Different accuracy.",
                    }
                ],
            }
        )

    monkeypatch.setattr(provider, "generate", fake)
    r = reader.post("/api/v1/insights", json={"document_ids": docs})
    assert r.status_code == 200
    (pair,) = r.json()["conflicts"]
    assert pair["classification"] == "Direct contradiction"
    assert {c["source"]["document_id"] for c in pair["claims"]} == {
        docs[ids.index(k)] for k in "EF"
    }


def test_preference_trace(reader, monkeypatch):
    assert reader.post(
        "/api/v1/memories", json={"category": "Preference", "content": PREF}
    ).is_success
    note(reader, EVIDENCE["C"] + " " + EVIDENCE["D"])
    seen = []

    async def fake(system, payload, schema):
        seen.append(payload["personal_context"])
        yield '{"evidence":[{"id":"S1.1"}],"answer":"A single paragraph.","suggestions":[]}'

    monkeypatch.setattr(provider, "generate", fake)
    events = ask(reader, question=CASES[1].question)
    assert seen == [CASES[1].payload()["personal_context"]]
    assert "A single paragraph." in str(events)


def test_replay():
    from evaluation.report import report

    report()


def test_invalid_source_and_rephrased_conflict():
    raw = '{"answer":"direct contradiction","sources":["E","unseen"]}'
    assert grade(CASES[2], raw)["exact"] is False
    from app.ai.conflicts import classify

    label = "Direct contradiction"
    assert classify(EVIDENCE["E"], EVIDENCE["F"], label) == label
    assert classify(EVIDENCE["E"], EVIDENCE["G"], label) != label
    assert (
        classify(
            EVIDENCE["E"],
            "On the frozen Cedar test set with seed 7, Model X achieved 78% accuracy.",
            label,
        )
        == "Uncertain conflict"
    )

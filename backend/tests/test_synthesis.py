import json

from test_chat import note
from test_library import pdf_bytes, upload
from test_sources import PAGE, WATCH, add, signup
from test_sources import reader as reader  # noqa: PLC0414

from app import ingestion
from app.ai import provider

PATH = "/api/v1/insights"


def test_synthesis(reader, monkeypatch):
    monkeypatch.setattr(
        ingestion,
        "article",
        lambda url: ("Test", {}, [(None, "Study guide about Atlas. " * 14)]),
    )
    ids = [
        note(reader),
        upload(reader, pdf_bytes()).json()["id"],
        add(reader, PAGE).split("/")[-1],
        add(
            reader,
            WATCH,
            "youtube",
            transcript="[00:12] A guide to Atlas and its location in this region. " * 5,
        ).split("/")[-1],
    ]
    calls = []

    async def generate(system, payload, schema):
        calls.append(1)
        refs = {}
        for p in payload["passages"]:
            refs.setdefault(p["document"], {"id": p["id"]})
        yield json.dumps(
            {
                "findings": [
                    {
                        "kind": "Theme",
                        "text": "Comparison",
                        "evidence": list(refs.values()),
                    }
                ],
                "conflicts": [],
            }
        )

    monkeypatch.setattr(provider, "generate", generate)
    r = reader.post(PATH, json={"document_ids": ids})
    assert r.status_code == 200, r.text
    sources = r.json()["findings"][0]["sources"]
    assert {s["source_type"] for s in sources} == {"pdf", "youtube", "website", "note"}
    for s in sources:
        content = reader.get("/api/v1/sources/" + s["chunk_id"]).json()["content"]
        assert s["quote"] in " ".join(content.split())
    assert reader.post(PATH, json={"document_ids": ids[::-1]}).json()["cached"]
    assert calls == [1]
    assert len(reader.get(PATH).json()) == 1
    assert (
        reader.patch(
            "/api/v1/documents/" + ids[0], json={"body": "Revised source."}
        ).status_code
        == 200
    )
    assert reader.get(PATH).json() == []
    reader.cookies.clear()
    signup(reader)
    assert reader.post(PATH, json={"document_ids": ids}).status_code == 404


def test_insufficient(reader, monkeypatch):
    ids = [note(reader), note(reader, "The sky is clear.")]

    async def generate(*args):
        yield '{"findings":[],"conflicts":[]}'

    monkeypatch.setattr(provider, "generate", generate)
    assert reader.post(PATH, json={"document_ids": ids}).status_code == 422
    assert not reader.get(PATH).json()


def test_conflicts(reader, monkeypatch):
    a = "The Atlas beacon interval is 42 seconds."
    b = "The Atlas beacon interval is 60 seconds."
    ids = [note(reader, a), note(reader, b)]

    async def generate(system, payload, schema):
        refs = {p["text"]: {"id": p["id"]} for p in payload["passages"]}
        conflict = {
            "a": refs[a],
            "b": refs[b],
            "claim_a": a,
            "claim_b": b,
            "classification": "Direct contradiction",
            "context": "Same beacon and metric.",
            "explanation": "Two different intervals.",
        }
        yield json.dumps(
            {
                "findings": [],
                "conflicts": [
                    conflict,
                    {**conflict, "claim_b": "Invented number."},
                    {**conflict, "b": refs[a]},
                ],
            }
        )

    monkeypatch.setattr(provider, "generate", generate)
    r = reader.post(PATH, json={"document_ids": ids})
    assert r.status_code == 200, r.text
    (pair,) = r.json()["conflicts"]
    assert pair["classification"] == "Direct contradiction"
    assert [c["source"]["document_id"] for c in pair["claims"]] == ids
    assert reader.delete("/api/v1/documents/" + ids[1]).status_code == 204
    assert not reader.get(PATH).json()


def test_context():
    from app.ai.conflicts import classify

    direct = "Direct contradiction"
    assert (
        classify("In 2022 output was 4.", "In 2024 output was 6.", direct)
        == "Contextual difference"
    )
    assert classify("Warm trial took 8 s.", "Cold trial took 9 s.", direct) != direct
    assert classify("Latency is 5 ms.", "Latency is 5.0 ms.", direct) is None
    assert classify("Dosing is optional.", "Dosing is not optional.", direct) == direct

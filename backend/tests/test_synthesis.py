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

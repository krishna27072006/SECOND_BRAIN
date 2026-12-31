"""Optional synthetic verification with rollback and real Gemini usage."""

import os
from time import perf_counter

import pytest
from test_chat import ask, note, signup


@pytest.mark.skipif(
    os.getenv("LIVE_INTELLIGENCE") != "1",
    reason="Opt in to Gemini generation and embeddings",
)
def test_live_intelligence(client):
    signup(client)
    start = perf_counter()
    first = ask(client, question="Remember that I prefer brief replies in French.")[-1]
    assert first["type"] == "done"
    a = "The Atlas beacon interval is 42 seconds."
    b = "The Atlas beacon interval is 60 seconds."
    ids = [note(client, a), note(client, b)]
    reply = ask(
        client, question="What is the Atlas beacon interval?", document_ids=ids[:1]
    )
    assert reply[-1]["thread"]["id"] != first["thread"]["id"]
    body = "".join(e["text"] for e in reply if e["type"] == "delta")
    print("Synthetic reply", body[:180], "elapsed", round(perf_counter() - start, 2))
    assert "42" in body and reply[-1]["sources"][0]["quote"] == a
    start = perf_counter()
    response = client.post("/api/v1/insights", json={"document_ids": ids})
    assert response.status_code == 200, response.text
    report = response.json()
    print(
        "Findings",
        [f["kind"] for f in report["findings"]],
        "conflicts",
        [c["classification"] for c in report["conflicts"]],
        "seconds",
        round(perf_counter() - start, 2),
    )
    assert any(
        c["classification"] == "Direct contradiction"
        and {p["text"] for p in c["claims"]} == {a, b}
        for c in report["conflicts"]
    )
    start = perf_counter()
    assert client.post("/api/v1/insights", json={"document_ids": ids}).json()["cached"]
    print("Cached ms", round(1000 * (perf_counter() - start)))

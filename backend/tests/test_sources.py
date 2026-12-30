import json
import os
from time import monotonic
from typing import ClassVar
from uuid import uuid4

import pymupdf
import pytest

from app import retrieval
from app.ai import embeddings, provider
from app.services import public_web as web
from app.services import video

ROOT = "/api/v1/documents"
WATCH = "https://www.youtube.com/watch?v=20SHvU2PKsM"
PAGE = "https://www.w3.org/WAI/fundamentals/accessibility-intro/"


def test_source_overview():
    assert retrieval.overview("What is this video about?")
    assert retrieval.overview("Explain this article.")


def signup(client):
    assert (
        client.post(
            "/api/v1/auth/register",
            json={
                "email": f"{uuid4()}@example.com",
                "password": str(uuid4()),
                "name": "Test Reader",
            },
        ).status_code
        == 201
    )


def add(client, url, kind="website", **extra):
    res = client.post(ROOT + "/url", json={"url": url, "source_type": kind, **extra})
    assert res.status_code == 202, res.text
    return ROOT + "/" + res.json()["id"]


@pytest.fixture()
def reader(client, monkeypatch):
    signup(client)

    def embed(texts, query=False):
        model, n = embeddings.profile()
        return model, [
            [0.0, 1.0] + [0.0] * (n - 2)
            if "unrelated" in t
            else [1.0, 0.0] + [0.0] * (n - 2)
            for t in texts
        ]

    monkeypatch.setattr(embeddings, "embed", embed)
    monkeypatch.setattr(
        video,
        "fetch",
        lambda *args, **kwargs: (
            b'{"title":"Test talk","author_name":"Teacher"}',
            WATCH,
            "application/json",
        ),
    )
    return client


@pytest.mark.parametrize(
    "url",
    [
        "file:///tmp/x",
        "https://127.0.0.1",
        "http://169.254.169.254/",
        "http://localhost",
        "http://[::1]",
        "http://reader@example.org",
        "https://example.org:444",
        "https://10.0.0.1",
        "https://example.org\\@example.net",
        "https://100.64.0.1",
    ],
)
def test_reject_url(url):
    with pytest.raises(web.ImportProblem):
        web.clean_url(url)


def test_redirect_and_dns(monkeypatch):
    monkeypatch.setattr(
        web.socket,
        "getaddrinfo",
        lambda *a, **k: [(0, 0, 0, 0, (ip, 80)) for ip in ["1.1.1.1", "192.168.1.1"]],
    )
    with pytest.raises(web.ImportProblem):
        web.resolve("example.com", 80)

    class FakePool:
        status = 302
        headers: ClassVar[dict] = {"Location": "http://127.0.0.1/internal"}

        def __init__(self, ip):
            assert ip == "1.1.1.1"

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def urlopen(self, *args, **kw):
            assert not kw["redirect"] and kw["headers"]["Host"] == "example.com"
            return self

    monkeypatch.setattr(web, "resolve", lambda *args: "1.1.1.1")
    monkeypatch.setattr(web.urllib3, "HTTPConnectionPool", FakePool)
    with pytest.raises(web.ImportProblem):
        web.fetch("http://example.com", web.HTML)


def test_caps_and_paywall(monkeypatch):
    class Huge:
        headers: ClassVar[dict] = {}

        def read1(self, *args, **kwargs):
            return b"1" * 65536

    with pytest.raises(web.ImportProblem):
        web.read_body(Huge(), monotonic() + 2)
    monkeypatch.setattr(
        web,
        "fetch",
        lambda *a: (b'<div id="paywall">Unavailable</div>', PAGE, "text/html"),
    )
    with pytest.raises(web.ImportProblem):
        web.article(PAGE)


def test_import_retry_duplicates_summary_and_isolation(reader, monkeypatch):
    def unavailable(*args):
        raise web.ImportProblem("Unavailable")

    monkeypatch.setattr(web, "fetch", unavailable)
    path = add(reader, PAGE)
    assert reader.get(path).json()["status"] == "failed"
    page = (
        b'<title>Public article</title><meta name="author" content="Teacher"><nav>Promo</nav><main><p>'
        + b"Welcome to the web. " * 12
        + b"</p><aside>Promo</aside><script>malicious</script></main>"
    )
    monkeypatch.setattr(web, "fetch", lambda *a: (page, PAGE, "text/html"))
    assert reader.post(path + "/retry").status_code == 202
    item = reader.get(path).json()
    assert item["status"] == "completed" and item["source_info"]["author"] == "Teacher"
    assert "Promo" not in str(item) and "malicious" not in str(item)
    assert (
        reader.post(ROOT + "/url", json={"url": PAGE + "#fragment"}).status_code == 409
    )
    other = add(reader, "https://example.org/duplicate")
    assert "already" in reader.get(other).json()["error"]
    note = reader.post(
        ROOT + "/notes", json={"title": "Web", "body": "Welcome to the web."}
    ).json()
    reader.post(ROOT + "/notes", json={"title": "Other", "body": "unrelated"})
    assert [r["id"] for r in reader.get(path + "/related").json()] == [note["id"]]
    calls = []

    async def generate(*args):
        calls.append(1)
        yield '{"evidence":[{"id":"S1.1"}],"answer":"The web.","suggestions":[]}'

    monkeypatch.setattr(provider, "generate", generate)
    np = ROOT + "/" + note["id"]
    for _ in range(2):
        assert reader.post(np + "/summary").json()["text"] == "The web."
    assert len(calls) == 1
    assert reader.get(np).json()["summary"]["sources"]
    reader.patch(np, json={"body": "Changed resource text."})
    assert reader.get(np).json()["summary"] is None
    assert reader.post(np + "/summary").status_code == 200 and len(calls) == 2
    signup(reader)
    assert reader.get(path).status_code == 404
    assert reader.get(path + "/related").status_code == 404
    assert reader.post(np + "/summary").status_code == 404
    assert reader.post(path + "/retry").status_code == 404


def test_video_retry_and_timecodes(reader):
    path = add(reader, "https://youtu.be/abcdefghijk", "youtube")
    failed = reader.get(path).json()
    assert failed["status"] == "failed"
    assert (
        failed["title"] == "Test talk" and failed["source_info"]["author"] == "Teacher"
    )
    assert (
        reader.post(
            path + "/retry",
            json={"transcript": "0:00\nFirst point\n01:15 Another point"},
        ).status_code
        == 202
    )
    item = reader.get(path).json()
    assert [row["seconds"] for row in item["preview"]] == [0, 75]
    assert item["title"] == "Test talk" and item["source_info"]["author"] == "Teacher"
    assert (
        reader.post(
            ROOT + "/url",
            json={
                "url": "https://youtube.com/shorts/abcdefghijk",
                "source_type": "youtube",
            },
        ).status_code
        == 409
    )
    assert (
        reader.post(
            ROOT + "/url",
            json={"url": "https://example.org/video", "source_type": "youtube"},
        ).status_code
        == 422
    )
    assert video.timeline("WEBVTT\n\n00:01:15.000 --> 00:01:20.000\nHello")[0] == (
        75,
        "Hello",
    )
    assert video.timeline("Plain transcript") == [(None, "Plain transcript")]


@pytest.mark.skipif(
    os.getenv("LIVE_SOURCES") != "1", reason="Public network and Gemini quota"
)
def test_public_sources(client):
    signup(client)
    site = client.get(add(client, PAGE)).json()
    talk = client.get(add(client, WATCH, "youtube")).json()
    assert site["status"] == "completed", site["error"]
    assert talk["status"] == "completed", talk["error"]
    assert site["chunk_count"] > 0 and talk["chunk_count"] > 1
    assert any(c["seconds"] > 0 for c in talk["preview"])
    related = client.get(ROOT + "/" + site["id"] + "/related").json()
    assert talk["id"] in [r["id"] for r in related]
    note = client.post(
        ROOT + "/notes",
        json={
            "title": "Access review",
            "body": "Web accessibility review. Test keyboard navigation, accessible labels and text alternatives for images.",
        },
    ).json()
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text(
            (72, 72),
            "Web accessibility includes keyboard navigation and captions for videos.",
        )
        paper = client.post(
            ROOT + "/upload",
            files={"file": ("Access.pdf", pdf.tobytes(), "application/pdf")},
        ).json()
    client.post(
        ROOT + "/notes",
        json={
            "title": "Recipe",
            "body": "Blend garlic, basil and pine nuts with olive oil and serve with spaghetti.",
        },
    )
    matches = client.get(ROOT + "/" + site["id"] + "/related").json()
    print("Top related types:", [r["source_type"] for r in matches])
    assert all(r["title"] != "Recipe" for r in matches)
    hits = client.post(
        "/api/v1/search",
        json={
            "question": "Why does web accessibility matter?",
            "document_ids": [site["id"], talk["id"], note["id"], paper["id"]],
        },
    ).json()
    assert {p["source_url"] for p in hits} == {PAGE, WATCH, None}
    assert {p["source_type"] for p in hits} == {"pdf", "note", "website", "youtube"}
    assert all(p["seconds"] is not None for p in hits if p["source_type"] == "youtube")
    print("Public article and video chunks", site["chunk_count"], talk["chunk_count"])
    summary = client.post(ROOT + "/" + talk["id"] + "/summary")
    assert summary.status_code == 200
    assert summary.json()["sources"][0]["seconds"] is not None
    response = client.post(
        "/api/v1/chat",
        json={
            "question": "Compare the accessibility advice in all four sources. Give a separate row for the PDF, note, website and video with evidence from each.",
            "document_ids": [d["id"] for d in (site, talk, note, paper)],
        },
    )
    frames = [
        json.loads(line[6:])
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]
    assert frames[-1]["type"] == "done", frames[-1].get("detail")
    assert {s["source_type"] for s in frames[-1]["sources"]} == {
        "pdf",
        "note",
        "website",
        "youtube",
    }
    print("Video summary and four-source answer verified")


def test_citation_persistence(reader, monkeypatch):
    path = add(reader, WATCH, "youtube", transcript="1:25 Keyboard navigation.")

    async def generate(*args):
        yield '{"evidence":[{"id":"S1.1"}],"answer":"Keyboard navigation","suggestions":[]}'

    monkeypatch.setattr(provider, "generate", generate)
    doc = reader.get(path).json()
    assert doc["status"] == "completed"
    res = reader.post(
        "/api/v1/chat", json={"question": "Explain this", "document_ids": [doc["id"]]}
    )
    done = json.loads(res.text.strip().split("data: ")[-1])
    source = done["sources"][0]
    assert (
        source["seconds"] == 85
        and source["source_url"] == WATCH
        and source["source_type"] == "youtube"
    )
    assert reader.get("/api/v1/conversations/" + done["thread"]["id"]).json()[
        "messages"
    ][1]["sources"] == [source]
    assert reader.get(path + "/summary").status_code == 405
    assert reader.post(path + "/summary").json()["sources"] == [source]
    signup(reader)
    assert reader.get("/api/v1/sources/" + source["chunk_id"]).status_code == 404


def test_caption_provenance_and_formats(monkeypatch):
    assert video.canonical("https://youtube.com/shorts/20SHvU2PKsM") == WATCH
    assert video.canonical("https://youtu.be/20SHvU2PKsM?t=9") == WATCH
    for path, kind in [("manual.srt", "captions"), ("automatic.vtt", "subtitles")]:

        def fetch(url, *args, kind=kind, path=path, **kwargs):
            if url.endswith(path):
                return (
                    b"00:00:12,000 --> 00:00:16,000\nAccessible controls",
                    url,
                    "text/plain",
                )
            return (
                f'<video data-youtube-id="20SHvU2PKsM"><track src="/{path}" kind="{kind}" srclang="en"></video>'.encode(),
                url,
                "text/html",
            )

        monkeypatch.setattr(video, "fetch", fetch)
        assert video.transcript(WATCH, None, "https://example.org/page", {})[1] == [
            (12, "Accessible controls")
        ]
        with pytest.raises(web.ImportProblem):
            video.captions("https://example.org/page", "abcdefghijk")


def test_multilingual_export_and_grouping():
    from app.services.captions import grouped, parse

    rows = [
        {"start": i * 2.2, "duration": 2.1, "text": "test content"} for i in range(3790)
    ]
    tracks = [
        {"language_code": lang, "is_generated": lang == "hi", "segments": rows[:2]}
        for lang in ("fr", "hi", "en")
    ]
    for preferred, expected in [(None, "en"), ("hi", "hi"), ("fr", "fr"), ("de", "en")]:
        info = {"preferred_language": preferred}
        cues = parse(json.dumps({"tracks": tracks}), info)
        assert (
            info["language"] == expected
            and cues[1].duration == 2.1
            and cues[1].start == 2.2
        )
        assert info["caption_type"] == ("automatic" if expected == "hi" else "manual")
    info = {}
    parse(json.dumps({"tracks": tracks[:2]}), info)
    assert info["language"] == "hi"
    offsets = []
    groups = grouped(parse(json.dumps(rows), {}), offsets)
    # 41 cues at 2.2-second intervals fit inside each 90-second window.
    assert len(groups) == 93
    assert [cue[1] for group in offsets for cue in group] == [
        row["start"] for row in rows
    ]
    assert sum(text.count("test content") for _, text in groups) == len(rows)
    for payload in ["[]", '{"tracks":[]}', json.dumps([{"text": "bad", "start": -1}])]:
        with pytest.raises(web.ImportProblem):
            parse(payload, {})
    cue = parse("WEBVTT\n\n00:00:01.125 --> 00:00:04.750\nHello", {})[0]
    assert cue.start == 1.125 and cue.duration == 3.625


def test_publisher_language(monkeypatch):
    def fetch(url, *args, **kwargs):
        if url.endswith("/page"):
            return (
                b'<video data-youtube-id="20SHvU2PKsM"><track src="fr.vtt" srclang="fr" kind="subtitles"><track src="hi.vtt" kind="captions" srclang="hi" label="auto-generated"></video>',
                url,
                "text/html",
            )
        assert url.endswith("/hi.vtt")
        return b"00:00:12.000 --> 00:00:15.000\nTest", url, "text/vtt"

    monkeypatch.setattr(video, "fetch", fetch)
    meta, cues = video.transcript(WATCH, None, "https://example.org/page", {})
    assert meta["language"] == "hi" and meta["caption_type"] == "automatic"
    assert cues == [(12, "Test")]


def test_cached_video_progress(reader, monkeypatch):
    from app.ai import answers
    from app.schemas import Passage

    calls = []

    def captions(*args):
        calls.append(1)
        return (
            "WEBVTT\n\n00:00:00.000 --> 00:00:08.500\n"
            + "Concept " * 42
            + ".\n\n00:00:11.000 --> 00:00:20.000\n"
            + "Another idea " * 15
        )

    monkeypatch.setattr(video, "captions", captions)
    with monkeypatch.context() as scoped:

        def offline(*args):
            raise TimeoutError

        scoped.setattr(embeddings, "embed", offline)
        path = add(
            reader, WATCH, "youtube", captions_url="https://example.org/captions.vtt"
        )
    failed = reader.get(path).json()
    assert failed["progress"]["stage"] == "Failed"
    assert reader.post(path + "/retry").status_code == 202
    done = reader.get(path).json()
    assert len(calls) == 1 and done["status"] == "completed"
    assert done["progress"]["processed"] == done["chunk_count"]
    assert "Generating embeddings" in done["progress"]["timings"]
    assert reader.post(path + "/retry").status_code == 409
    hit = Passage(
        chunk_id=uuid4(),
        document_id=uuid4(),
        title="Demo",
        page=None,
        content=done["preview"][0]["content"],
        seconds=0,
        cue_times=[[0, 0, 8.5], [338, 11, 9]],
    )
    assert answers.excerpts([hit])["S1.2"][0].seconds == 11


def test_interrupted_batch_resume(reader, monkeypatch):
    from app import ingestion

    batches = []
    original = embeddings.embed

    def interrupt(texts, query=False):
        batches.append(len(texts))
        if len(batches) == 2:
            raise TimeoutError()
        return original(texts, query=query)

    monkeypatch.setattr(embeddings, "embed", interrupt)
    path = add(
        reader,
        WATCH,
        "youtube",
        transcript="\n".join(f"{i}:00 Lesson {i}" for i in range(36)),
    )
    result = reader.get(path).json()
    assert result["status"] == "failed"
    assert result["progress"]["processed"] == 16
    assert (
        reader.post(
            "/api/v1/search",
            json={"question": "Lesson", "document_ids": [result["id"]]},
        ).status_code
        == 404
    )
    assert reader.post(path + "/retry").status_code == 202
    assert reader.get(path).json()["chunk_count"] == 36
    assert batches == [16, 16, 16, 4]
    ingestion.process(result["id"])
    assert len(batches) == 4


def test_supadata_reservations_and_cache(reader, monkeypatch):
    from pydantic import SecretStr
    from sqlalchemy import func, select

    from app import ingestion
    from app.config import settings
    from app.models import TranscriptRequest
    from app.services import supadata

    with ingestion.sessions() as db:
        before = db.scalar(select(func.count()).select_from(TranscriptRequest))
    monkeypatch.setattr(settings, "supadata_api_key", SecretStr("fixture-only"))
    monkeypatch.setattr(settings, "supadata_request_limit", before + 2)
    calls = []

    def request(*args):
        calls.append(1)
        if len(calls) == 1:
            raise TimeoutError
        return {"content": [{"text": "A new idea", "offset": 1500}], "lang": "en"}

    monkeypatch.setattr(supadata, "request", request)
    path = add(reader, WATCH, "youtube")
    assert (
        reader.get(path).json()["progress"]["stage"] == "Transcript assistance required"
    )
    assert reader.post(path + "/retry").status_code == 202
    assert "two minutes" in reader.get(path).json()["error"]
    original = embeddings.embed
    monkeypatch.setattr(
        embeddings, "embed", lambda *a: (_ for _ in ()).throw(TimeoutError())
    )
    path = add(reader, "https://youtu.be/abcdefghijk", "youtube")
    assert reader.get(path).json()["status"] == "failed"
    monkeypatch.setattr(embeddings, "embed", original)
    assert reader.post(path + "/retry").status_code == 202
    result = reader.get(path).json()
    assert result["status"] == "completed" and result["source_info"][
        "transcript"
    ].startswith("Supadata")
    reader.delete(path)
    other = add(reader, "https://youtu.be/abcdefghijl", "youtube")
    assert "allowance" in reader.get(other).json()["error"]
    assert len(calls) == 2

import json
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

import pytest
from pydantic import SecretStr

from app.config import settings
from app.services import supadata, video

URL = "https://www.youtube.com/watch?v=abcdefghijk"


def test_automatic_fallback_and_explicit_override(monkeypatch):
    calls = []

    def missing(*args):
        raise TimeoutError

    def fallback(url, meta):
        calls.append(url)
        assert meta["preferred_language"] == "hi"
        return "0:12 First line"

    monkeypatch.setattr(video, "discover", missing)
    info = {"preferred_language": "hi"}
    assert video.transcript(URL, None, None, info, fallback=fallback)[1] == [
        (12, "First line")
    ]
    assert not video.transcript(URL, "Untimed", None, info, fallback=fallback)[0][
        "timed"
    ]
    monkeypatch.setattr(video, "captions", missing)
    with pytest.raises(video.ImportProblem):
        video.transcript(URL, None, "https://example.org/a", info, fallback=fallback)
    monkeypatch.setattr(video, "discover", lambda *a: "https://example.org/a")
    monkeypatch.setattr(video, "captions", lambda *a: "0:14 Published")
    assert video.transcript(URL, None, None, info, fallback=fallback)[1][0][0] == 14
    assert calls == [URL]


@pytest.fixture
def transport(monkeypatch):
    client = Mock()
    monkeypatch.setattr(settings, "supadata_api_key", SecretStr("fixture-only"))
    monkeypatch.setattr(settings, "supadata_request_limit", 1)
    monkeypatch.setattr(supadata, "reserve", Mock())
    monkeypatch.setattr(supadata.urllib3, "PoolManager", lambda: client)
    monkeypatch.setattr(supadata, "time", Mock(monotonic=lambda: 0))
    monkeypatch.setattr(supadata, "_next_request", 0)
    return client.request


def reply(code, data=None):
    r = Mock(status=code)
    r.stream.return_value = [json.dumps(data).encode()]
    return r


@pytest.mark.parametrize("code", [302, 400, 401, 402, 403, 404, 422, 429, 500, 503])
def test_declined(transport, code):
    transport.return_value = reply(code)
    with pytest.raises(video.ImportProblem) as e:
        supadata.retrieve(URL, {}, Mock())
    assert "fixture-only" not in str(e.value)
    assert transport.call_count == 1
    assert not transport.call_args.kwargs["redirect"]
    if code == 402:
        assert "allowance" in str(e.value)


def test_no_key_or_timeout(transport, monkeypatch):
    transport.side_effect = TimeoutError("private")
    with pytest.raises(video.ImportProblem, match="temporarily"):
        supadata.retrieve(URL, {}, Mock())
    monkeypatch.setattr(settings, "supadata_api_key", SecretStr(""))
    with pytest.raises(video.ImportProblem, match="publisher"):
        supadata.retrieve(URL, {}, Mock())
    assert transport.call_count == 1


def test_native_only_async(transport):
    data = {
        "lang": "hi",
        "availableLangs": ["hi", "en"],
        "content": [{"offset": 1250, "duration": 300, "text": "नमस्ते"}],
    }
    transport.side_effect = [
        reply(202, {"jobId": "safe-id"}),
        reply(200, {"status": "completed", "result": data}),
    ]
    meta = {"preferred_language": "hi"}
    raw = supadata.retrieve(URL, meta, Mock())
    first = transport.call_args_list[0]
    assert parse_qs(urlsplit(first.args[1]).query) == {
        "url": [URL],
        "lang": ["hi"],
        "mode": ["native"],
        "text": ["false"],
    }
    assert first.kwargs["headers"]["x-api-key"] == "fixture-only"
    cue = video.parse(raw, meta)[0]
    assert meta["language"] == "hi" and (cue.start, cue.duration, cue.text) == (
        1.25,
        0.3,
        "नमस्ते",
    )


@pytest.mark.parametrize(
    "data",
    [{"content": []}, {"content": [{"text": "Missing time"}]}, {"jobId": "../bad"}],
)
def test_invalid_or_absent(transport, data):
    transport.return_value = reply(200, data)
    with pytest.raises(video.ImportProblem):
        supadata.retrieve(URL, {}, Mock())
    assert transport.call_count == 1


def test_pasted_timestamp_styles():
    text = (
        "• (0:02) First\n[01:03.250]Second\ncontinued\n00:02:00 — Third\n2:30\nFourth"
    )
    assert video.timeline(text) == [
        (2, "First"),
        (63, "Second continued"),
        (120, "Third"),
        (150, "Fourth"),
    ]
    assert video.timeline("A line without time") == [(None, "A line without time")]

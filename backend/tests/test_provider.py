import pytest

from app.services import video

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

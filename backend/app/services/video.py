"""YouTube metadata and publisher-provided captions. Never fetch video or audio."""

import html
import json
import re
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

from bs4 import BeautifulSoup

from .public_web import HTML, ImportProblem, clean_url, fetch

HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "youtu.be",
    "www.youtube-nocookie.com",
}
CAPTIONS = {
    "text/vtt",
    "text/plain",
    "application/x-subrip",
    "application/octet-stream",
}
# Publisher pages with explicit YouTube video IDs and English caption tracks.
PUBLISHERS = {"20SHvU2PKsM": "https://www.w3.org/WAI/videos/standards-and-benefits/"}

PUBLISHERS.update(
    {
        key: "https://www.w3.org/WAI/perspective-videos/" + slug + "/"
        for key, slug in {
            "93UgG72os8M": "keyboard",
            "Hui87z2Vx8o": "contrast",
            "tfkzj5VC9P8": "layout",
            "8Rn5pXCdZWU": "speech",
            "CzfKB3PuuIY": "controls",
            "iWO5N3n1DXU": "captions",
            "rbiI65Jcz5s": "customizable",
            "7RHG_XiQ0ck": "voice",
            "BYRxF2yInfA": "understandable",
            "E1fEv4Vpexg": "notifications",
        }.items()
    }
)


def canonical(url):
    parts = urlsplit(clean_url(url))
    if parts.hostname not in HOSTS:
        raise ImportProblem("Enter a YouTube video link.")
    if parts.hostname == "youtu.be":
        key = parts.path[1:]
    elif parts.path == "/watch":
        key = parse_qs(parts.query).get("v", [""])[0]
    elif parts.path.startswith(("/embed/", "/shorts/", "/live/")):
        key = parts.path.split("/")[-1]
    else:
        key = ""
    if not re.fullmatch(r"[\w-]{11}", key, re.ASCII):
        raise ImportProblem("Use a single YouTube video URL.")
    return "https://www.youtube.com/watch?v=" + key


def captions(url, key):
    raw, final, mime = fetch(url, CAPTIONS | HTML)
    if mime in HTML:
        page = BeautifulSoup(raw, "html.parser")
        video = page.find("video", attrs={"data-youtube-id": key})
        if not video:
            raise ImportProblem("Use a direct VTT or SRT captions link for this video.")
        track = video.select_one('track[srclang="en"][src]') or video.select_one(
            'track[kind="captions"][src]'
        )
        if not track:
            raise ImportProblem("This publisher has no available caption track.")
        raw, _, _ = fetch(urljoin(final, track["src"]), CAPTIONS)
    text = raw.decode("utf-8-sig")
    if "-->" not in text:
        raise ImportProblem("Use a timed VTT or SRT caption file.")
    return text


STAMP = re.compile(
    r"^\[?(?:(\d{1,3}):)?(\d{1,2}):([0-5]\d)(?:[.,]\d+)?\]?(?:\s+|$)(.*)$"
)


def timeline(text):
    """Parse VTT, SRT, timestamp lines or untimed pasted text."""
    text = text.replace("\r", "").strip()
    timed = "-->" in text
    cues = []
    if timed:
        for block in re.split(r"\n[ \t]*\n", text):
            lines = block.strip().splitlines()
            for i, line in enumerate(lines):
                if "-->" not in line:
                    continue
                match = STAMP.match(line.strip())
                if match:
                    content = html.unescape(
                        re.sub(r"<[^>]*>", "", " ".join(lines[i + 1 :]))
                    ).strip()
                    if content:
                        cues.append((match, content))
                break
    else:
        for line in text.splitlines():
            match = STAMP.match(line.strip())
            if match:
                cues.append((match, match[4]))
            elif cues:
                cues[-1] = (cues[-1][0], cues[-1][1] + " " + line)
        if not cues and text:
            return [(None, text)]
    groups = []
    for match, content in cues:
        seconds = int(match[1] or 0) * 3600 + int(match[2]) * 60 + int(match[3])
        if not content.strip():
            continue
        if groups and seconds < groups[-1][0]:
            raise ImportProblem("Transcript timestamps must be in order.")
        if not groups or seconds - groups[-1][0] >= 25 or len(groups[-1][1]) > 900:
            groups.append((seconds, content.strip()))
        else:
            groups[-1] = (groups[-1][0], groups[-1][1] + " " + content.strip())
    if not groups:
        raise ImportProblem(
            "No readable captions. Paste a transcript with optional timestamps."
        )
    return groups


def video(url, manual, provided):
    key = url.split("v=")[1]
    try:
        raw, _, _ = fetch(
            "https://www.youtube.com/oembed?"
            + urlencode({"url": url, "format": "json"}),
            {"application/json"},
            fixed_host="www.youtube.com",
        )
        meta = json.loads(raw)
    except (ImportProblem, ValueError):
        if not manual:
            raise ImportProblem(
                "Video unavailable, private or restricted. Check the video or paste an authorized transcript."
            ) from None
        meta = {}
    info = {"author": meta.get("author_name", ""), "publisher": "YouTube"}
    if manual:
        info["transcript"] = "Pasted transcript"
        text = manual
    else:
        link = provided or PUBLISHERS.get(key)
        if not link:
            raise ImportProblem(
                "No supported public caption source found. Add a caption URL or paste a permitted transcript and retry."
            )
        text = captions(link, key)
        info["captions_url"] = link
        info["transcript"] = "Linked captions" if provided else "Publisher captions"
    return meta.get("title", ""), info, timeline(text)

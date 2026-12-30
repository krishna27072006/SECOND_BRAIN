"""YouTube metadata and publisher-provided captions. Never fetch video or audio."""

import base64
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
    if url.startswith(GITHUB) and re.fullmatch(
        r"\d{4}/[a-z0-9-]+/english/captions.srt", url[len(GITHUB) :]
    ):
        raw = repository_file(url)
        mime = "text/plain"
        final = url
    else:
        raw, final, mime = fetch(url, CAPTIONS | HTML)
    if mime in HTML:
        page = BeautifulSoup(raw, "html.parser")
        video = page.find("video", attrs={"data-youtube-id": key})
        if not video:
            # Some publishers identify the video through a canonical embed.
            for frame in page.select("iframe[src]"):
                try:
                    if canonical(urljoin(final, frame["src"])).endswith("v=" + key):
                        videos = page.select("video")
                        if len(videos) == 1 and not videos[0].get("data-youtube-id"):
                            video = videos[0]
                            break
                except ImportProblem:
                    continue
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


def metadata(url):
    raw, _, _ = fetch(
        "https://www.youtube.com/oembed?" + urlencode({"url": url, "format": "json"}),
        {"application/json"},
        fixed_host="www.youtube.com",
    )
    try:
        data = json.loads(raw)
        title = " ".join(data["title"].split())[:200]
    except (ValueError, KeyError, TypeError, AttributeError):
        raise ImportProblem("YouTube metadata was unreadable. Retry later.") from None
    info = {
        "author": str(data.get("author_name", ""))[:200],
        "publisher": "YouTube",
        "video_title": title,
    }
    thumbnail = data.get("thumbnail_url", "")
    if isinstance(thumbnail, str) and re.fullmatch(
        r"https://i.ytimg.com/vi/" + url.split("v=")[1] + r"/[a-z]+\.jpg", thumbnail
    ):
        info["thumbnail"] = thumbnail
    return title, info


def transcript(url, manual, provided, info):
    key = url.split("v=")[1]
    if manual:
        return {"transcript": "Pasted transcript"}, timeline(manual)
    link = provided or discover(key, info)
    if not link:
        raise ImportProblem(
            "No matching publisher captions found. Paste an authorized transcript or supply a caption file or link, then retry."
        )
    try:
        text = captions(link, key)
    except UnicodeError:
        raise ImportProblem("Use UTF-8 captions or paste the transcript.") from None
    return {
        "captions_url": link,
        "transcript": "Linked captions" if provided else "Publisher captions",
    }, timeline(text)


GITHUB = "https://api.github.com/repos/3b1b/captions/contents/"


def repository_file(url):
    raw, _, _ = fetch(url, {"application/json"}, fixed_host="api.github.com")
    try:
        return base64.b64decode(json.loads(raw)["content"])
    except (ValueError, KeyError, TypeError):
        raise ImportProblem(
            "Publisher caption file unavailable. Supply a transcript."
        ) from None


def words(title):
    return set(re.findall(r"[a-z0-9]+", title.lower()))


def discover(key, info):
    # Fetch only public publisher indexes. Never send the user's URL or ID to a search service.
    title = words(info.get("video_title", ""))
    author = info.get("author")
    if author == "3Blue1Brown":
        try:
            lessons = json.loads(repository_file(GITHUB + "app/src/data/lessons.json"))
            matches = [
                row for row in lessons if re.fullmatch(r"\d{4}/[a-z0-9-]+", row["path"])
            ]
            if not matches or not title:
                return None

            def score(row):
                tokens = words(row["title"])
                return len(title & tokens) / len(title | tokens)

            best = max(matches, key=score)
            if score(best) < 0.45:
                return None
            folder = GITHUB + best["path"] + "/"
            if canonical(
                repository_file(folder + "video_url.txt").decode().strip()
            ).endswith("v=" + key):
                return folder + "english/captions.srt"
        except (
            KeyError,
            TypeError,
            AttributeError,
            json.JSONDecodeError,
            UnicodeError,
        ):
            raise ImportProblem(
                "Publisher index unavailable. Supply a transcript."
            ) from None
    if author == "W3C Web Accessibility Initiative (WAI)":
        index = "https://www.w3.org/WAI/" + (
            "perspective-videos/"
            if "perspectives" in title
            else "fundamentals/accessibility-intro/"
        )
        raw, final, _ = fetch(index, HTML, fixed_host="www.w3.org")
        page = BeautifulSoup(raw, "html.parser")
        links = page.select(
            'main a[href^="/WAI/perspective-videos/"]'
            if "perspectives" in title
            else 'a[href^="/WAI/videos/"]'
        )
        if links:
            candidate = max(
                links, key=lambda a: len(title & words(a.get_text(" ", strip=True)))
            )
            # captions() verifies the publisher's video ID before following any track.
            return urljoin(final, candidate["href"])
    return None

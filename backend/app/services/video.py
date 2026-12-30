"""YouTube metadata and publisher-provided captions. Never fetch video or audio."""

import base64
import json
import re
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

from bs4 import BeautifulSoup

from .captions import grouped, parse, priority, timeline
from .public_web import HTML, ImportProblem, clean_url, fetch

__all__ = ["canonical", "captions", "discover", "metadata", "timeline", "transcript"]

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


def captions(url, key, info=None):
    if info is None:
        info = {}
    if url.startswith("https://lexfridman.com/") and "-transcript" in url:
        page = BeautifulSoup(
            fetch(url, HTML, fixed_host="lexfridman.com")[0], "html.parser"
        )
        lines = []
        for segment in page.select(".ts-segment"):
            tag = segment.select_one(".ts-timestamp a[href]")
            if not tag or canonical(tag["href"]) != canonical(
                "https://youtu.be/" + key
            ):
                raise ImportProblem("The podcast transcript does not match this video.")
            stamp = tag.get_text(strip=True).strip("()")
            segment.select_one(".ts-timestamp").decompose()
            lines.append(stamp + " " + segment.get_text(" ", strip=True))
        info.update(language="en", available_languages=["en"])
        return "\n".join(lines)
    if url.startswith(GITHUB) and re.fullmatch(
        r"\d{4}/[a-z0-9-]+/[a-z-]+/(?:captions|auto_generated)\.srt", url[len(GITHUB) :]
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
        tracks = video.select(
            'track[src]:is([kind="captions"],[kind="subtitles"],:not([kind]))'
        )
        if not tracks:
            raise ImportProblem("This publisher has no available caption track.")

        def generated(track):
            return bool(
                re.search(
                    r"auto[-_ ]?generated|\basr\b",
                    track.get("label", "") + " " + track["src"],
                    re.IGNORECASE,
                )
            )

        track = min(
            tracks,
            key=lambda t: (
                priority(t.get("srclang"), info.get("preferred_language")),
                generated(t),
            ),
        )
        info["available_languages"] = list(
            dict.fromkeys(t.get("srclang", "und")[:24] for t in tracks)
        )[:100]
        info["language"] = track.get("srclang", "")[:24]
        if generated(track):
            info["caption_type"] = "automatic"
        raw, _, _ = fetch(urljoin(final, track["src"]), CAPTIONS)
    text = raw.decode("utf-8-sig")
    if "-->" not in text:
        raise ImportProblem("Use a timed VTT or SRT caption file.")
    return text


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


class AssistanceRequired(ImportProblem):
    """No automatic source returned usable captions."""


def transcript(url, manual, provided, info, stage=lambda name: None, fallback=None):
    key = url.split("v=")[1]
    meta = {"preferred_language": info.get("preferred_language")}
    cached = bool(info.get("cached") and manual)
    if cached:
        meta.update(
            {
                k: v
                for k, v in info.items()
                if k
                in {
                    "transcript",
                    "language",
                    "caption_type",
                    "available_languages",
                    "captions_url",
                    "language_inferred",
                }
            }
        )
    if manual:
        if not cached:
            meta["transcript"] = "Supplied transcript"
        stage("Preparing transcript chunks")
        cues = parse(manual, meta, key)
    else:
        try:
            link = provided or discover(key, dict(info), meta)
            if not link:
                raise ImportProblem("No matching publisher transcript found.")
            stage("Retrieving transcript")
            manual = captions(link, key, meta)
            meta.update(
                captions_url=link,
                transcript="Linked captions" if provided else "Publisher captions",
            )
            cues = parse(manual, meta, key)
        except (
            ImportProblem,
            UnicodeError,
            TimeoutError,
            ValueError,
            AttributeError,
        ) as exc:
            # An explicit caption URL must never silently switch to a different track.
            if provided:
                if isinstance(exc, ImportProblem):
                    raise
                raise ImportProblem(
                    "Check the linked captions or supply UTF-8 text."
                ) from None
            if not fallback:
                raise AssistanceRequired(
                    "No matching publisher transcript found. Supply an authorized transcript."
                ) from None
            meta = {"preferred_language": info.get("preferred_language")}
            try:
                manual = fallback(url, meta)
                cues = parse(manual, meta, key)
            except ImportProblem as error:
                raise AssistanceRequired(str(error)) from None
        stage("Preparing transcript chunks")
    meta["timed"] = cues[0].start is not None
    meta["_raw"] = manual
    return meta, grouped(cues, meta.setdefault("_offsets", []))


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


LANGS = {
    "english": "en",
    "hindi": "hi",
    "spanish": "es",
    "french": "fr",
    "german": "de",
    "portuguese": "pt",
    "chinese": "zh",
    "japanese": "ja",
    "korean": "ko",
    "italian": "it",
    "arabic": "ar",
    "russian": "ru",
    "bengali": "bn",
    "tamil": "ta",
    "telugu": "te",
    "urdu": "ur",
    "turkish": "tr",
}


def discover(key, info, meta=None):
    if meta is None:
        meta = {}
    if info.get("author") == "Lex Fridman":
        page = BeautifulSoup(
            fetch("https://lexfridman.com/podcast/", HTML, fixed_host="lexfridman.com")[
                0
            ],
            "html.parser",
        )
        for item in page.select(".episode-item"):
            if any(
                a["href"].split("&")[0] == "https://www.youtube.com/watch?v=" + key
                for a in item.select("a[href]")
            ):
                link = item.select_one('a[href*="-transcript"]')
                return (
                    link["href"]
                    if link and link["href"].startswith("https://lexfridman.com/")
                    else None
                )
        return None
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
                entries = json.loads(
                    fetch(folder, {"application/json"}, fixed_host="api.github.com")[0]
                )
                choices = [
                    r["name"]
                    for r in entries
                    if r["type"] == "dir" and re.fullmatch("[a-z-]+", r["name"])
                ]
                meta["available_languages"] = [
                    LANGS.get(name, name) for name in choices
                ]
                for language in sorted(
                    choices,
                    key=lambda lang: priority(
                        LANGS.get(lang, lang), info.get("preferred_language")
                    ),
                )[:5]:
                    path = folder + language + "/"
                    files = {
                        r["name"]
                        for r in json.loads(
                            fetch(
                                path, {"application/json"}, fixed_host="api.github.com"
                            )[0]
                        )
                    }
                    for file in ["captions.srt", "auto_generated.srt"]:
                        if file in files:
                            meta["language"] = LANGS.get(language, language)
                            meta["caption_type"] = (
                                "automatic" if file.startswith("auto") else "publisher"
                            )
                            return path + file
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

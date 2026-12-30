"""Normalize authorized captions without translating them or guessing times."""

import html
import json
import math
import re
from dataclasses import dataclass

from langdetect import DetectorFactory, LangDetectException, detect

from .public_web import ImportProblem

DetectorFactory.seed = 0

STAMP = re.compile(
    r"^\[?(?:(\d{1,3}):)?(\d{1,3}):([0-5]\d)(?:[.,](\d+))?\]?(?:\s+|$)(.*)$"
)


@dataclass
class Cue:
    start: float | None
    text: str
    duration: float | None = None


def priority(code, preferred):
    code = (code or "").lower()
    if preferred and code == preferred.lower():
        return 0
    base = code.split("-")[0]
    for n, lang in enumerate([preferred, "en", "hi"], 1):
        if lang and base == lang.lower().split("-")[0]:
            return n
    return 4


def seconds(match):
    return (
        int(match[1] or 0) * 3600
        + int(match[2]) * 60
        + int(match[3])
        + float("0." + (match[4] or "0"))
    )


def exported(text, info, key):
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            if key and data.get("video_id", key) != key:
                raise ImportProblem("The transcript belongs to another video.")
            tracks = data.get("tracks", [data])
            if not tracks:
                raise ImportProblem("The export contains no caption tracks.")
            selected = min(
                tracks,
                key=lambda t: (
                    priority(t.get("language_code"), info.get("preferred_language")),
                    bool(t.get("is_generated")),
                ),
            )
            info["available_languages"] = [
                str(t.get("language_code", "und"))[:24] for t in tracks
            ][:100]
            info["language"] = str(selected.get("language_code") or "")[:24]
            if isinstance(selected.get("is_generated"), bool):
                info["caption_type"] = (
                    "automatic" if selected["is_generated"] else "manual"
                )
            data = selected.get("snippets", selected.get("segments"))
        if not isinstance(data, list):
            raise TypeError
        return [
            Cue(
                float(row["start"]),
                row["text"].strip(),
                float(row["duration"]) if row.get("duration") is not None else None,
            )
            for row in data
        ]
    except ImportProblem:
        raise
    except (
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        OverflowError,
        RecursionError,
    ):
        raise ImportProblem(
            "Check the caption JSON. Each segment needs start and text."
        ) from None


def parse(text, info, key=None):
    text = text.lstrip("\ufeff").replace("\r", "").strip()
    cues = []
    if text.startswith(("{", "[{", "[]")) or re.match(r"^\[\s*\{", text):
        cues = exported(text, info, key)
    elif "-->" in text:
        for block in re.split(r"\n[ \t]*\n", text):
            lines = block.strip().splitlines()
            for i, line in enumerate(lines):
                if "-->" not in line:
                    continue
                a, b = line.split("-->", 1)
                start, end = STAMP.match(a.strip()), STAMP.match(b.strip())
                if start and end:
                    content = html.unescape(
                        re.sub(r"<[^>]*>", "", " ".join(lines[i + 1 :]))
                    ).strip()
                    cues.append(
                        Cue(
                            seconds(start),
                            content,
                            round(seconds(end) - seconds(start), 6)
                            if seconds(end) >= seconds(start)
                            else None,
                        )
                    )
                break
    else:
        for line in text.splitlines():
            # Pasted captions may have parenthesized timestamps, dashes,
            # or a separate timestamp line. Never infer an absent cue time.
            line = re.sub(r"^[-•]\s+(?=[\[(]?\d+:)", "", line.strip())
            line = re.sub(
                r"^[\[(]?(\d{1,3}:\d{2}(?::\d{2})?(?:[.,]\d+)?)(?:[\])]\s*|\s*[-–—:]\s*|\s+)",
                r"\1 ",
                line,
            )
            stamp = STAMP.match(line)
            if stamp:
                cues.append(Cue(seconds(stamp), re.sub(r"^[-–—:]\s*", "", stamp[5])))
            elif cues:
                cues[-1].text += " " + line.strip()
        if not cues and text:
            cues = [Cue(None, text)]
    cues = [c for c in cues if c.text.strip()]
    if not cues:
        raise ImportProblem("No readable captions. Supply a non-empty transcript.")
    last = 0
    for c in cues:
        if c.start is not None:
            if not last <= c.start <= 3_600_000 or (
                c.duration is not None and not 0 <= c.duration <= 3_600_000
            ):
                raise ImportProblem(
                    "Use chronological timestamps with valid durations."
                )
            last = c.start
    sample = " ".join(c.text for c in cues)[:12000]
    hindi = len(re.findall(r"[\u0900-\u097F]", sample))
    latin = len(re.findall("[a-zA-Z]", sample))
    if not info.get("language"):
        try:
            info["language"] = detect(sample) if len(sample) >= 30 else "und"
        except LangDetectException:
            info["language"] = "und"
        info["language_inferred"] = True
    info["mixed_script"] = bool(
        hindi and latin and min(hindi, latin) > 0.05 * (hindi + latin)
    )
    info.setdefault("caption_type", "unknown")
    info["segment_count"] = len(cues)
    return cues


def grouped(cues, offsets=None):
    # Keep short videos granular. For podcasts, increase the target interval
    # and split on sentence boundaries while bounding the size of each group.
    interval = 90 if len(cues) > 1200 else 25 if len(cues) < 600 else 60
    groups = []
    if offsets is None:
        offsets = []
    for cue in cues:
        text = " ".join(cue.text.split())
        if not groups:
            offsets.append([] if cue.start is None else [[0, cue.start, cue.duration]])
            groups.append((cue.start, text))
            continue
        start, prev = groups[-1]
        span = cue.start - start
        if (
            len(prev) + len(text) > (2200 if len(cues) > 1200 else 1500)
            or span >= interval
            or (span >= interval * 0.8 and prev.endswith((".", "?", "!", "।")))
        ):
            offsets.append([] if cue.start is None else [[0, cue.start, cue.duration]])
            groups.append((cue.start, text))
        else:
            offsets[-1].append([len(prev) + 1, cue.start, cue.duration])
            groups[-1] = (start, prev + " " + text)
    return [(math.floor(t) if t is not None else None, s) for t, s in groups]


def timeline(text):
    return grouped(parse(text, {}))

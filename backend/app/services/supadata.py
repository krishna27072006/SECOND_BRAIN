"""Existing YouTube captions only. Never generate, translate or follow redirects."""

import json
import re
import time
from datetime import timedelta
from threading import Lock
from urllib.parse import urlencode

import urllib3
from sqlalchemy import func, select, text

from ..config import settings
from ..models import Document, TranscriptRequest
from .public_web import ImportProblem

ENDPOINT = "https://api.supadata.ai/v1/transcript"
MAX_BYTES = 4_000_000
UNAVAILABLE = (
    "No existing captions were available. Attach an authorized transcript below."
)
TEMPORARY = "The caption service is temporarily unavailable. Retry later or attach a transcript."
LIMIT = "The caption request allowance has been reached. Attach a transcript or retry later."
ERRORS = {
    400: UNAVAILABLE,
    404: UNAVAILABLE,
    422: UNAVAILABLE,
    401: "The caption service could not authenticate. Check server settings or attach a transcript.",
    403: "The caption service declined access. Attach an authorized transcript.",
    402: LIMIT,
    429: "The caption service is busy. Wait a minute or attach a transcript.",
}
_lock = Lock()
_next_request = 0.0


def reserve(progress):
    # Commit before sending. Timeouts and deleted resources still count.
    with progress.sessions.begin() as db:
        db.execute(text("SELECT pg_advisory_xact_lock(431009)"))
        doc = db.get(Document, progress.key, with_for_update=True)
        if not doc or doc.status != "processing" or doc.body:
            raise ImportProblem(UNAVAILABLE)
        since = func.now() - timedelta(days=31)
        usage = db.scalar(
            select(func.count())
            .select_from(TranscriptRequest)
            .where(TranscriptRequest.created_at >= since)
        )
        if usage >= settings.supadata_request_limit:
            raise ImportProblem(LIMIT)
        recent = db.scalar(
            select(TranscriptRequest.id)
            .where(
                TranscriptRequest.document_id == progress.key,
                TranscriptRequest.created_at >= func.now() - timedelta(minutes=2),
            )
            .limit(1)
        )
        if recent:
            raise ImportProblem(
                "A caption request was recently sent. Wait two minutes or attach a transcript."
            )
        db.add(TranscriptRequest(document_id=progress.key))


def request(client, url, secret, deadline):
    global _next_request
    with _lock:
        delay = max(0, _next_request - time.monotonic())
        if time.monotonic() + delay >= deadline:
            raise ImportProblem(TEMPORARY)
        time.sleep(delay)
        _next_request = time.monotonic() + 1.05
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise ImportProblem(TEMPORARY)
    response = client.request(
        "GET",
        url,
        headers={
            "x-api-key": secret,
            "Accept": "application/json",
            "Accept-Encoding": "identity",
        },
        redirect=False,
        retries=False,
        preload_content=False,
        timeout=urllib3.Timeout(connect=6, read=45, total=remaining),
    )
    try:
        if response.status not in (200, 202):
            raise ImportProblem(ERRORS.get(response.status, TEMPORARY))
        raw = bytearray()
        for part in response.stream(65536, decode_content=False):
            if time.monotonic() > deadline or len(raw) + len(part) > MAX_BYTES:
                raise ImportProblem(TEMPORARY)
            raw.extend(part)
        return json.loads(raw)
    finally:
        response.close()


def normalize(data, meta):
    rows = data["content"]
    if not isinstance(rows, list) or not rows:
        raise ImportProblem(UNAVAILABLE)

    def seconds(ms):
        if type(ms) not in (int, float) or not 0 <= ms <= 3_600_000_000:
            raise ValueError
        return ms / 1000

    cues = []
    for row in rows:
        value = row["text"]
        if not isinstance(value, str) or "\x00" in value:
            raise ValueError
        cues.append(
            {
                "start": seconds(row["offset"]),
                "duration": seconds(row["duration"])
                if row.get("duration") is not None
                else None,
                "text": value,
            }
        )

    def code(value):
        return (
            isinstance(value, str)
            and re.fullmatch(r"[a-zA-Z]{2,3}(?:-[a-zA-Z0-9]{2,8})*", value)
            and len(value) <= 24
        )

    lang = data.get("lang")
    meta.update(
        transcript="Supadata · existing captions",
        language=lang if code(lang) else "",
        available_languages=[v for v in (data.get("availableLangs") or []) if code(v)][
            :100
        ],
    )
    return json.dumps(cues, ensure_ascii=False)


def retrieve(url, meta, progress):
    secret = settings.supadata_api_key.get_secret_value().strip()
    if not secret or not settings.supadata_request_limit:
        raise ImportProblem(
            "No matching publisher transcript found. Attach an authorized transcript below."
        )
    params = {"url": url, "mode": "native", "text": "false"}
    if meta.get("preferred_language"):
        params["lang"] = meta["preferred_language"]
    progress("Retrieving transcript from Supadata")
    reserve(progress)
    client = urllib3.PoolManager()
    deadline = time.monotonic() + 95
    try:
        # Only retry a failed connection before sending. Never resubmit an ambiguous read.
        for attempt in range(2):
            try:
                data = request(
                    client, ENDPOINT + "?" + urlencode(params), secret, deadline
                )
                break
            except urllib3.exceptions.NewConnectionError:
                if attempt:
                    raise
        if "jobId" in data:
            job = data["jobId"]
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", job):
                raise ValueError
            for _ in range(18):
                time.sleep(4)
                status = request(client, ENDPOINT + "/" + job, secret, deadline)
                if status["status"] == "completed":
                    data = status["result"]
                    break
                if status["status"] == "failed":
                    raise ImportProblem(UNAVAILABLE)
            else:
                raise ImportProblem(TEMPORARY)
        return normalize(data, meta)
    except ImportProblem:
        raise
    except (
        urllib3.exceptions.HTTPError,
        OSError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        OverflowError,
        RecursionError,
    ):
        raise ImportProblem(TEMPORARY) from None
    finally:
        client.clear()

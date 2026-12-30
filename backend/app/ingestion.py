import logging
import re
import time
import unicodedata
from hashlib import sha256
from uuid import UUID

import pymupdf
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from .ai import embeddings
from .config import settings
from .database import engine
from .models import Chunk, Document
from .reembed import ensure_compatible, lock_writes
from .services import supadata
from .services.progress import Progress
from .services.public_web import ImportProblem, article
from .services.storage import location, pdf_lock
from .services.video import AssistanceRequired, metadata, transcript

sessions = sessionmaker(engine, expire_on_commit=False)
ACTIVE = ("pending", "processing")


class ExtractionError(Exception):
    pass


def recover():
    with sessions.begin() as db:
        ensure_compatible(db)
        db.execute(
            update(Document)
            .where(Document.status.in_(ACTIVE))
            .values(
                status="failed", error="Processing was interrupted. Retry to resume."
            )
        )


def split(text: str):
    text = unicodedata.normalize("NFC", text.replace("\x00", ""))
    text = re.sub(r"[^\S\n]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    # Estimate tokens with bounded word fragments; preserve the original whitespace.
    spans = [m.span() for m in re.finditer(r"\w{1,5}|[^\s\w]", text)]
    step = settings.chunk_size - settings.chunk_overlap
    for start in range(0, len(spans), step):
        end = min(start + settings.chunk_size, len(spans))
        yield text[spans[start][0] : spans[end - 1][1]]
        if end == len(spans):
            break


def pages(document):
    if document.source_type == "note":
        yield None, document.body
        return
    with pdf_lock, pymupdf.open(location(document.workspace_id, document.id)) as pdf:
        for page in pdf:
            yield page.number + 1, page.get_text(sort=True)


def extract(document, segments=None, offsets=None, stored=None):
    pieces = []
    length = 0
    for i, (page, text) in enumerate(pages(document) if segments is None else segments):
        length += len(text)
        if length > 1_000_000:
            raise ExtractionError("Too much text. Try a shorter resource.")
        cursor = 0
        for content in split(text):
            if stored is not None:
                times = offsets[i] if offsets else []
                if times:
                    start = unicodedata.normalize("NFC", text).find(content, cursor)
                    start = max(start, 0)
                    cursor = start + 1
                    page = int(next(t[1] for t in reversed(times) if t[0] <= start))
                    times = [
                        [max(0, pos - start), t, d]
                        for pos, t, d in times
                        if pos < start + len(content)
                    ]
                stored.append(times or None)
            pieces.append((page, content))
            if len(pieces) > 500:
                raise ExtractionError("Too many chunks. Split the resource.")
    if not pieces:
        raise ExtractionError("No readable text. Scanned PDFs need OCR before upload.")
    return pieces


def video_batches(doc, pieces, stored, progress):
    # Incomplete documents are excluded from every retrieval query. Only
    # reuse a contiguous prefix from this exact document, model and timing.
    model, dim = embeddings.profile()
    with sessions.begin() as db:
        saved = db.scalars(
            select(Chunk).where(Chunk.document_id == doc.id).order_by(Chunk.position)
        ).all()
        offset = len(saved)
        if offset > len(pieces) or any(
            c.position != i
            or (c.seconds, c.content) != pieces[i]
            or c.cue_times != stored[i]
            or c.embedding_model != model
            or len(c.embedding) != dim
            for i, c in enumerate(saved)
        ):
            db.execute(delete(Chunk).where(Chunk.document_id == doc.id))
            offset = 0
    for start in range(offset, len(pieces), 16):
        texts = [t for _, t in pieces[start : start + 16]]
        progress("Generating embeddings", start, len(pieces))
        try:
            name, batch = embeddings.embed(texts)
        except Exception as exc:
            if getattr(exc, "code", None) != 429 or "perday" in str(exc).lower():
                raise
            progress("Rate limited · retrying in one minute", start, len(pieces))
            time.sleep(62)
            name, batch = embeddings.embed(texts)
        if (
            model != name
            or len(batch) != len(texts)
            or any(len(v) != dim for v in batch)
        ):
            raise ValueError("Embedding profile changed")
        with sessions.begin() as db:
            current = db.get(Document, doc.id, with_for_update=True)
            if not current or current.status != "processing":
                raise RuntimeError("Job ended")
            lock_writes(db)
            ensure_compatible(db)
            for i, vector in enumerate(batch, start):
                seconds, content = pieces[i]
                db.add(
                    Chunk(
                        document_id=doc.id,
                        position=i,
                        cue_times=stored[i],
                        seconds=seconds,
                        content=content,
                        embedding_model=model,
                        embedding=vector,
                    )
                )
    progress("Finalizing resource", len(pieces), len(pieces))


def process(document_id: UUID):
    # Claim exactly once. Do not hold a connection while extracting or calling AI.
    with sessions.begin() as db:
        doc = db.scalar(
            update(Document)
            .where(Document.id == document_id, Document.status == "pending")
            .values(status="processing")
            .returning(Document)
        )
    if doc is None:
        return
    progress = Progress(sessions, document_id) if doc.source_type == "youtube" else None
    assistance = False
    stored = []
    message = "Could not read the source. Check the original and retry."
    try:
        if doc.source_url:
            info = doc.source_info or {}
            if doc.source_type == "website":
                title, meta, segments = article(doc.source_url)
            else:
                progress("Fetching video information")
                title = ""
                try:
                    if info.get("cached") and doc.body:
                        title, details = info.get("video_title", ""), {}
                    else:
                        title, details = metadata(doc.source_url)
                except ImportProblem:
                    if not doc.body and not info.get("captions_url"):
                        raise
                else:
                    with sessions.begin() as db:
                        current = db.get(Document, document_id, with_for_update=True)
                        if not current or current.status != "processing":
                            return
                        info = {**current.source_info, **details}
                        current.source_info = info
                        if title and info.get("auto_title"):
                            current.title = title
                progress(
                    "Searching for available captions"
                    if not doc.body
                    else "Reading saved transcript"
                )
                meta, segments = transcript(
                    doc.source_url,
                    doc.body,
                    info.get("captions_url"),
                    info,
                    progress,
                    fallback=lambda url, meta: supadata.retrieve(url, meta, progress),
                )
            raw = meta.pop("_raw", None)
            pieces = extract(doc, segments, meta.pop("_offsets", None), stored)
            digest = sha256(
                " ".join(" ".join(t.split()) for _, t in segments).encode()
            ).hexdigest()
            with sessions.begin() as db:
                current = db.get(Document, document_id, with_for_update=True)
                if not current or current.status != "processing":
                    return
                if raw:
                    current.body = raw
                    meta["cached"] = True
                current.content_hash = digest
                if title and info.get("auto_title"):
                    current.title = " ".join(title.split())[:200] or current.title
                current.source_info = {**current.source_info, **meta}
        else:
            pieces = extract(doc)
        message = (
            "Embedding failed. Check the model configuration or connection and retry."
        )
        texts = [content for _, content in pieces]
        if progress:
            video_batches(doc, pieces, stored, progress)
        else:
            model, vectors = embeddings.embed(texts)
        message = "Could not save chunks. Please retry."
        with sessions.begin() as db:
            current = db.get(Document, document_id, with_for_update=True)
            if not current or current.status != "processing":
                return
            lock_writes(db)
            ensure_compatible(db)
            if not progress:
                if any(
                    (model, len(vector)) != embeddings.profile() for vector in vectors
                ):
                    raise ValueError("Unexpected embedding profile")
                db.execute(delete(Chunk).where(Chunk.document_id == document_id))
                for position, ((page, content), vector) in enumerate(
                    zip(pieces, vectors, strict=True)
                ):
                    db.add(
                        Chunk(
                            document_id=document_id,
                            position=position,
                            cue_times=stored[position] if stored else None,
                            page=page if doc.source_type == "pdf" else None,
                            seconds=page if doc.source_type == "youtube" else None,
                            content=content,
                            embedding_model=model,
                            embedding=vector,
                        )
                    )
            if progress:
                db.flush()
                current.source_info = {
                    **current.source_info,
                    "progress": progress.snapshot(
                        "Ready for AI chat", len(pieces), len(pieces)
                    ),
                }
            current.graph_status = (
                "queued"
                if settings.graph_auto and settings.gemini_api_key.get_secret_value()
                else "idle"
            )
            current.graph_error = None
            current.status = "completed"
            current.chunk_count = len(pieces)
            current.error = None
        return
    except IntegrityError as exc:
        if getattr(exc.orig, "sqlstate", None) == "23505":
            message = "This content is already in your library."
    except (ImportProblem, ExtractionError) as exc:
        assistance = isinstance(exc, AssistanceRequired)
        message = str(exc)
    except Exception as exc:  # noqa: BLE001 - provider errors must not expose document text or credentials
        if getattr(exc, "code", None) == 429:
            message = "Gemini quota reached. Retry later to resume from saved batches."
        elif "timeout" in type(exc).__name__.lower():
            message = "Embedding timed out. Retry to resume from saved batches."
        logging.getLogger(__name__).warning(
            "Ingestion failed for %s (%s)", document_id, type(exc).__name__
        )
    with sessions.begin() as db:
        failed = db.get(Document, document_id, with_for_update=True)
        if failed and failed.status == "processing":
            if progress:
                last = failed.progress or {}
                failed.source_info = {
                    **failed.source_info,
                    "progress": progress.snapshot(
                        "Transcript assistance required" if assistance else "Failed",
                        last.get("processed", 0),
                        last.get("total"),
                    ),
                }
            failed.status = "failed"
            failed.error = message

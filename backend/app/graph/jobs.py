"""One worker with PostgreSQL-backed, document-local queue state."""

import asyncio
import logging
import re

from sqlalchemy import delete, select, text, update

from .. import ingestion
from ..config import settings
from ..models import Chunk, Document, Entity, Evidence, Relation
from .canonical import reconcile
from .extract import extract, passages

ACTIVE = ("queued", "extracting", "retrying")


def serialize(db, workspace):
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key,5))"),
        {"key": str(workspace)},
    )


def prune(db, workspace):
    for model, column in (
        (Relation, Evidence.relation_id),
        (Entity, Evidence.entity_id),
    ):
        supported = (
            select(Evidence.id)
            .where(Evidence.workspace_id == workspace, column == model.id)
            .exists()
        )
        db.execute(
            delete(model)
            .where(model.workspace_id == workspace, ~supported)
            .execution_options(synchronize_session=False)
        )


def recover():
    with ingestion.sessions.begin() as db:
        db.execute(
            update(Document)
            .where(Document.graph_status.in_(ACTIVE[1:]))
            .values(graph_status="queued", graph_error=None)
        )


def sample(rows, limit):
    # Select a high-signal sentence from each region, penalizing repeated text.
    n = min(len(rows), limit)
    selected = []
    known = set()

    def quality(row):
        terms = set(re.findall(r"\w{3,}", row.content.casefold()))
        cues = re.findall(
            r"\b(?:uses?|supports?|depends|includes?|subset|requires?|enables?|causes?|built|part of|is a|है|हैं)\b",
            row.content,
            re.IGNORECASE,
        )
        return (
            min(4, len(cues)) * 4
            + min(15, len(terms - known))
            - min(10, len(terms & known))
        )

    for i in range(n):
        part = rows[i * len(rows) // n : (i + 1) * len(rows) // n]
        best = max(part, key=quality)
        selected.append(best)
        known.update(re.findall(r"\w{3,}", best.content.casefold()))
    return selected


def claim():
    with ingestion.sessions.begin() as db:
        doc = db.scalar(
            select(Document)
            .where(Document.status == "completed", Document.graph_status == "queued")
            .order_by(Document.created_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if not doc:
            return None
        doc.graph_status = "extracting"
        seen = set(doc.graph_seen if doc.graph_enrich else [])
        rows = db.execute(
            select(Chunk.id, Chunk.content, Chunk.seconds, Chunk.cue_times)
            .where(Chunk.document_id == doc.id)
            .order_by(Chunk.position)
        ).all()
        available = [r for r in rows if str(r.id) not in seen]
        chosen = sample(available, settings.graph_chunks)
        spans = {}
        # Share the 100 sentence budget so a dense opening cannot starve later regions.
        for i, row in enumerate(chosen):
            group = list(passages([row]).values())
            budget = (100 - len(spans)) // (len(chosen) - i)
            if len(group) > budget:
                group.sort(
                    key=lambda x: bool(
                        re.search(
                            r"\b(uses?|depends|requires?|supports?|subset|part of|type of|based on|component|is a)\b",
                            x[1],
                            re.IGNORECASE,
                        )
                    ),
                    reverse=True,
                )
            for item in group[:budget]:
                spans[len(spans) + 1] = item
        return (doc.id, doc.content_hash, [str(r.id) for r in chosen]), spans


def current(db, token):
    doc = db.get(Document, token[0], with_for_update=True)
    if (
        doc
        and doc.status == "completed"
        and doc.content_hash == token[1]
        and doc.graph_status in ACTIVE[1:]
    ):
        return doc
    return None


def state(token, status, error=None):
    with ingestion.sessions.begin() as db:
        doc = current(db, token)
        if not doc:
            return False
        doc.graph_status = status
        doc.graph_error = error
        return True


def publish(token, spans, result):
    nodes, links = result
    with ingestion.sessions.begin() as db:
        doc = current(db, token)
        if not doc:
            return
        w = doc.workspace_id
        serialize(db, w)
        if not doc.graph_enrich:
            db.execute(delete(Evidence).where(Evidence.document_id == doc.id))
            doc.graph_seen = []
        doc.graph_seen = list(dict.fromkeys(doc.graph_seen + token[2]))
        doc.graph_enrich = False

        def record(model, extra, **match):
            row = db.scalar(select(model).filter_by(workspace_id=w, **match))
            if not row:
                row = model(workspace_id=w, **match, **extra)
                db.add(row)
                db.flush()
            return row.id

        def proof(i, **values):
            cid, quote, seconds = spans[i]
            db.add(
                Evidence(
                    workspace_id=w,
                    document_id=doc.id,
                    chunk_id=cid,
                    quote=quote,
                    seconds=seconds,
                    model=settings.gemini_chat_model,
                    **values,
                )
            )

        ids = {}
        for (identity, i), (name, mention) in nodes.items():
            if identity not in ids:
                ids[identity] = record(
                    Entity, {"name": name}, normalized=identity[0], kind=identity[1]
                )
            proof(i, entity_id=ids[identity], mention=mention)
        for a, b, kind, i in links:
            rid = record(Relation, {}, source=ids[a], target=ids[b], kind=kind)
            proof(i, relation_id=rid)
        db.flush()
        prune(db, w)
        reconcile(db, w)
        doc.graph_status = (
            "ready"
            if nodes
            or db.scalar(
                select(Evidence.id).where(Evidence.document_id == doc.id).limit(1)
            )
            else "empty"
        )
        doc.graph_error = None


async def process(job):
    token, spans = job
    for attempt in range(2):
        try:
            result = await extract(spans)
            await asyncio.to_thread(publish, token, spans, result)
            return
        except Exception as exc:  # noqa: BLE001 - never log SDK payloads
            code = getattr(exc, "code", None)
            transient = (
                code in (429, 500, 502, 503, 504)
                or "timeout" in type(exc).__name__.lower()
            )
            if (
                transient
                and (code != 429 or "perday" not in str(exc).lower())
                and not attempt
                and await asyncio.to_thread(state, token, "retrying")
            ):
                await asyncio.sleep(60 if code == 429 else 5)
                if await asyncio.to_thread(state, token, "extracting"):
                    continue
                return
            await asyncio.to_thread(
                state,
                token,
                "failed",
                "Graph service busy. Retry later."
                if transient
                else "Could not verify graph data. Retry generation.",
            )
            return


async def worker():
    while True:
        try:
            if job := await asyncio.to_thread(claim):
                await process(job)
            else:
                await asyncio.sleep(2)
        except Exception:  # noqa: BLE001 - keep independent of the API
            logging.getLogger(__name__).warning("Graph worker temporarily unavailable")
            await asyncio.sleep(5)

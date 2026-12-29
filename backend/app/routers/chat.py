import asyncio
import json
import logging
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from starlette.concurrency import run_in_threadpool

from .. import retrieval
from ..ai import answers
from ..dependencies import DB, CurrentUser, limiter
from ..models import Chunk, Conversation, Document, Message
from ..schemas import ChatRequest, History, Passage, Rename, SearchRequest, Thread, Turn
from .documents import personal

router = APIRouter(tags=["chat"])


def thread(db, workspace, key, lock=False):
    query = select(Conversation).where(
        Conversation.workspace_id == workspace, Conversation.id == key
    )
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    row = db.scalar(query)
    if row is None:
        raise HTTPException(404, "Conversation not found.")
    return row


@router.get("/conversations", response_model=list[Thread])
def conversations(user: CurrentUser, db: DB):
    return db.scalars(
        select(Conversation)
        .where(Conversation.workspace_id == personal(user, db))
        .order_by(Conversation.updated_at.desc())
    ).all()


@router.get("/conversations/{key}", response_model=History)
def history(key: UUID, user: CurrentUser, db: DB):
    row = thread(db, personal(user, db), key)
    messages = db.scalars(
        select(Message)
        .where(Message.conversation_id == row.id)
        .order_by(Message.position)
    )
    return History(
        **Thread.model_validate(row).model_dump(),
        messages=[Turn.model_validate(m) for m in messages],
    )


@router.patch("/conversations/{key}", response_model=Thread)
def rename(key: UUID, data: Rename, user: CurrentUser, db: DB):
    row = thread(db, personal(user, db), key, True)
    row.title = data.title
    db.commit()
    return row


@router.delete("/conversations/{key}", status_code=204)
def remove(key: UUID, user: CurrentUser, db: DB):
    db.delete(thread(db, personal(user, db), key, True))
    db.commit()


@router.get("/sources/{key}", response_model=Passage)
def preview(key: UUID, user: CurrentUser, db: DB):
    row = db.execute(
        select(Chunk.id, Chunk.document_id, Document.title, Chunk.page, Chunk.content)
        .join(Document)
        .where(
            Document.workspace_id == personal(user, db),
            Chunk.id == key,
            Document.status == "completed",
        )
    ).one_or_none()
    if not row:
        raise HTTPException(404, "Source no longer available.")
    return Passage(
        chunk_id=row.id,
        document_id=row.document_id,
        title=row.title,
        page=row.page,
        content=row.content,
    )


def failure(exc):
    logging.getLogger(__name__).warning("Chat request failed (%s)", type(exc).__name__)
    if getattr(exc, "code", None) == 429:
        return HTTPException(
            429, "Gemini's request limit was reached. Please try again later."
        )
    if isinstance(exc, TimeoutError) or "timeout" in type(exc).__name__.lower():
        return HTTPException(504, "The request timed out. Try again in a moment.")
    if isinstance(exc, HTTPException):
        return exc
    return HTTPException(503, "Could not complete the request. Please retry.")


@router.post("/search", response_model=list[Passage])
@limiter.limit("30/minute")
def search(request: Request, data: SearchRequest, user: CurrentUser, db: DB):
    workspace = personal(user, db)
    if not retrieval.validate_scope(db, workspace, data.document_ids):
        return []
    db.commit()
    try:
        return retrieval.retrieve(db, workspace, data.document_ids, data.question)
    except Exception as exc:  # noqa: BLE001 - do not expose SDK errors
        raise failure(exc) from None


def save_pair(db, workspace, data, position, result):
    answer, sources, suggestions = result
    if data.conversation_id:
        row = thread(db, workspace, data.conversation_id, True)
        current = db.scalar(
            select(func.max(Message.position)).where(Message.conversation_id == row.id)
        )
        if current != position:
            raise HTTPException(
                409, "This chat changed. Reopen it before asking again."
            )
        row.updated_at = func.now()
    else:
        row = Conversation(
            workspace_id=workspace, title=" ".join(data.question.split())[:80]
        )
        db.add(row)
        db.flush()
    for offset, (role, content) in enumerate(
        [("user", data.question), ("assistant", answer)], 1
    ):
        db.add(
            Message(
                conversation_id=row.id,
                position=position + offset,
                role=role,
                content=content,
                document_ids=data.document_ids,
                sources=[s.model_dump(mode="json") for s in sources]
                if offset == 2
                else [],
                suggestions=suggestions if offset == 2 else [],
            )
        )
    db.flush()
    summary = Thread.model_validate(row).model_dump(mode="json")
    db.commit()
    return {
        "thread": summary,
        "sources": [s.model_dump(mode="json") for s in sources],
        "suggestions": suggestions,
    }


def event(kind, **values):
    return "data: " + json.dumps({"type": kind, **values}) + "\n\n"


@router.post("/chat", response_class=StreamingResponse)
@limiter.limit("15/minute")
def chat(request: Request, data: ChatRequest, user: CurrentUser, db: DB):
    workspace = personal(user, db)
    ready = retrieval.validate_scope(db, workspace, data.document_ids)
    position = 0
    recent = []
    if data.conversation_id:
        row = thread(db, workspace, data.conversation_id)
        last = db.scalars(
            select(Message)
            .where(Message.conversation_id == row.id)
            .order_by(Message.position.desc())
            .limit(6)
        ).all()
        if last:
            position = last[0].position
        for message in last:
            if set(message.document_ids) != set(data.document_ids):
                break
            recent.insert(0, {"role": message.role, "text": message.content[:650]})
    previous = recent[-2]["text"] if len(recent) > 1 else ""
    db.commit()

    def fetch_hits():
        hits = retrieval.retrieve(
            db, workspace, data.document_ids, data.question, previous
        )
        db.commit()
        return hits

    async def stream():
        yield event("status", text="Searching your library")
        try:
            hits = await run_in_threadpool(fetch_hits) if ready else []
            if hits:
                yield event("status", text="Reading sources")
            async with asyncio.timeout(45):
                async for kind, value in answers.answer(data.question, recent, hits):
                    if kind == "delta":
                        yield event("delta", text=value)
                    else:
                        result = value
            saved = await run_in_threadpool(
                save_pair, db, workspace, data, position, result
            )
            yield event("done", **saved)
        except Exception as exc:  # noqa: BLE001 - convert failures after headers to safe events
            await run_in_threadpool(db.rollback)
            error = failure(exc)
            yield event("error", status=error.status_code, detail=error.detail)

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
    )

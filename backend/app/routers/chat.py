import asyncio
import json
import logging
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from google.genai import errors as gemini_errors
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from .. import retrieval
from ..ai import answers, dialogue, routing
from ..dependencies import DB, CurrentUser, limiter
from ..models import Chunk, Conversation, Document, Message
from ..schemas import ChatRequest, History, Passage, Rename, SearchRequest, Thread, Turn
from . import memory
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
        select(
            Chunk.id,
            Chunk.document_id,
            Document.title,
            Chunk.page,
            Document.source_url,
            Document.source_type,
            Chunk.seconds,
            Chunk.content,
        )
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
        source_url=row.source_url,
        source_type=row.source_type,
        seconds=row.seconds,
        content=row.content,
    )


def failure(exc):
    code = getattr(exc, "code", None)
    logging.getLogger(__name__).warning(
        "Chat request failed (%s, status=%s)",
        type(exc).__name__,
        code if isinstance(code, int) else None,
    )
    if isinstance(exc, answers.InvalidEvidence):
        return HTTPException(
            502,
            "The response could not be verified against your sources. Please retry.",
        )
    if code in (408, 504):
        return HTTPException(504, "Gemini timed out. Please retry.")
    if isinstance(exc, gemini_errors.APIError) and code != 429:
        if code in (401, 403):
            return HTTPException(
                503, "Gemini access was denied. Check the server configuration."
            )
        return HTTPException(
            503, "Gemini could not process this request. Try again shortly."
        )
    if isinstance(exc, ConnectionError) or type(exc).__name__ in {
        "ConnectError",
        "ReadError",
        "RemoteProtocolError",
        "NetworkError",
    }:
        return HTTPException(
            502, "The server lost its connection to Gemini. Please retry."
        )
    if getattr(exc, "code", None) == 429:
        return HTTPException(
            429, "Gemini's request limit was reached. Please try again later."
        )
    if isinstance(exc, TimeoutError) or "timeout" in type(exc).__name__.lower():
        return HTTPException(504, "The request timed out. Try again in a moment.")
    if isinstance(exc, HTTPException):
        return exc
    if isinstance(exc, ValueError):
        return HTTPException(
            502, "The AI response was incomplete or invalid. Please retry."
        )
    return HTTPException(503, "Chat is temporarily unavailable. Please retry.")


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


def save_pair(
    db, workspace, data, position, result, remembered=None, generated_by=None
):
    answer, sources, suggestions = result
    logging.getLogger(__name__).debug(
        "chat citations (chunk, graph)=%s",
        [(s.chunk_id, s.graph_added) for s in sources],
    )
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
    if data.regenerate_id:
        response = db.scalar(
            select(Message).where(
                Message.conversation_id == row.id,
                Message.position == position,
                Message.role == "assistant",
                Message.id == data.regenerate_id,
            )
        )
        if not response:
            raise HTTPException(409, "This answer changed. Reopen the chat.")
        response.id = uuid4()
        response.request_id = data.request_id
    else:
        db.add(
            Message(
                conversation_id=row.id,
                position=position + 1,
                request_id=data.request_id,
                role="user",
                content=data.question,
                document_ids=data.document_ids,
            )
        )
        response = Message(
            conversation_id=row.id,
            position=position + 2,
            role="assistant",
            document_ids=data.document_ids,
        )
        db.add(response)
    if remembered is not None:
        remembered.conversation_id = row.id
        db.add(remembered)
    response.content = answer
    response.generated_by = generated_by
    response.sources = [s.model_dump(mode="json") for s in sources]
    response.suggestions = suggestions
    db.flush()
    summary = Thread.model_validate(row).model_dump(mode="json")
    message_id = str(response.id)
    db.commit()
    return {
        "message_id": message_id,
        "generated_by": generated_by,
        "thread": summary,
        "sources": [s.model_dump(mode="json") for s in sources],
        "suggestions": suggestions,
    }


def event(kind, **values):
    return "data: " + json.dumps({"type": kind, **values}) + "\n\n"


def replay(db, workspace, data):
    if data.request_id is None:
        return None
    pair = db.execute(
        select(Message, Conversation)
        .join(Conversation)
        .where(
            Conversation.workspace_id == workspace,
            Message.request_id == data.request_id,
        )
    ).one_or_none()
    if not pair:
        return None
    question, row = pair
    if (question.role == "assistant") != bool(data.regenerate_id):
        raise HTTPException(409, "Retry does not match the original operation.")
    if data.regenerate_id:
        question = db.scalars(
            select(Message).where(
                Message.conversation_id == row.id,
                Message.position == question.position - 1,
            )
        ).one()
    if (
        question.content != data.question
        or set(question.document_ids) != set(data.document_ids)
        or (data.conversation_id and row.id != data.conversation_id)
        or (not data.conversation_id and question.position != 1)
    ):
        raise HTTPException(409, "The retry no longer matches the original question.")
    response = db.scalars(
        select(Message).where(
            Message.conversation_id == row.id, Message.position == question.position + 1
        )
    ).one()
    return event("delta", text=response.content) + event(
        "done",
        thread=Thread.model_validate(row).model_dump(mode="json"),
        message_id=str(response.id),
        sources=response.sources,
        generated_by=response.generated_by,
        suggestions=response.suggestions,
    )


@router.post("/chat", response_class=StreamingResponse)
@limiter.limit("15/minute")
def chat(request: Request, data: ChatRequest, user: CurrentUser, db: DB):
    workspace = personal(user, db)
    ready = retrieval.validate_scope(db, workspace, data.document_ids)
    if data.regenerate_id and (not data.conversation_id or not data.request_id):
        raise HTTPException(422, "Regeneration needs a conversation and request ID.")
    saved_response = replay(db, workspace, data)
    if saved_response:
        return StreamingResponse(iter([saved_response]), media_type="text/event-stream")
    position = 0
    recent = []
    prior_chunks = set()
    if data.conversation_id:
        row = thread(db, workspace, data.conversation_id)
        last = db.scalars(
            select(Message)
            .where(Message.conversation_id == row.id)
            .order_by(Message.position.desc())
            .limit(18)
        ).all()
        if last:
            position = last[0].position
        if data.regenerate_id:
            if (
                len(last) < 2
                or last[0].id != data.regenerate_id
                or last[0].role != "assistant"
                or last[1].content != data.question
                or set(last[1].document_ids) != set(data.document_ids)
            ):
                raise HTTPException(
                    409,
                    "Only the latest answer with its original sources can be regenerated.",
                )
            last = last[2:]
        for message in last:
            if set(message.document_ids) != set(data.document_ids):
                break
            i = len(recent)
            if (
                message.role == "user" and memory.COMMAND.match(message.content.strip())
            ) or (message.role == "assistant" and message.content == memory.CONFIRM):
                continue
            if i == 0:
                prior_chunks = {s.get("chunk_id") for s in message.sources}
            recent.insert(
                0,
                {
                    "role": message.role,
                    "text": message.content[
                        : 4800 if i == 0 else 750 if i == 1 else 300
                    ],
                },
            )
    if command := memory.COMMAND.fullmatch(data.question.strip()):
        if data.regenerate_id:
            raise HTTPException(
                409, "Already processed. Manage saved items on the Memory page."
            )
        content = command[1]
        item = memory.prepare(
            db,
            workspace,
            user.id,
            content,
            memory.category_for(content),
            "Explicit chat request",
        )
        try:
            saved = save_pair(
                db, workspace, data, position, (memory.CONFIRM, [], []), item
            )
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "This memory already exists.") from None
        return StreamingResponse(
            iter([event("delta", text=memory.CONFIRM), event("done", **saved)]),
            media_type="text/event-stream",
        )
    previous = dialogue.topic(recent) if dialogue.continuation(data.question) else ""
    previous_answer = recent[-1]["text"] if recent else ""
    if dialogue.narrow_revision(data.question, recent):
        previous = previous_answer[:450]
    broad = retrieval.overview(previous or data.question)
    db.commit()

    def fetch_hits():
        hits = retrieval.retrieve(
            db,
            workspace,
            data.document_ids,
            data.question,
            previous,
            broad=broad,
            graph=data.graph,
            prior_chunks=prior_chunks if previous else None,
            previous_answer=previous_answer,
        )
        memories = (
            memory.relevant(
                db,
                workspace,
                user,
                dialogue.rewrite(data.question, previous, previous_answer),
            )
            if hits
            else []
        )
        db.commit()
        return hits, memories

    async def stream():
        yield event(
            "status",
            text="Gathering document excerpts" if broad else "Searching your library",
        )
        try:
            hits, memories = await run_in_threadpool(fetch_hits) if ready else ([], [])
            if hits:
                yield event("status", text="Reading sources")
            route = routing.Route(data.allow_groq)
            async with asyncio.timeout(45):
                async for kind, value in answers.answer(
                    data.question,
                    recent,
                    hits,
                    broad=broad,
                    memories=memories,
                    route=route,
                ):
                    if kind == "delta":
                        yield event("delta", text=value)
                    else:
                        result = value
            if await request.is_disconnected():
                return
            saved = await run_in_threadpool(
                save_pair, db, workspace, data, position, result, None, route.used
            )
            yield event("done", **saved)
        except Exception as exc:  # noqa: BLE001 - convert failures after headers to safe events
            await run_in_threadpool(db.rollback)
            if isinstance(exc, IntegrityError) and data.request_id:
                prior = await run_in_threadpool(replay, db, workspace, data)
                if prior:
                    yield prior
                    return
            error = failure(exc)
            yield event("error", status=error.status_code, detail=error.detail)

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
    )

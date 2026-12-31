from hashlib import sha256
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Form, HTTPException, Request, UploadFile
from pydantic import ValidationError
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from ..config import settings
from ..dependencies import DB, CurrentUser, limiter
from ..graph.jobs import prune, serialize
from ..ingestion import ACTIVE, process
from ..models import Chunk, Document, Insight, Workspace
from ..schemas import Detail, Edit, Link, Metadata, Note, Preview, Resource, RetryInput
from ..services import storage, video
from ..services.public_web import ImportProblem, clean_url
from .workspaces import owned_by

router = APIRouter(prefix="/documents", tags=["documents"])


def invalidate(db, doc):
    db.execute(
        delete(Insight)
        .where(
            Insight.workspace_id == doc.workspace_id, Insight.document_ids.any(doc.id)
        )
        .execution_options(synchronize_session=False)
    )


def personal(user, db):
    return db.scalars(owned_by(user.id).where(Workspace.personal)).one().id


def find(user, db, document_id, lock=False):
    query = select(Document).where(
        Document.workspace_id == personal(user, db), Document.id == document_id
    )
    doc = db.scalar(query.with_for_update() if lock else query)
    if not doc:
        raise HTTPException(404, "Resource not found.")
    return doc


def save(db):
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if getattr(exc.orig, "sqlstate", None) == "23505":
            raise HTTPException(
                409, "This content is already in your library."
            ) from None
        raise


def create(user, db, tasks, metadata, data, kind):
    doc = Document(
        id=uuid4(),
        workspace_id=personal(user, db),
        title=metadata.title,
        tags=list(dict.fromkeys(metadata.tags)),
        source_type=kind,
        content_hash=sha256(data).hexdigest(),
        body=metadata.body if kind == "note" else None,
    )
    db.add(doc)
    if kind == "pdf":
        path = storage.location(doc.workspace_id, doc.id)
        try:
            storage.store(doc.workspace_id, doc.id, data)
            save(db)
        except Exception:
            path.unlink(missing_ok=True)
            raise
    else:
        save(db)
    tasks.add_task(process, doc.id)
    return doc


@router.post("/upload", response_model=Resource, status_code=202)
@limiter.limit("20/minute")
def upload(
    request: Request,
    file: UploadFile,
    user: CurrentUser,
    db: DB,
    tasks: BackgroundTasks,
    title: str = Form(""),
    tags: str = Form(""),
):
    data = storage.validate(file)
    try:
        meta = Metadata(
            title=title.strip() or file.filename[:-4],
            tags=[v for v in tags.split(",") if v.strip()],
        )
    except ValidationError:
        raise HTTPException(422, "Check the title and tags.") from None
    return create(user, db, tasks, meta, data, "pdf")


@router.post("/notes", response_model=Resource, status_code=202)
@limiter.limit("30/minute")
def note(
    request: Request, data: Note, user: CurrentUser, db: DB, tasks: BackgroundTasks
):
    return create(user, db, tasks, data, data.body.encode(), "note")


def captions_link(data):
    if data.captions_url and data.transcript:
        raise HTTPException(422, "Choose either a captions link or pasted text.")
    if data.captions_url:
        try:
            return clean_url(data.captions_url)
        except ImportProblem as exc:
            raise HTTPException(422, str(exc)) from None
    return None


@router.post("/url", response_model=Resource, status_code=202)
@limiter.limit("12/minute")
def add_link(
    request: Request, data: Link, user: CurrentUser, db: DB, tasks: BackgroundTasks
):
    try:
        url = (
            video.canonical(data.url)
            if data.source_type == "youtube"
            else clean_url(data.url)
        )
    except ImportProblem as exc:
        raise HTTPException(422, str(exc)) from None
    if data.source_type == "website" and (
        data.transcript or data.captions_url or urlsplit(url).hostname in video.HOSTS
    ):
        raise HTTPException(422, "Use the YouTube tab for videos and transcripts.")
    doc = Document(
        workspace_id=personal(user, db),
        source_url=url,
        source_type=data.source_type,
        title=data.title or urlsplit(url).hostname[:200],
        tags=list(dict.fromkeys(data.tags)),
        body=data.transcript,
        content_hash=sha256(("url:" + url).encode()).hexdigest(),
        source_info={
            "preferred_language": data.preferred_language,
            "auto_title": not data.title,
            "captions_url": captions_link(data),
        },
    )
    db.add(doc)
    save(db)
    tasks.add_task(process, doc.id)
    return doc


@router.get("", response_model=list[Resource])
def resources(user: CurrentUser, db: DB):
    return db.scalars(
        select(Document)
        .where(Document.workspace_id == personal(user, db))
        .order_by(Document.created_at.desc())
    ).all()


@router.get("/config")
def configuration(user: CurrentUser):
    return {"provider": settings.embedding_provider, "max_pdf_mb": settings.max_pdf_mb}


@router.get("/{document_id}", response_model=Detail)
def detail(document_id: UUID, user: CurrentUser, db: DB):
    doc = find(user, db, document_id)
    chunks = db.execute(
        select(Chunk.page, Chunk.seconds, Chunk.content)
        .where(Chunk.document_id == doc.id)
        .order_by(Chunk.position)
        .limit(5)
    )
    return Detail(
        **Resource.model_validate(doc).model_dump(),
        body=doc.body if doc.source_type == "note" else None,
        source_info=doc.source_info,
        summary=doc.summary,
        preview=[
            Preview(page=p, seconds=seconds, content=t) for p, seconds, t in chunks
        ],
    )


@router.patch("/{document_id}", response_model=Resource)
def edit(
    document_id: UUID, data: Edit, user: CurrentUser, db: DB, tasks: BackgroundTasks
):
    doc = find(user, db, document_id, True)
    if data.title is not None:
        if doc.title != data.title:
            invalidate(db, doc)
        doc.title = data.title
        if doc.source_url:
            doc.source_info = {**doc.source_info, "auto_title": False}
    if data.tags is not None:
        doc.tags = list(dict.fromkeys(data.tags))
    if data.body is not None and data.body != doc.body:
        if doc.source_type != "note":
            raise HTTPException(422, "Only notes have editable text.")
        if doc.status in ACTIVE:
            raise HTTPException(409, "Wait for processing to finish.")
        serialize(db, doc.workspace_id)
        doc.graph_status = "idle"
        doc.graph_seen = []
        doc.graph_enrich = False
        doc.graph_error = None
        invalidate(db, doc)
        doc.summary = None
        doc.body = data.body
        doc.content_hash = sha256(doc.body.encode()).hexdigest()
        db.execute(delete(Chunk).where(Chunk.document_id == doc.id))
        prune(db, doc.workspace_id)
        doc.chunk_count = 0
        doc.status = "pending"
        doc.error = None
        tasks.add_task(process, doc.id)
    save(db)
    return doc


@router.post("/{document_id}/retry", response_model=Resource, status_code=202)
@limiter.limit("12/minute")
def retry(
    request: Request,
    document_id: UUID,
    user: CurrentUser,
    db: DB,
    tasks: BackgroundTasks,
    data: RetryInput | None = None,
):
    doc = find(user, db, document_id, True)
    if doc.status != "failed":
        raise HTTPException(409, "Only failed resources can be retried.")
    if data and (data.transcript or data.captions_url):
        if doc.source_type != "youtube":
            raise HTTPException(422, "Transcripts require a video.")
        db.execute(delete(Chunk).where(Chunk.document_id == doc.id))
        doc.body = data.transcript
        doc.source_info = {
            **{
                k: v
                for k, v in doc.source_info.items()
                if k
                in (
                    "auto_title",
                    "author",
                    "publisher",
                    "video_title",
                    "thumbnail",
                    "preferred_language",
                )
            },
            "captions_url": captions_link(data),
        }
    if doc.source_type == "youtube" and data and data.preferred_language:
        doc.source_info = {
            **doc.source_info,
            "preferred_language": data.preferred_language,
        }
    if doc.source_type == "youtube":
        doc.source_info = {k: v for k, v in doc.source_info.items() if k != "progress"}
    doc.status = "pending"
    doc.error = None
    save(db)
    tasks.add_task(process, doc.id)
    return doc


@router.delete("/{document_id}", status_code=204)
def remove(document_id: UUID, user: CurrentUser, db: DB):
    doc = find(user, db, document_id, True)
    if doc.status in ACTIVE:
        raise HTTPException(409, "Wait for processing to finish.")
    serialize(db, doc.workspace_id)
    invalidate(db, doc)
    db.delete(doc)
    db.flush()
    prune(db, doc.workspace_id)
    if doc.source_type == "pdf":
        storage.location(doc.workspace_id, doc.id).unlink(missing_ok=True)
    db.commit()

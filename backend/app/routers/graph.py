from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import func, or_, select

from ..config import settings
from ..dependencies import DB, CurrentUser, limiter
from ..graph.extract import Kind, Link, key
from ..graph.jobs import ACTIVE
from ..models import Chunk, Document, Entity, Evidence, Relation
from .documents import find, personal

router = APIRouter(prefix="/graph", tags=["graph"])
Limit = Annotated[int, Query(ge=1, le=50)]
Offset = Annotated[int, Query(ge=0, le=1000000)]


@router.get("/status")
def status(user: CurrentUser, db: DB, offset: Offset = 0):
    w = personal(user, db)
    base = select(
        Document.id,
        Document.title,
        Document.source_type,
        Document.graph_status,
        Document.graph_error,
        (Document.chunk_count - func.jsonb_array_length(Document.graph_seen)).label(
            "remaining"
        ),
    ).where(Document.workspace_id == w, Document.status == "completed")
    rows = (
        db.execute(
            base.order_by(Document.created_at.desc(), Document.id)
            .offset(offset)
            .limit(51)
        )
        .mappings()
        .all()
    )
    counts = db.execute(
        select(Document.graph_status, func.count())
        .where(Document.workspace_id == w, Document.status == "completed")
        .group_by(Document.graph_status)
    )
    return {
        "items": rows[:50],
        "more": len(rows) > 50,
        "counts": dict(counts.all()),
        "batch": settings.graph_batch,
    }


@router.post("/generate", status_code=202)
@limiter.limit("10/minute")
def generate(
    request: Request,
    user: CurrentUser,
    db: DB,
    resource: UUID | None = None,
    rebuild: bool = False,
    enrich: bool = False,
    after: UUID | None = None,
):
    w = personal(user, db)
    if enrich and (not resource or rebuild):
        raise HTTPException(422, "Select one resource to enrich.")
    if resource:
        docs = [find(user, db, resource, True)]
    else:
        stmt = select(Document).where(
            Document.workspace_id == w,
            Document.status == "completed",
            Document.graph_status.not_in(ACTIVE),
        )
        if not rebuild:
            stmt = stmt.where(Document.graph_status.in_(("failed", "idle")))
        if after:
            stmt = stmt.where(Document.id > after)
        docs = db.scalars(
            stmt.order_by(Document.id)
            .limit(settings.graph_batch + 1)
            .with_for_update(skip_locked=True)
        ).all()
    queued = 0
    for doc in docs[: settings.graph_batch]:
        if (
            doc.status != "completed"
            or doc.graph_status in ACTIVE
            or (enrich and len(doc.graph_seen) >= doc.chunk_count)
            or (not enrich and not rebuild and doc.graph_status in ("ready", "empty"))
        ):
            continue
        doc.graph_enrich = enrich or (not rebuild and doc.graph_enrich)
        doc.graph_status = "queued"
        doc.graph_error = None
        queued += 1
    cursor = docs[-2].id if len(docs) > settings.graph_batch else None
    db.commit()
    return {"queued": queued, "after": cursor}


def owned(db, w, model, ident):
    row = db.scalar(select(model).where(model.workspace_id == w, model.id == ident))
    if not row:
        raise HTTPException(404, "Graph item unavailable.")
    return row


def node(e):
    return {"id": e.id, "name": e.name, "kind": e.kind}


def edge(r):
    return {"id": r.id, "source": r.source, "target": r.target, "kind": r.kind}


@router.get("")
def graph(
    user: CurrentUser,
    db: DB,
    connected: bool = False,
    q: Annotated[str, Query(max_length=100)] = "",
    kind: Kind | None = None,
    relation: Link | None = None,
    resource: UUID | None = None,
    center: UUID | None = None,
    limit: Limit = 20,
    offset: Offset = 0,
):
    w = personal(user, db)
    nodes = select(Entity).where(Entity.workspace_id == w)
    edges = select(Relation).where(Relation.workspace_id == w)
    evidence = select(Evidence).where(Evidence.workspace_id == w)
    if resource:
        find(user, db, resource)
        evidence = evidence.where(Evidence.document_id == resource)
        nodes = nodes.where(evidence.where(Evidence.entity_id == Entity.id).exists())
        edges = edges.where(
            evidence.where(Evidence.relation_id == Relation.id).exists()
        )
    if relation:
        edges = edges.where(Relation.kind == relation)
    if center:
        focus = owned(db, w, Entity, center)
        if resource and not db.scalar(
            evidence.where(Evidence.entity_id == center).limit(1)
        ):
            raise HTTPException(404, "Graph item unavailable.")
        edges = edges.where(or_(Relation.source == center, Relation.target == center))
        nodes = nodes.where(Entity.id != center)
    if connected or relation or center:
        nodes = nodes.where(
            edges.where(
                or_(Relation.source == Entity.id, Relation.target == Entity.id)
            ).exists()
        )
    if kind:
        nodes = nodes.where(Entity.kind == kind)
    if key(q):
        nodes = nodes.where(
            or_(
                Entity.normalized.contains(key(q), autoescape=True),
                evidence.where(
                    Evidence.entity_id == Entity.id,
                    func.lower(Evidence.mention).contains(key(q), autoescape=True),
                ).exists(),
            )
        )
    totals = {
        "nodes": db.scalar(
            select(func.count(Entity.id)).where(Entity.workspace_id == w)
        ),
        "links": db.scalar(
            select(func.count(Relation.id)).where(Relation.workspace_id == w)
        ),
    }
    rows = db.scalars(nodes.order_by(Entity.normalized, Entity.id)).all()
    eligible = {e.id for e in rows}
    if center:
        eligible.add(center)
    links = [
        e
        for e in db.scalars(edges.order_by(Relation.id))
        if e.source in eligible and e.target in eligible
    ]
    ordered = components(rows, links, connected and not center)
    visible = ([focus] if center else []) + ordered[offset : offset + limit]
    ids = {e.id for e in visible}
    shown = [e for e in links if e.source in ids and e.target in ids]
    return {
        "nodes": [node(e) for e in visible],
        "edges": [edge(r) for r in shown[: 2 * limit]],
        "more": len(ordered) > offset + limit,
        "clipped": len(shown) > 2 * limit,
        "totals": totals,
    }


def components(rows, links, connected):
    from collections import defaultdict, deque

    adj = defaultdict(set)
    for link in links:
        adj[link.source].add(link.target)
        adj[link.target].add(link.source)
    by_id = {e.id: e for e in rows}
    seen = set()
    groups = []

    def priority(i):
        return (-len(adj[i]), by_id[i].normalized, i)

    for start in sorted(by_id, key=priority):
        if start in seen or (connected and not adj[start]):
            continue
        group = []
        queue = deque([start])
        seen.add(start)
        while queue:
            i = queue.popleft()
            group.append(by_id[i])
            for other in sorted((adj[i] - seen) & by_id.keys(), key=priority):
                seen.add(other)
                queue.append(other)
        groups.append(group)
    return [e for g in sorted(groups, key=len, reverse=True) for e in g]


@router.get("/entities/{ident}/connections")
def connections(
    ident: UUID,
    user: CurrentUser,
    db: DB,
    offset: Offset = 0,
    limit: Limit = 20,
    resource: UUID | None = None,
):
    return graph(user, db, resource=resource, center=ident, limit=limit, offset=offset)


def details(db, w, model, ident, offset, resource):
    row = owned(db, w, model, ident)
    is_node = model == Entity
    column = Evidence.entity_id if is_node else Evidence.relation_id
    scope = [Evidence.workspace_id == w, column == ident]
    if resource:
        scope.append(Evidence.document_id == resource)
    proofs = (
        db.execute(
            select(
                Evidence.document_id,
                Evidence.chunk_id,
                Evidence.quote,
                Evidence.seconds,
                Document.title,
                Document.source_type,
                Document.source_url,
                Chunk.page,
            )
            .select_from(Evidence)
            .join(Document, Document.id == Evidence.document_id)
            .join(Chunk, Chunk.id == Evidence.chunk_id)
            .where(*scope, Document.workspace_id == w, Document.status == "completed")
            .order_by(Evidence.created_at, Evidence.id)
            .limit(11)
            .offset(offset)
        )
        .mappings()
        .all()
    )
    if not proofs:
        raise HTTPException(404, "No supporting evidence.")
    result = {
        "evidence": proofs[:10],
        "more": len(proofs) > 10,
        "description": proofs[0]["quote"],
    }
    if is_node:
        aliases = db.scalars(
            select(Evidence.mention)
            .where(*scope, Evidence.mention != row.name)
            .distinct()
            .limit(20)
        ).all()
        return {**result, **node(row), "aliases": aliases}
    return {
        **result,
        **edge(row),
        "name": owned(db, w, Entity, row.source).name
        + " → "
        + owned(db, w, Entity, row.target).name,
    }


@router.get("/entities/{ident}")
def entity(
    ident: UUID,
    user: CurrentUser,
    db: DB,
    offset: Offset = 0,
    resource: UUID | None = None,
):
    return details(db, personal(user, db), Entity, ident, offset, resource)


@router.get("/relationships/{ident}")
def relationship(
    ident: UUID,
    user: CurrentUser,
    db: DB,
    offset: Offset = 0,
    resource: UUID | None = None,
):
    return details(db, personal(user, db), Relation, ident, offset, resource)

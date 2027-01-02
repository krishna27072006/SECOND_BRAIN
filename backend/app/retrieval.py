"""Scoped candidate lists. Only ranks, never raw scores, are fused."""

import re
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from .ai import dialogue, embeddings
from .graph.expand import augment
from .models import Chunk, Document
from .schemas import Passage

CANDIDATES = 16
TOP_K = 5


def validate_scope(db, workspace, ids):
    scope = select(Document.id).where(
        Document.workspace_id == workspace, Document.status == "completed"
    )
    if ids:
        if set(db.scalars(scope.where(Document.id.in_(ids)))) != set(ids):
            raise HTTPException(404, "Selected resources are unavailable.")
        return True
    return db.scalar(scope.limit(1)) is not None


def fuse(*lists, k=60):
    scores = {}
    for hits in lists:
        for rank, key in enumerate(hits, 1):
            scores[key] = scores.get(key, 0) + 1 / (k + rank)
    return sorted(scores, key=scores.get, reverse=True)


def candidates(db: Session, workspace: UUID, ids: list[UUID], vector):
    model, dim = embeddings.profile()
    if len(vector) != dim:
        raise ValueError("Query embedding dimension mismatch")
    query = (
        select(Chunk.id)
        .join(Document)
        .where(
            Document.workspace_id == workspace,
            Document.status == "completed",
            Chunk.embedding_model == model,
            func.vector_dims(Chunk.embedding) == dim,
        )
    )
    return query.where(Document.id.in_(ids)) if ids else query


def semantic(db, scope, vector):
    return db.scalars(
        scope.order_by(Chunk.embedding.cosine_distance(vector), Chunk.id).limit(
            CANDIDATES
        )
    ).all()


def keywords(db, scope, question):
    terms = list(dict.fromkeys(re.findall(r"[\w\u0900-\u097F-]+", question.lower())))[
        :40
    ]
    if not terms:
        return []
    query = func.websearch_to_tsquery("english", " OR ".join(terms))
    rank = func.ts_rank_cd(Chunk.search_vector, query)
    return db.scalars(
        scope.where(Chunk.search_vector.op("@@")(query))
        .order_by(rank.desc(), Chunk.id)
        .limit(CANDIDATES)
    ).all()


CONTEXT_CHARS = 24000
SAMPLES = 36
BROAD = re.compile(
    r"\b(summari[sz]\w*|summary|overview|recap|takeaways?|outline|synopsis|gist|highlights?|tldr|tl;dr)\b"
    r"|\b(key|main|important|central|essential|major)\s+(points?|ideas?|concepts?|themes?|lessons?|findings?)\b"
    r"|\b(detailed|study|revision|class)\s+notes\b|\b(notes|learn|understand|remember)\b.{0,32}\b(this|these|it|from)\b"
    r"|\b(explain|describe|break down|walk me through|teach me|simplify)\s+((this|the|these|my|both|selected|each|all)\s+)*(pdfs?|videos?|websites?|articles?|transcripts?|web pages?|documents?|files?|notes?|resources?|sources?|papers?|material|content|text|chapters?)\b"
    r"|\b(explain|describe|simplify|break down)\s+(this|it|these)(?:\s+(?:to me|in .+|simply))?[?.! ]*$"
    r"|\bwhat.{0,45}\b(this|it|these|pdfs?|videos?|websites?|articles?|transcripts?|web pages?|documents?|files?|notes?|papers?)\s+(about|cover|discuss|say)\b",
    re.IGNORECASE,
)


def overview(question, previous=""):
    # A request to expand the last answer inherits its scope. A new fact query
    # mentioning "this document" must still search for the requested fact.
    if previous and re.search(
        r"\b(previous|last answer|more detail|expand|elaborate|simpler|simple words|break it down|continue)\b",
        question,
        re.IGNORECASE,
    ):
        return bool(BROAD.search(previous))
    return bool(BROAD.search(question))


def evenly(rows, n):
    if n >= len(rows):
        return rows
    if n == 1:
        return [rows[len(rows) // 2]]
    return [rows[round(i * (len(rows) - 1) / (n - 1))] for i in range(n)]


def coverage(db, workspace, ids):
    # Plan from lengths first. Only transfer the bounded excerpts from PostgreSQL.
    model, dim = embeddings.profile()
    query = (
        select(Chunk.id, Chunk.document_id, func.length(Chunk.content))
        .join(Document)
        .where(
            Document.workspace_id == workspace,
            Document.status == "completed",
            Chunk.embedding_model == model,
            func.vector_dims(Chunk.embedding) == dim,
        )
    )
    if ids:
        query = query.where(Document.id.in_(ids))
    else:
        # A singular reference is unambiguous only in a one-resource library.
        docs = db.scalars(
            select(Document.id)
            .where(Document.workspace_id == workspace, Document.status == "completed")
            .limit(2)
        ).all()
        if len(docs) != 1:
            return None
        query = query.where(Document.id == docs[0])
    groups = {}
    for row in db.execute(query.order_by(Chunk.document_id, Chunk.position)):
        groups.setdefault(row.document_id, []).append(row)
    if not groups:
        return []
    rows = [r for group in groups.values() for r in group]
    if sum(r[2] for r in rows) > CONTEXT_CHARS:
        rows = [
            r
            for group in groups.values()
            for r in evenly(group, SAMPLES // len(groups))
        ]
    # Redistribute unused space from short chunks among longer ones.
    remaining = CONTEXT_CHARS
    sizes = {}
    for row in sorted(rows, key=lambda r: r[2]):
        size = min(row[2], remaining // (len(rows) - len(sizes)))
        sizes[row.id] = size
        remaining -= size
    data = db.execute(
        select(
            Chunk.id,
            Chunk.document_id,
            Document.title,
            Chunk.page,
            Document.source_url,
            Document.source_type,
            Chunk.seconds,
            Chunk.cue_times,
            func.left(Chunk.content, case(sizes, value=Chunk.id)),
        )
        .join(Document)
        .where(
            Document.workspace_id == workspace,
            Document.status == "completed",
            Chunk.id.in_(sizes),
        )
        .order_by(Chunk.document_id, Chunk.position)
    )
    return [
        Passage(
            chunk_id=key,
            document_id=doc,
            title=title,
            page=page,
            source_url=url,
            source_type=kind,
            seconds=seconds,
            cue_times=times,
            content=text,
        )
        for key, doc, title, page, url, kind, seconds, times, text in data
    ]


def retrieve(
    db,
    workspace,
    ids,
    question,
    previous="",
    *,
    broad=False,
    previous_answer="",
    graph=True,
    prior_chunks=None,
):
    if broad:
        passages = coverage(db, workspace, ids)
        if passages is not None:
            return passages
    query = dialogue.rewrite(question, previous, previous_answer)
    parts = dialogue.decompose(previous or question)
    if (
        previous
        and re.search(r"\b(former|latter|first|second)\b", question, re.IGNORECASE)
        and "both" not in question.lower()
    ):
        parts = []
    model, rows = embeddings.cached(workspace, [query, *parts], query=True)
    if model != embeddings.profile()[0]:
        raise ValueError("Query model mismatch")
    scope = candidates(db, workspace, ids, rows[0])
    ranking = fuse(semantic(db, scope, rows[0]), keywords(db, scope, query))
    anchors = []
    if parts:
        groups = [
            fuse(semantic(db, scope, v), keywords(db, scope, p))
            for p, v in zip(parts, rows[1:], strict=True)
        ]
        anchors = [g[0] for g in groups if g]
        ranking = fuse(ranking, *groups)
    depth = dialogue.depth(question)
    count = {"brief": 4, "standard": TOP_K, "expanded": 10, "comprehensive": 12}[depth]
    if depth in ("expanded", "comprehensive") or dialogue.connection(question):
        # Diversify within the fused candidates. Keep the top two anchors.
        if depth == "standard":
            count = 7
        pool = db.execute(
            scope.add_columns(Chunk.document_id, Chunk.position, Chunk.content).where(
                Chunk.id.in_(ranking)
            )
        ).all()
        terms = (
            set(re.findall(r"[\w-]{2,}", (previous + " " + question).casefold()))
            - dialogue.STYLE
        )
        meta = {
            cid: (doc, pos, terms & set(re.findall(r"[\w-]+", body.casefold())))
            for cid, doc, pos, body in pool
        }
        order = [k for k in ranking if k in meta]
        chosen = order[:2]
        while len(chosen) < min(count, len(order)):
            known = set().union(*(meta[k][2] for k in chosen))

            def score(k, known=known):
                doc, pos, tags = meta[k]
                fresh = prior_chunks and str(k) not in prior_chunks
                different = all(meta[j][0] != doc for j in chosen)
                adjacent = any(
                    meta[j][0] == doc and abs(meta[j][1] - pos) <= 1 for j in chosen
                )
                return (
                    5 * min(len(tags - known), 3)
                    + 3 * different
                    + 3 * bool(fresh)
                    - 3 * adjacent
                    - order.index(k) * 0.55
                )

            chosen.append(max((k for k in order if k not in chosen), key=score))
        ranking = list(dict.fromkeys(chosen + ranking))
    if anchors:
        ranking = list(dict.fromkeys(anchors + ranking))
    if (parts or depth in ("expanded", "comprehensive")) and ranking:
        ranking = complete_context(db, scope, ranking, count)
    best = ranking[:count]
    if len(ids) > 1:
        # Reserve one semantic candidate per selected document, even if a
        # single large PDF occupies every slot in the global ranking.
        ranked = scope.add_columns(
            func.row_number()
            .over(
                partition_by=Chunk.document_id,
                order_by=(Chunk.embedding.cosine_distance(rows[0]), Chunk.id),
            )
            .label("pos")
        ).subquery()
        per_doc = db.scalars(select(ranked.c.id).where(ranked.c.pos == 1)).all()
        best = list(dict.fromkeys([*per_doc, *ranking]))[: max(count, len(per_doc))]
    added = set()
    if graph and not broad:
        best, added = augment(db, workspace, scope, query, best, ranking)
    # Reserve more context for comparisons and deep answers. Keep selected-source coverage.
    budget = (
        CONTEXT_CHARS
        if parts or len(ids) > 1
        else {"brief": 8000, "standard": 16000}.get(depth, CONTEXT_CHARS)
    )
    limit = min(4000, budget // max(1, len(best)))
    data = db.execute(
        select(
            Chunk.id,
            Chunk.document_id,
            Document.title,
            Chunk.page,
            Document.source_url,
            Document.source_type,
            Chunk.seconds,
            Chunk.cue_times,
            Chunk.content,
        )
        .join(Document)
        .where(
            Document.workspace_id == workspace,
            Chunk.id.in_(best),
            Document.status == "completed",
        )
    )
    passages = {
        key: Passage(
            chunk_id=key,
            document_id=doc,
            title=title,
            page=page,
            source_url=url,
            source_type=kind,
            seconds=seconds,
            cue_times=times,
            graph_added=key in added,
            content=content[:limit],
        )
        for key, doc, title, page, url, kind, seconds, times, content in data
    }
    return [passages[key] for key in best if key in passages]


def complete_context(db, scope, ranking, count):
    """Drop repeated text inside a document and continue a clipped lead passage."""
    rows = db.execute(
        scope.add_columns(Chunk.document_id, Chunk.position, Chunk.content).where(
            Chunk.id.in_(ranking)
        )
    ).all()
    data = {key: (doc, pos, body) for key, doc, pos, body in rows}
    seen = set()
    chosen = []
    for key in ranking:
        if key not in data:
            continue
        doc, pos, body = data[key]
        sig = (doc, " ".join(body.split()))
        if sig not in seen:
            seen.add(sig)
            chosen.append(key)
    if chosen:
        doc, pos, body = data[chosen[0]]
        if len(body) >= 400 and not body.rstrip().endswith((".", "?", "!", "।")):
            neighbor = db.scalar(
                scope.where(
                    Chunk.document_id == doc,
                    Chunk.position == pos + 1,
                    Chunk.content != body,
                )
            )
            if neighbor and neighbor not in chosen[:count]:
                chosen.insert(3, neighbor)
    return list(dict.fromkeys(chosen))

"""Bounded, optional one-hop expansion. Never send generated facts as evidence."""

import logging
import re

from sqlalchemy import or_, select
from sqlalchemy.exc import SQLAlchemyError

from ..models import Entity, Evidence, Relation
from .extract import contains, key

STOP = {
    "and",
    "the",
    "how",
    "which",
    "are",
    "what",
    "why",
    "can",
    "for",
    "does",
    "from",
    "with",
    "who",
    "that",
    "about",
    "these",
    "explain",
    "compare",
    "between",
    "this",
    "their",
    "into",
    "used",
}


def words(text):
    return {
        w
        for w in re.findall(r"[\w\u0900-\u097f]+", key(text))
        if len(w) > 2 and w not in STOP
    }


def extra(db, w, scope, query, best, ranking):
    # Both ends of traversal must have evidence within the selected resource set.
    query = key(query)

    def matches(name):
        return contains(query, name) or (
            "-" in name and contains(query.replace("-", " "), name.replace("-", " "))
        )

    seeds = {}
    for eid, name, mention in db.execute(
        select(Entity.id, Entity.normalized, Evidence.mention)
        .join(Evidence, Evidence.entity_id == Entity.id)
        .where(
            Entity.workspace_id == w,
            Evidence.workspace_id == w,
            Evidence.chunk_id.in_(best[:5]),
        )
        .distinct()
        .order_by(Entity.id)
        .limit(100)
    ):
        if matches(name) or (mention and matches(key(mention))):
            seeds[eid] = name
    if not seeds:
        return []
    allowed = Evidence.chunk_id.in_(scope)
    rows = db.execute(
        select(
            Relation.source,
            Relation.target,
            Relation.kind,
            Evidence.chunk_id,
            Evidence.quote,
            Evidence.document_id,
        )
        .join(Evidence, Evidence.relation_id == Relation.id)
        .where(
            Evidence.workspace_id == w,
            Relation.workspace_id == w,
            allowed,
            or_(Relation.source.in_(seeds), Relation.target.in_(seeds)),
        )
        .order_by(Relation.id, Evidence.id)
        .limit(64)
    ).all()
    if not rows:
        return []
    neighbors = {eid for a, b, *_ in rows for eid in (a, b)} - seeds.keys()
    scores = {}
    represented = set(
        db.scalars(
            select(Evidence.document_id).where(
                Evidence.workspace_id == w, Evidence.chunk_id.in_(best)
            )
        )
    )

    def consider(cid, quote, base, doc, boost=0, direct=False):
        if cid in best:
            return
        overlap = (words(query) - words(base)) & words(quote)
        if not overlap and not boost:
            return
        score = (
            3 * boost + 2 * len(overlap) + int(direct) + int(doc not in represented),
            -ranking.index(cid) if cid in ranking else -100,
        )
        scores[cid] = max(scores.get(cid, (-1, -100)), score)

    for a, b, kind, cid, quote, doc in rows:
        base = seeds.get(a) or seeds[b]
        consider(
            cid,
            quote,
            base,
            doc,
            int(
                a in seeds
                and b in seeds
                or bool(words(kind.replace("_", " ")) & words(query))
            ),
            direct=True,
        )
    # A neighbor mention alone is insufficient. Require an additional query term.
    if neighbors:
        for cid, quote, doc in db.execute(
            select(Evidence.chunk_id, Evidence.quote, Evidence.document_id)
            .where(
                Evidence.workspace_id == w, Evidence.entity_id.in_(neighbors), allowed
            )
            .order_by(Evidence.id)
            .limit(64)
        ):
            consider(cid, quote, " ".join(seeds.values()), doc)
    selected = []
    for cid in sorted(scores, key=scores.get, reverse=True):
        if len(selected) == 2:
            break
        selected.append(cid)
    logging.getLogger("uvicorn.error").info(
        "Graph seeds=%d links=%d candidates=%d additions=%d",
        len(seeds),
        len(rows),
        len(scores),
        len(selected),
    )
    return selected


def augment(db, w, scope, query, best, ranking):
    if not best:
        return best, set()
    try:
        with db.begin_nested():
            added = extra(db, w, scope, query, best, ranking)
    except SQLAlchemyError:
        # The savepoint keeps the original hybrid query usable during graph outages.
        return best, set()
    return [*best[:3], *added[:1], *best[3:], *added[1:]], set(added)

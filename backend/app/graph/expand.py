"""Bounded, optional one-hop expansion. Never send generated facts as evidence."""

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
        if contains(query, name) or (mention and contains(query, key(mention))):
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

    def consider(cid, quote, base, boost=0):
        if cid in best:
            return
        overlap = (words(query) - words(base)) & words(quote)
        if not overlap and not boost:
            return
        score = (boost + len(overlap), -ranking.index(cid) if cid in ranking else -100)
        scores[cid] = max(scores.get(cid, (-1, -100)), score)

    for a, b, kind, cid, quote in rows:
        base = seeds.get(a) or seeds[b]
        consider(
            cid,
            quote,
            base,
            int(
                a in seeds
                and b in seeds
                or bool(words(kind.replace("_", " ")) & words(query))
            ),
        )
    # A neighbor mention alone is insufficient. Require an additional query term.
    if neighbors:
        for cid, quote in db.execute(
            select(Evidence.chunk_id, Evidence.quote)
            .where(
                Evidence.workspace_id == w, Evidence.entity_id.in_(neighbors), allowed
            )
            .order_by(Evidence.id)
            .limit(64)
        ):
            consider(cid, quote, " ".join(seeds.values()))
    return sorted(scores, key=scores.get, reverse=True)[:2]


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

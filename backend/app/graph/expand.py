"""Bounded, optional one-hop expansion. Never send generated facts as evidence."""

import logging
import re

from sqlalchemy import or_, select
from sqlalchemy.exc import SQLAlchemyError

from ..models import Entity, Evidence, Relation
from .canonical import singular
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
        return (
            contains(query, name)
            or (
                len(name) >= 5
                and (contains(query, singular(name)) or contains(query, name + "s"))
            )
            or (
                "-" in name
                and contains(query.replace("-", " "), name.replace("-", " "))
            )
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
    # A verified abbreviation may occur in another selected passage.
    anchored = select(Evidence.entity_id).where(
        Evidence.workspace_id == w, Evidence.chunk_id.in_(best[:5])
    )
    for eid, mention in db.execute(
        select(Evidence.entity_id, Evidence.mention)
        .where(
            Evidence.workspace_id == w,
            Evidence.entity_id.in_(anchored),
            Evidence.chunk_id.in_(scope),
            Evidence.mention.is_not(None),
        )
        .distinct()
        .order_by(Evidence.entity_id)
        .limit(120)
    ):
        if len(mention) >= 2 and matches(key(mention)):
            seeds.setdefault(eid, key(mention))
    if not seeds:
        logging.getLogger(__name__).debug("graph rejected: no scoped entity match")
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
    quotes = {}
    diagnostics = logging.getLogger(__name__)
    represented = set(
        db.scalars(
            select(Evidence.document_id).where(
                Evidence.workspace_id == w, Evidence.chunk_id.in_(best)
            )
        )
    )

    def consider(cid, quote, base, doc, boost=0, direct=False):
        if cid in best:
            diagnostics.debug("graph rejected baseline=%s", cid)
            return
        overlap = (words(query) - words(base)) & words(quote)
        if not overlap and not boost:
            diagnostics.debug("graph rejected unrelated=%s", cid)
            return
        score = (
            3 * boost + 2 * len(overlap) + int(direct) + int(doc not in represented),
            -ranking.index(cid) if cid in ranking else -100,
        )
        if score > scores.get(cid, (-1, -100)):
            scores[cid] = score
            quotes[cid] = key(quote)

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
        if any(quotes[cid] == quotes[other] for other in selected):
            diagnostics.debug("graph rejected duplicate=%s", cid)
            continue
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
    logging.getLogger(__name__).debug("graph baseline=%s accepted=%s", best, added)
    return [*best[:3], *added[:1], *best[3:], *added[1:]], set(added)

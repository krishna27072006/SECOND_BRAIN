"""Consolidate derived graph rows under the workspace publication lock."""

import re
from collections import defaultdict

from sqlalchemy import select

from ..models import Entity, Evidence, Relation
from .extract import contains, definitions, key, uncertain

FAMILY = ("concept", "method", "technology")


def singular(name):
    # Fold only regular English pairs when both forms actually exist.
    if re.search(r"[a-z]{4,}ies$", name):
        return name[:-3] + "y"
    if re.search(r"[a-z]{4,}s$", name) and not name.endswith(
        ("ss", "us", "is", "ics", "ous", "ies", "news", "series", "analysis")
    ):
        return name[:-1]
    return name


def reconcile(db, w):
    def rows(cls):
        return db.scalars(
            select(cls).where(cls.workspace_id == w).order_by(cls.created_at, cls.id)
        ).all()

    nodes = rows(Entity)
    if not nodes:
        return
    proofs = rows(Evidence)
    definitions_by_name = defaultdict(set)
    for proof in proofs:
        for alias, full in definitions(proof.quote).items():
            definitions_by_name[key(alias)].add(key(full))
    names = {key(e.name) for e in nodes}
    products = {
        key(e.name)
        for e in nodes
        if e.kind == "technology" and re.search(r"[A-Z]+-\d+", e.name)
    }
    groups = defaultdict(list)
    for e in nodes:
        name = key(e.name)
        expansions = definitions_by_name[name]
        if (
            len(expansions) == 1
            and e.name.isupper()
            and next(iter(expansions)) in names
        ):
            name = next(iter(expansions))
        if e.kind in FAMILY and singular(name) in names:
            name = singular(name)
        groups[
            name,
            "technical"
            if e.kind in FAMILY or (e.kind == "tool" and name in products)
            else e.kind,
        ].append(e)
    canonical = {}
    for (name, _), group in groups.items():
        winner = min(
            group, key=lambda n: (key(n.name) != name, n.created_at, str(n.id))
        )
        for n in group:
            canonical[n.id] = winner
    by_edge = defaultdict(list)
    for proof in proofs:
        if proof.entity_id:
            proof.entity_id = canonical[proof.entity_id].id
        else:
            by_edge[proof.relation_id].append(proof)
    existing = {}
    remove = []
    for edge in rows(Relation):
        a, b = canonical[edge.source], canonical[edge.target]
        for proof in by_edge[edge.id]:
            if a == b or uncertain(proof.quote, edge.kind):
                # Keep literal provenance as a mention, never as an inference.
                proof.relation_id = None
                proof.entity_id = a.id
                proof.mention = a.name if contains(proof.quote, a.name) else None
        valid = [p for p in by_edge[edge.id] if p.relation_id]
        if not valid:
            remove.append(edge)
            continue
        kind = edge.kind
        if kind == "PART_OF" and all(
            re.search(r"\bsubset of\b", p.quote, re.IGNORECASE) for p in valid
        ):
            kind = "IS_A"
        if kind in ("RELATED_TO", "COMPARES_WITH") and a.id > b.id:
            a, b = b, a
        signature = a.id, b.id, kind
        if signature in existing:
            for p in valid:
                p.relation_id = existing[signature].id
            remove.append(edge)
        else:
            existing[signature] = edge
    db.flush()
    for edge in remove:
        db.delete(edge)
    db.flush()
    for signature, edge in existing.items():
        edge.source, edge.target, edge.kind = signature
    db.flush()
    for n in nodes:
        if canonical[n.id] != n:
            db.delete(n)
    db.flush()


if __name__ == "__main__":
    from ..ingestion import sessions
    from .jobs import serialize

    with sessions.begin() as db:
        for w in db.scalars(
            select(Entity.workspace_id).distinct().order_by(Entity.workspace_id)
        ):
            serialize(db, w)
            reconcile(db, w)

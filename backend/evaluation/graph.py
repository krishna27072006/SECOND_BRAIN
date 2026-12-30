"""Paired synthetic retrieval test. Hand-labelled facts, real embeddings, rolled back."""

import asyncio
import json
from statistics import mean
from time import perf_counter
from uuid import uuid4

from sqlalchemy.orm import Session

from app import retrieval
from app.ai import embeddings
from app.database import engine
from app.graph.expand import augment
from app.models import Chunk, Document, Entity, Evidence, Relation, User, Workspace
from app.schemas import Passage

from .run import generate, root

# Synthetic corpus. The index of each row is the relevance label used below.
FACTS = [
    ("Atlas", "USES", "Harbor", "Atlas uses Harbor as its message queue."),
    ("Harbor", "DEPENDS_ON", "Delta", "Harbor depends on Delta for archival storage."),
    (
        "Delta",
        "USES",
        "Pine",
        "Delta uses Pine for compression before nightly backups.",
    ),
    ("Atlas", "DEPENDS_ON", "Beacon", "Atlas depends on Beacon for identity checks."),
    ("Beacon", "USES", "Iris", "Beacon uses Iris for signed session tokens."),
    ("Iris", "PART_OF", "North", "Iris is part of North, the security service."),
    (
        "Harbor",
        "SUPPORTS",
        "Seaglass",
        "Harbor supports Seaglass for replaying stalled jobs.",
    ),
    (
        "Atlas",
        "SUPPORTS",
        "Cedar",
        "Atlas supports Cedar for the weekly reporting workflow.",
    ),
    ("Cedar", "USES", "Balsa", "Cedar uses Balsa to create accessible HTML tables."),
    ("Beacon", "SUPPORTS", "Sparrow", "Beacon supports Sparrow for account recovery."),
    ("Delta", "SUPPORTS", "Quartz", "Delta supports Quartz for storage monitoring."),
    ("Atlas", "USES", "Maple", "Atlas uses Maple to process monthly payroll."),
    ("Atlas", "USES", "Violet", "Atlas uses Violet for document storage and exports."),
    ("Atlas", "USES", "Elm", "Atlas uses Elm for onboarding."),
    ("North", "USES", "Sunrise", "North uses Sunrise for network monitoring."),
    ("Beacon", "USES", "Comet", "Beacon uses Comet to log identity checks."),
]
QUESTIONS = [
    ("What does Atlas use to queue messages?", [0]),
    ("Which archival storage backs the queue used by Atlas?", [0, 1]),
    ("How are Atlas and signed session tokens connected?", [3, 4]),
    ("How does Atlas generate accessible HTML tables for reporting?", [7, 8]),
    ("What is the connection between Harbor and nightly compression?", [1, 2]),
    ("Which tools help Beacon with account recovery and logging?", [9, 15]),
    ("Name the services used by Atlas for payroll and onboarding.", [11, 13]),
    ("Which Atlas service handles storage exports?", [12]),
    ("How are Delta and replaying stalled jobs related through Harbor?", [1, 6]),
    ("What does North use for network monitoring?", [14]),
    ("What is Iris part of?", [5]),
    ("कौन सी सेवा दस्तावेज़ भंडारण और निर्यात के लिए इस्तेमाल होती है?", [12]),
]


def corpus(db):
    user = User(
        email=f"{uuid4()}@example.com", name="Evaluation", password_hash="disabled"
    )
    db.add(user)
    db.flush()
    ws = Workspace(owner_id=user.id, name="Synthetic graph")
    db.add(ws)
    db.flush()
    w = ws.id
    model, vectors = embeddings.embed([row[-1] for row in FACTS])
    passages = {}
    nodes = {}
    for i, ((a, r, b, quote), vector) in enumerate(zip(FACTS, vectors, strict=True)):
        doc = Document(
            workspace_id=w,
            title=str(i),
            source_type="note",
            content_hash=str(i),
            tags=[],
            status="completed",
        )
        db.add(doc)
        db.flush()
        chunk = Chunk(
            id=uuid4(),
            document_id=doc.id,
            position=0,
            content=quote,
            embedding_model=model,
            embedding=vector,
        )
        db.add(chunk)
        db.flush()
        passages[chunk.id] = Passage(
            chunk_id=chunk.id,
            document_id=doc.id,
            title=str(i),
            page=None,
            content=quote,
        )
        proof = {
            "workspace_id": w,
            "document_id": doc.id,
            "chunk_id": chunk.id,
            "quote": quote,
            "model": "labelled",
        }
        for name in (a, b):
            if name not in nodes:
                term = Entity(
                    name=name, kind="tool", normalized=name.lower(), workspace_id=w
                )
                db.add(term)
                db.flush()
                nodes[name] = term.id
            db.add(Evidence(**proof, entity_id=nodes[name], mention=name))
        rel = Relation(workspace_id=w, kind=r, source=nodes[a], target=nodes[b])
        db.add(rel)
        db.flush()
        db.add(Evidence(**proof, relation_id=rel.id))
    db.flush()
    return w, model, passages


def evaluate(db, *, equal=False, replay=None):
    w, model, passages = corpus(db)
    _, queries = embeddings.embed([q for q, _ in QUESTIONS], query=True)
    keys = list(passages)
    result = {"model": model, "cases": []}
    modes = ["hybrid", "graph"]
    for i, ((q, expected), vector) in enumerate(zip(QUESTIONS, queries, strict=True)):
        row = {"question": q, "expected": expected}
        for mode in modes[:: 1 if i % 2 == 0 else -1]:
            start = perf_counter()
            scope = retrieval.candidates(db, w, [], vector)
            if replay:
                from sqlalchemy import select

                scope = select(Chunk.id).where(Chunk.id.in_(keys))
            ranking = (
                []
                if replay
                else retrieval.fuse(
                    retrieval.semantic(db, scope, vector),
                    retrieval.keywords(db, scope, q),
                )
            )
            if replay:
                ranking = [keys[k] for k in replay["cases"][i]["hybrid"]["top5"]]
            hits = ranking[:5]
            added = set()
            if mode == "graph":
                hits, added = augment(db, w, scope, q, hits, ranking)
            if equal:
                # Same five slots, same per-passage allowance. All fixture texts fit.
                hits = hits[:5]
                added.intersection_update(hits)
            elapsed = (perf_counter() - start) * 1000
            ranked = [keys.index(cid) for cid in dict.fromkeys(hits + ranking)]
            ranks = [ranked.index(k) + 1 if k in ranked else 0 for k in expected]
            row[mode] = {
                "ms": round(elapsed, 3),
                "ranks": ranks,
                "added": sorted(keys.index(k) for k in added),
                "top5": ranked[:5],
            }
            if not equal and i in (1, 3):
                try:
                    value = asyncio.run(generate(q, [passages[k] for k in hits]))
                    citations = value[1]
                    row[mode]["citations"] = [keys.index(s.chunk_id) for s in citations]
                    row[mode]["quotes_match"] = bool(citations) and all(
                        s.quote in passages[s.chunk_id].content for s in citations
                    )
                except Exception as exc:  # noqa: BLE001
                    row[mode]["provider_error"] = type(exc).__name__
        result["cases"].append(row)
    for mode in modes:
        data = [r[mode] for r in result["cases"]]
        result[mode] = {
            **{
                f"recall_{k}": round(
                    mean(mean(int(0 < r <= k) for r in d["ranks"]) for d in data), 4
                )
                for k in (1, 5)
            },
            "mrr": round(
                mean(max(1 / r if r else 0 for r in d["ranks"]) for d in data), 4
            ),
            "mean_ms": round(mean(d["ms"] for d in data), 3),
            "added": sum(len(d["added"]) for d in data),
        }
    return result


if __name__ == "__main__":
    import sys

    equal = "--equal" in sys.argv
    try:
        with Session(engine) as session:
            results = evaluate(session, equal=equal)
    except Exception as exc:  # noqa: BLE001
        raise SystemExit(type(exc).__name__) from None
    (root / ("graph-equal.json" if equal else "graph-results.json")).write_text(
        json.dumps(results, indent=2) + "\n"
    )
    print(results["hybrid"], results["graph"])

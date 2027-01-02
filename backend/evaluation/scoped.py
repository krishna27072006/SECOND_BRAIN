"""Run at the before and after commits. Identical local model, synthetic corpus and cutoffs."""

import json
import sys
from statistics import mean, median
from time import perf_counter
from uuid import UUID

from sqlalchemy.orm import Session

from app import retrieval
from app.ai import embeddings
from app.config import settings
from app.database import engine
from app.models import Chunk, Document, User, Workspace

from .production import CASES, CONTEXT, HISTORY
from .run import cases, root


def evaluate(db):
    user = User(
        email="scoped-fixture@example.com", name="Evaluation", password_hash="disabled"
    )
    db.add(user)
    db.flush()
    ws = Workspace(owner_id=user.id, name="Synthetic")
    db.add(ws)
    db.flush()
    texts = [c[0] for c in cases] + [h.content for h in CONTEXT]
    model, vec = embeddings.embed(texts)
    for i, text in enumerate(texts):
        doc = Document(
            workspace_id=ws.id,
            title=str(i),
            source_type="note",
            content_hash=str(i),
            tags=[],
            status="completed",
        )
        db.add(doc)
        db.flush()
        db.add(
            Chunk(
                id=UUID(int=10000 + i),
                document_id=doc.id,
                position=0,
                content=text,
                embedding_model=model,
                embedding=vec[i],
            )
        )
    db.flush()
    tests = [(q, [i]) for i, (_, q, _) in enumerate(cases)]
    tests.extend(
        (cases[i][1] + " " + cases[j][1], [i, j])
        for i, j in [
            (0, 1),
            (3, 4),
            (5, 6),
            (7, 8),
            (10, 11),
            (14, 15),
            (17, 18),
            (2, 16),
            (9, 19),
            (12, 13),
        ]
    )
    tests.extend(
        [
            (CASES[0][0], [26, 27, 31]),
            (CASES[1][0], [28, 29, 30, 32, 33]),
            (CASES[2][0], [28, 29, 30, 32]),
        ]
    )
    rows = []
    for i, (q, required) in enumerate(tests):
        history = HISTORY if i == 31 else []
        times = []
        for _ in range(4):
            start = perf_counter()
            hits = retrieval.retrieve(
                db,
                ws.id,
                [],
                q,
                history[0]["text"] if history else "",
                previous_answer=history[-1]["text"] if history else "",
                graph=False,
            )
            times.append((perf_counter() - start) * 1000)
        ids = [p.chunk_id.int - 10000 for p in hits[:5]]
        rows.append(
            {
                "question": q,
                "required": required,
                "ids": ids,
                "ms": round(median(times[1:]), 3),
            }
        )
    return rows


def report(rows):
    for part in (rows[:20], rows[20:30], rows[30:], rows):
        ranks = [
            [r["ids"].index(k) + 1 for k in r["required"] if k in r["ids"]]
            for r in part
        ]
        print(
            len(part),
            *[
                round(x, 4)
                for x in (
                    mean(
                        len(a) / len(r["required"])
                        for a, r in zip(ranks, part, strict=True)
                    ),
                    mean(1 / min(a) if a else 0 for a in ranks),
                    mean(
                        len(a) == len(r["required"])
                        for a, r in zip(ranks, part, strict=True)
                    ),
                    median(r["ms"] for r in part),
                )
            ],
        )
    print([r["ids"] for r in rows[-3:]])


if __name__ == "__main__":
    settings.embedding_provider = "local"
    with Session(engine) as db:
        rows = evaluate(db)
        report(rows)
        if sys.argv[1] in {"before", "after"}:
            (root / "production" / ("retrieval-" + sys.argv[1] + ".json")).write_text(
                json.dumps(rows, indent=2) + "\n"
            )

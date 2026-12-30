"""Independent coverage diagnostic, excluded from the paired evaluation."""

import asyncio
import json

from sqlalchemy.orm import Session

from app import retrieval
from app.database import engine

from .graph import corpus
from .run import generate, root

QUESTION = (
    "Which Atlas services handle payroll, document storage, onboarding, "
    "message queuing, identity checks and reporting? Name each service."
)


def probe(db):
    workspace, model, passages = corpus(db)
    ids = list(passages)
    out = {"question": QUESTION, "model": model, "expected": [0, 3, 7, 11, 12, 13]}
    for mode in ("hybrid", "graph"):
        hits = retrieval.retrieve(db, workspace, [], QUESTION, graph=mode == "graph")
        out[mode] = [ids.index(h.chunk_id) for h in hits]
    out["extra"] = [ids.index(h.chunk_id) for h in hits if h.graph_added]
    try:
        _, sources, _ = asyncio.run(generate(QUESTION, hits))
        out["citations"] = [ids.index(s.chunk_id) for s in sources]
        out["added_citations"] = [
            ids.index(s.chunk_id) for s in sources if s.graph_added
        ]
        out["exact"] = bool(sources) and all(
            s.quote in passages[s.chunk_id].content for s in sources
        )
    except Exception as exc:  # noqa: BLE001
        out["error"] = type(exc).__name__
    return out


if __name__ == "__main__":
    try:
        with Session(engine) as db:
            data = probe(db)
    except Exception as exc:  # noqa: BLE001
        raise SystemExit(type(exc).__name__) from None
    (root / "graph-probe.json").write_text(json.dumps(data, indent=2) + "\n")
    print(data)

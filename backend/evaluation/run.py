"""Run from backend with python -m evaluation.run. All database writes roll back."""

import asyncio
import json
import logging
from pathlib import Path
from statistics import mean
from time import perf_counter
from uuid import uuid4

from sqlalchemy.orm import Session

from app import retrieval
from app.ai import answers, embeddings
from app.config import settings
from app.database import engine
from app.models import Chunk, Document, User, Workspace
from app.schemas import Passage

root = Path(__file__).parent
cases = json.loads((root / "cases.json").read_text())


async def generate(question, hits):
    async for kind, value in answers.answer(question, [], hits):
        if kind == "result":
            return value


def run(db):
    user = User(
        email=f"{uuid4()}@example.com", name="Evaluation", password_hash="disabled"
    )
    db.add(user)
    db.flush()
    ws = Workspace(owner_id=user.id, name="Synthetic corpus")
    db.add(ws)
    db.flush()
    model, docs = embeddings.embed([row[0] for row in cases])
    _, queries = embeddings.embed([row[1] for row in cases], query=True)
    passages = {}
    for i, (case, vector) in enumerate(zip(cases, docs, strict=True)):
        doc = Document(
            workspace_id=ws.id,
            title=str(i + 1),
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
            content=case[0],
            embedding_model=model,
            embedding=vector,
        )
        db.add(chunk)
        passages[chunk.id] = Passage(
            chunk_id=chunk.id,
            document_id=doc.id,
            title=doc.title,
            page=None,
            content=chunk.content,
        )
    db.flush()
    keys = list(passages)
    output = {"embedding": model, "generator": settings.gemini_chat_model}
    for mode in ["semantic", "hybrid"]:
        ranks = []
        times = []
        sample = []
        for i, (_, question, expected) in enumerate(cases):
            start = perf_counter()
            scope = retrieval.candidates(db, ws.id, [], queries[i])
            ids = retrieval.semantic(db, scope, queries[i])
            if mode == "hybrid":
                ids = retrieval.fuse(ids, retrieval.keywords(db, scope, question))
            times.append(1000 * (perf_counter() - start))
            ranks.append(ids.index(keys[i]) + 1 if keys[i] in ids else 0)
            if i < 4:
                start = perf_counter()
                answer, sources, _ = asyncio.run(
                    generate(
                        question, [passages[key] for key in ids[: retrieval.TOP_K]]
                    )
                )
                sample.append(
                    {
                        "case": i + 1,
                        "answer": answer,
                        "quotes": [s.quote for s in sources],
                        "correct_citation": bool(sources)
                        and all(s.chunk_id == keys[i] for s in sources),
                        "expected_fact": expected.casefold() in answer.casefold(),
                        "generation_ms": round(1000 * (perf_counter() - start)),
                    }
                )
        output[mode] = {
            "ranks": ranks,
            "recall_1": mean(int(r == 1) for r in ranks),
            "recall_5": mean(int(0 < r <= 5) for r in ranks),
            "mrr": round(mean(1 / r if r else 0 for r in ranks), 4),
            "mean_retrieval_ms": round(mean(times), 2),
            "sample": sample,
        }
    return output


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    try:
        with Session(engine) as db:
            result = run(db)
    except Exception as exc:  # noqa: BLE001 - redact provider errors
        raise SystemExit(
            f"Evaluation failed ({type(exc).__name__}, status {getattr(exc, 'code', None)})"
        ) from None
    (root / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    print("Wrote evaluation/results.json")

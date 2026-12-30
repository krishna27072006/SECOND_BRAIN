"""Controlled prompt comparison on synthetic evidence. No user records or query embeddings."""

import asyncio
import json
import logging
import sys
from pathlib import Path
from time import perf_counter
from uuid import UUID

from app.ai.answers import answer
from app.config import settings
from app.schemas import Passage

QUESTIONS = [
    "What is the future of humanity according to AI and ML?",
    "Give more detailed response.",
    "How are ML and DL related?",
    "How are AI, ML, DL, neural networks, transformers and reinforcement learning connected? Explain their relationships, differences and practical applications across my resources.",
]
TEXTS = [
    "Artificial intelligence (AI) includes fixed rules and machine learning (ML). A rule can flag a specified value. A machine learning classifier instead learns patterns from labeled examples. In health care it can prioritize cases for human review.",
    "Deep learning (DL) is a subset of machine learning using multilayer neural networks. Successive layers can learn edges, shapes and objects from pixels. A conventional classifier may need designed input features. A deep model can require more data and computation.",
    "Transformers are neural network architectures using attention to weigh context. In translation this helps resolve ambiguous words. Reinforcement learning (RL) is a training approach based on actions, rewards and feedback. A robot can learn routes this way. RL can train a deep neural policy but does not require a neural network.",
    "The author predicts AI may automate routine tasks and change jobs. This is an uncertain forecast about humanity, not an observed employment trend. In the author's view access to retraining may affect who benefits.",
    "A proposed medical pilot uses ML to flag scans. The human reviewer checks suspected abnormalities. Data from one hospital may not transfer to another. Monitoring missed cases across sites could reveal bias. The proposal has no measured outcomes.",
    "One possible future is lower energy use: forecasting electricity demand could help utilities schedule generation. But training models also consumes energy. No source here establishes the net effect or when it will happen.",
]
HITS = [
    Passage(
        chunk_id=UUID(int=i + 1),
        document_id=UUID(int=i + 21),
        title=f"Fixture {i + 1}",
        content=t,
        source_type=["note", "pdf", "website", "youtube", "pdf", "note"][i],
        page=i + 1 if i in (1, 4) else None,
        seconds=64 if i == 3 else None,
    )
    for i, t in enumerate(TEXTS)
]


class Stats(logging.Handler):
    tokens = None

    def emit(self, record):
        try:
            self.tokens = json.loads(record.getMessage())["tokens"]
        except (KeyError, ValueError):
            pass


async def run(label):
    settings.gemini_chat_model = (
        "gemini-3.6-flash" if label == "flash" else "gemini-3.1-flash-lite"
    )
    stats = Stats()
    logger = logging.getLogger("uvicorn.error")
    logger.setLevel(logging.INFO)
    logger.addHandler(stats)
    path = Path(__file__).with_name("quality-" + label + ".json")
    rows = json.loads(path.read_text(encoding="utf8")) if path.exists() else []
    for i, q in enumerate(QUESTIONS):
        if i < len(rows) and "answer" in rows[i]:
            continue
        hist = (
            [
                {"role": "user", "text": QUESTIONS[0]},
                {"role": "assistant", "text": rows[0]["answer"]},
            ]
            if i == 1 and "answer" in rows[0]
            else []
        )
        start = perf_counter()
        stats.tokens = None
        row = {"question": q, "model": settings.gemini_chat_model}
        try:
            async for event, value in answer(q, hist, HITS):
                if event == "result":
                    text, sources, _ = value
                    row.update(
                        answer=text,
                        words=len(text.split()),
                        references=[s.chunk_id.int for s in sources],
                        exact=bool(sources)
                        and all(s.quote in TEXTS[s.chunk_id.int - 1] for s in sources),
                    )
        except Exception as exc:  # noqa: BLE001
            row.update(error=type(exc).__name__, status=getattr(exc, "code", None))
        row.update(seconds=round(perf_counter() - start, 2), tokens=stats.tokens)
        rows[i : i + 1] = [row]
        path.write_text(
            json.dumps(rows, indent=2) + "\\n".replace("\\n", "\n"), encoding="utf8"
        )
        print(
            label,
            i + 1,
            row.get("words"),
            stats.tokens,
            row.get("error"),
            row.get("status"),
            flush=True,
        )
        if row.get("status") in (400, 403, 404, 429):
            break
        await asyncio.sleep(max(0, 6 - (perf_counter() - start)))


if __name__ == "__main__":
    asyncio.run(run(sys.argv[1]))

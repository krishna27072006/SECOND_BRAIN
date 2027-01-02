"""Fixed synthetic multi-turn evaluation through the actual chat prompt and renderer."""

import argparse
import asyncio
import json
import time
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

from dotenv import dotenv_values

from app.ai import answers, provider
from app.ai.generation import Failure, Provider
from app.schemas import Passage

from .compare import MODELS
from .quality import HITS
from .suite import EVIDENCE, PREF

TEXTS = [EVIDENCE[i] for i in "ABCD"] + [
    "Retrieval-augmented generation (RAG) searches for external passages, puts them into the prompt and generates an answer conditioned on that context. For lost passes a stale replacement policy can produce the wrong fee even if attention works correctly.",
    "A causal mask prevents a decoder position from attending to later positions. The original translation decoder uses cross-attention to read encoder output. Encoder-only models can classify text without generating a translation.",
    "At the pass office the current replacement fee is 12 credits. A student showing ID pays nothing. The previous policy charged 8 credits and has expired.",
    "Self-attention compares each query vector to key vectors. Normalized scores weight the corresponding values. These weights depend on context and cannot guarantee that a quoted policy is still current.",
]
CONTEXT = [
    *HITS,
    *[
        Passage(
            chunk_id=UUID(int=i + 101),
            document_id=UUID(int=i + 201),
            title="Tutorial",
            page=None,
            content=t,
            source_type="note",
        )
        for i, t in enumerate(TEXTS)
    ],
]
HISTORY = [
    {"role": "user", "text": "Compare retrieval in RAG and self-attention."},
    {
        "role": "assistant",
        "text": "Retrieval fetches evidence. Self-attention weights tokens already in context.",
    },
]
CASES = [
    (
        "Do all Transformers need an encoder and decoder? Explain in detail with practical translation and completion examples.",
        [],
        [],
    ),
    (
        "Go deeper on both. How can the second work correctly but the answer still be wrong?",
        HISTORY,
        [{"value": PREF, "category": "Preference"}],
    ),
    (
        "Explain how RAG and self-attention interact. Give a practical example comparing the current student and standard pass fees with the expired policy.",
        [],
        [],
    ),
]
DIR = Path(__file__).parent / "production"


async def run(name, stage, n, contexts=None):
    vendor, model = MODELS[name]
    key = dotenv_values(DIR.parents[2] / ".env")[vendor.upper() + "_API_KEY"]
    DIR.mkdir(exist_ok=True)
    path = DIR / f"{stage}-{name}.json"
    rows = json.loads(path.read_text("utf8")) if path.exists() else []
    if any("error" in row for row in rows):
        return False
    for i, (q, h, m) in enumerate(CASES[:n]):
        if i < len(rows):
            continue
        record = {"model": model, "case": i + 1}
        start = time.monotonic()

        async def generate(system, payload, schema, record=record):
            p = Provider(vendor, model, key, limit=1, timeout=60)
            with p.client:
                r = p.generate(
                    system + "\nReturn JSON matching " + json.dumps(schema),
                    json.dumps(payload, ensure_ascii=False),
                    schema,
                )
            record.update(tokens=r.tokens, raw=r.text)
            yield r.text

        try:
            with patch.object(provider, "generate", generate):
                async for kind, value in answers.answer(
                    q, h, contexts[i] if contexts else CONTEXT, memories=m
                ):
                    if kind == "result":
                        record.update(answer=value[0], refs=[s.quote for s in value[1]])
        except Failure as exc:
            record["error"] = str(exc)
        except Exception as exc:  # noqa: BLE001
            record["error"] = type(exc).__name__
        record["seconds"] = round(time.monotonic() - start, 3)
        rows.append(record)
        path.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", "utf8")
        print(name, i + 1, record.get("error", "ok"), record.get("tokens"), flush=True)
        if "error" in record:
            return False
        await asyncio.sleep(31 if vendor == "groq" else 13)
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("names", nargs="+", choices=MODELS)
    parser.add_argument("--stage", choices=["before", "after"], default="before")
    parser.add_argument("--free", action="store_true", required=True)
    args = parser.parse_args()
    for name in args.names:
        if not asyncio.run(
            run(
                name, args.stage, 3 if name in ("lite", "small", "qwen", "ultra") else 1
            )
        ):
            break

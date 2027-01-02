"""Replay real drafts without provider calls. Optionally test the cached top-five pipeline."""

import asyncio
import json
import sys
from unittest.mock import patch

from .production import CASES, CONTEXT, DIR, answers, provider, run


async def replay():
    for name in ("lite", "qwen", "combined"):
        path = "combined-lite.json" if name == "combined" else f"after-{name}.json"
        rows = json.loads((DIR / path).read_text("utf8"))
        results = []
        for row, (question, h, m) in zip(rows, CASES, strict=True):

            async def cached(*args, raw=row["raw"]):
                yield raw

            with patch.object(provider, "generate", cached):
                async for kind, value in answers.answer(
                    question,
                    h,
                    combined()[row["case"] - 1] if name == "combined" else CONTEXT,
                    memories=m,
                ):
                    if kind == "result":
                        results.append(
                            {
                                "case": row["case"],
                                "answer": value[0],
                                "refs": [s.quote for s in value[1]],
                            }
                        )
        (DIR / f"replay-{name}.json").write_text(
            json.dumps(results, ensure_ascii=False, indent=2) + "\n", "utf8"
        )
        print(name, len(results), results[1]["answer"].count("- "))


def combined():
    rows = json.loads((DIR / "retrieval-after.json").read_text("utf8"))
    # Both evaluations use exactly the same indexed strings and case order.
    from .run import cases

    return [
        [CONTEXT[k - len(cases)] for k in row["ids"] if k >= len(cases)]
        for row in rows[-3:]
    ]


if __name__ == "__main__":
    if sys.argv[1:] == ["--free-combined"]:
        asyncio.run(run("lite", "combined", 3, combined()))
    else:
        asyncio.run(replay())

"""Offline equal-slot evaluation using the optional local model and saved rankings."""

import json

from sqlalchemy.orm import Session

from app.config import settings
from app.database import engine

from .graph import evaluate, root

if __name__ == "__main__":
    settings.embedding_provider = "local"
    for mode in ("local", "replay"):
        with Session(engine) as db:
            frozen = (
                json.loads((root / "graph-results.json").read_text())
                if mode == "replay"
                else None
            )
            report = evaluate(db, equal=True, replay=frozen)
            if frozen:
                report["model"] = (
                    "Gemini Embedding 2 frozen top five, all labelled chunks eligible, no tail ranking"
                )
            (root / f"graph-{mode}.json").write_text(
                json.dumps(report, indent=2) + "\n"
            )
            print(mode, report["hybrid"], report["graph"])

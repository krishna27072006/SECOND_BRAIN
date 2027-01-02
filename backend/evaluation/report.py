"""Verify stored scores and print paired statistics offline."""

import json
from statistics import mean, median

from .compare import DIR, MODELS, grade
from .suite import CASES


def verify(name, rows):
    for i, row in enumerate(rows):
        if row["id"] != i + 1 or row["model"] != MODELS[name][1]:
            raise ValueError("Unexpected result order or model")
        if "error" in row:
            continue
        for k, v in grade(CASES[i], row["response"]).items():
            if row[k] != v:
                raise ValueError(f"{name} case {i + 1} changed {k}")


def report():
    for path in sorted(DIR.glob("*.json")):
        rows = json.loads(path.read_text("utf8"))
        verify(path.stem, rows)
        for n in sorted({5, 12, len(rows)}):
            sample = rows[:n]
            failures = [r["error"] for r in sample if "error" in r]
            if failures:
                print(path.stem, len(sample), failures, sample[-1]["seconds"])
                break
            if len(sample) < n:
                break
            print(
                path.stem,
                n,
                round(mean(r["score"] for r in sample), 2),
                sum(r["valid"] for r in sample),
                sum(r.get("exact", False) for r in sample),
                round(median(r["seconds"] for r in sample), 3),
                sum(r["tokens"] for r in sample)
                if all(r["tokens"] is not None for r in sample)
                else "unknown",
            )


if __name__ == "__main__":
    report()

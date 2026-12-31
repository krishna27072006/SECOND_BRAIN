"""Two-sided, source-owned evidence with conservative direct-conflict checks."""

import re
from typing import Literal

from pydantic import BaseModel, Field

from .answers import Proof, normalize, verified


class Conflict(BaseModel):
    a: Proof
    b: Proof
    claim_a: str = Field(min_length=5, max_length=420)
    claim_b: str = Field(min_length=5, max_length=420)
    classification: Literal[
        "Direct contradiction", "Contextual difference", "Uncertain conflict"
    ]
    context: str = Field(min_length=1, max_length=400)
    explanation: str = Field(min_length=1, max_length=500)


PROMPT = """
Also check for differences between documents in measurements, claims, definitions, recommendations or conclusions.
Cite a and b from separate documents. Copy each claim verbatim as a complete sentence within that excerpt, including qualifiers. Never strip context.
Direct contradiction requires mutually incompatible assertions about the same subject, metric, time, population and conditions. Historical changes, different baselines, versions, methods or assumptions are contextual differences only. Use uncertain conflict for genuinely unresolved scope. Omit synonyms, complementary accounts, speculative disagreements and equivalent units. Give relevant context and explain the apparent difference without deciding who is right. Return empty conflicts if none."""
YEAR = re.compile(r"\b(?:19|20)\d\d\b")
NUMBER = re.compile(r"(?<!\w)-?\d+(?:\.\d+)?")
NEGATION = re.compile(r"\b(?:not|never)\s+")


def classify(a, b, label):
    x, y = [t.casefold().rstrip(". ") for t in (a, b)]
    if x == y:
        return None
    if YEAR.findall(x) != YEAR.findall(y):
        return "Contextual difference"
    if label != "Direct contradiction":
        return label
    # Reserve the strongest label for closely aligned numeric or polarity pairs.
    if NUMBER.sub("#", x) == NUMBER.sub("#", y):
        pairs = list(zip(NUMBER.findall(x), NUMBER.findall(y), strict=True))
        different = sum(float(m) != float(n) for m, n in pairs)
        if not different:
            return None
        if different == 1 and not re.search(
            r"\b(version|phase|group|trial|cohort|year|day|week|age)\s+\d", x + " " + y
        ):
            return label
    if NEGATION.sub("", x) == NEGATION.sub("", y) and bool(NEGATION.search(x)) != bool(
        NEGATION.search(y)
    ):
        return label
    return "Uncertain conflict"


def validate(items, spans):
    result = []
    seen = set()
    for item in items:
        sources = verified([item.a, item.b], spans)
        if len({s.document_id for s in sources}) != 2:
            continue
        claims = [normalize(item.claim_a), normalize(item.claim_b)]
        # Reject cropped qualifiers such as "In the winter, latency is ...".
        if not all(
            re.search(
                r"(?:^|(?<=[.!?।])\s+)"
                + re.escape(c)
                + r"(?=$|[.!?।](?:\s|$)|(?<=[.!?।])\s)",
                s.quote,
            )
            for c, s in zip(claims, sources, strict=True)
        ):
            continue
        label = classify(*claims, item.classification)
        if label == "Direct contradiction" and YEAR.findall(
            sources[0].quote
        ) != YEAR.findall(sources[1].quote):
            label = "Contextual difference"
        pair = tuple(sorted(claims))
        if not label or pair in seen:
            continue
        seen.add(pair)
        result.append(
            {
                "classification": label,
                "explanation": item.explanation,
                "context": item.context,
                "claims": [
                    {"text": c, "source": s.model_dump(mode="json")}
                    for c, s in zip(claims, sources, strict=True)
                ],
            }
        )
    return result

"""Per-request consent. An alternate must validate completely before first output."""

import asyncio
import json
from dataclasses import dataclass
from time import monotonic

from ..config import settings
from . import answers, dialogue, provider, usage
from .generation import Failure, Provider


def category(payload):
    if "layout" not in payload:
        return "structured"
    if payload.get("history") and dialogue.continuation(payload["question"]):
        return "followup"
    if (
        payload.get("intent") == "connections"
        or payload.get("depth") == "comprehensive"
    ):
        return "synthesis"
    if payload.get("depth") == "expanded":
        return "technical"
    return "routine"


@dataclass
class Health:
    failures: int = 0
    until: float = 0

    def failed(self, rate=False):
        self.failures += 1
        if rate or self.failures >= 2:
            self.until = monotonic() + (300 if rate else 90)

    def reset(self):
        self.failures = 0
        self.until = 0


health = {"groq": Health(), "gemini": Health()}


def alternate(system, body, schema):
    p = Provider(
        "groq",
        settings.groq_chat_model,
        settings.groq_api_key.get_secret_value(),
        limit=1,
        timeout=12,
    )
    with p.client:
        return p.generate(system, body, schema).text


@dataclass
class Route:
    consent: bool = False
    used: str | None = None

    async def generate(self, system, payload, schema):
        groq = health["groq"]
        if (
            self.consent
            and settings.groq_api_key.get_secret_value()
            and not payload.get("personal_context")
            and category(payload) in settings.groq_routes
            and monotonic() >= groq.until
        ):
            instruction = system + "\nReturn JSON matching " + json.dumps(schema)
            body = json.dumps(payload, ensure_ascii=False)
            estimate = len((instruction + body).encode()) // 2 + 1200
            if estimate <= settings.groq_tpm:
                try:
                    await asyncio.to_thread(
                        usage.reserve,
                        "groq:" + settings.groq_chat_model,
                        1,
                        estimate,
                        0,
                    )
                    raw = await asyncio.to_thread(alternate, instruction, body, schema)
                    output = answers.Structured.model_validate_json(raw)
                    ids = {p["id"] for p in payload["passages"]}
                    if any(
                        not b.answer.strip()
                        or any(e.id not in ids for e in b.evidence)
                        or "[[" in b.answer + b.label
                        for b in output.blocks
                    ):
                        raise answers.InvalidEvidence
                except usage.Limit:
                    pass
                except (Failure, ValueError, TimeoutError) as exc:
                    groq.failed(str(exc) == "rate")
                else:
                    groq.reset()
                    self.used = "Groq · " + settings.groq_chat_model
                    yield raw
                    return
        gemini = health["gemini"]
        if monotonic() < gemini.until:
            raise usage.Limit("minute")
        self.used = "Gemini · " + settings.gemini_chat_model
        try:
            async for part in provider.generate(system, payload, schema):
                yield part
        except Exception as exc:
            code = getattr(exc, "code", None)
            if code in (429, 500, 502, 503, 504) or isinstance(exc, TimeoutError):
                gemini.failed(code == 429)
            raise
        gemini.reset()

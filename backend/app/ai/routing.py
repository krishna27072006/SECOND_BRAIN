"""Per-request consent. An alternate must validate completely before first output."""

import asyncio
import json
from dataclasses import dataclass
from time import monotonic

from ..config import settings
from . import answers, dialogue, provider, quality, usage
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
                    answers.Structured.model_validate_json(raw)
                    if review(raw, payload):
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
            needs = payload.get("requested_elements", [])
            # Only explicitly constrained answers wait for a pre-publication check.
            if not needs:
                async for part in provider.generate(system, payload, schema):
                    yield part
            else:
                start = monotonic()
                raw = "".join(
                    [s async for s in provider.generate(system, payload, schema)]
                )
                problems = review(raw, payload)
                if problems and not self.consent and monotonic() - start < 10:
                    # Do not resend a draft, switch providers or publish intermediate output.
                    try:
                        async with asyncio.timeout(20):
                            revised = "".join(
                                [
                                    s
                                    async for s in provider.generate(
                                        system
                                        + "\nAddress these previously missed requirements if supported: "
                                        + ", ".join(problems),
                                        payload,
                                        schema,
                                    )
                                ]
                            )
                        if review(revised, payload) == []:
                            raw = revised
                    except Exception:  # noqa: BLE001 - preserve a valid first answer
                        yield raw
                        return
                yield raw
        except Exception as exc:
            code = getattr(exc, "code", None)
            if not isinstance(exc, usage.Limit) and (
                code in (429, 500, 502, 503, 504) or isinstance(exc, TimeoutError)
            ):
                gemini.failed(code == 429)
            raise
        gemini.reset()


def review(raw, payload):
    """Only repair complete, source-backed chat answers. Leave abstentions alone."""
    data = json.loads(raw)
    if not data.get("blocks"):
        return None
    output = answers.Structured.model_validate(
        quality.bullets(data, payload["requested_elements"])
    )
    excerpts = {p["id"]: p["text"] for p in payload["passages"]}
    for b in output.blocks:
        if (
            not b.answer.strip()
            or "[[" in b.answer + b.label
            or any(p.id not in excerpts for p in b.evidence)
        ):
            raise answers.InvalidEvidence
        if not quality.supported(b.answer, [excerpts[p.id] for p in b.evidence]):
            raise answers.InvalidEvidence
    return quality.missing(
        payload["requested_elements"], "\n".join(b.answer for b in output.blocks)
    )

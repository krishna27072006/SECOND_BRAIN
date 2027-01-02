"""Project-local reservations. Never store prompts, keys or user IDs."""

import asyncio
import logging
import random
from datetime import timedelta

from sqlalchemy import delete, func, select

from ..config import settings
from ..database import engine
from ..models import ProviderUsage as U


class Limit(Exception):
    code = 429


def reserve(model, units, estimate, attempt):
    embedding = model == settings.gemini_embedding_model
    groq = model.startswith("groq:")
    rpm = (
        settings.groq_rpm
        if groq
        else settings.gemini_embed_rpm
        if embedding
        else settings.gemini_chat_rpm
    )
    tpm = (
        settings.groq_tpm
        if groq
        else settings.gemini_embed_tpm
        if embedding
        else settings.gemini_chat_tpm
    )
    rpd = (
        settings.groq_rpd
        if groq
        else settings.gemini_embed_rpd
        if embedding
        else settings.gemini_chat_rpd
    )
    with engine.begin() as db:
        db.execute(select(func.pg_advisory_xact_lock(51001)))
        now = func.clock_timestamp()
        minute = now - timedelta(seconds=60)
        zone = "America/Los_Angeles"
        midnight = func.timezone(zone, func.date_trunc("day", func.timezone(zone, now)))
        db.execute(delete(U).where(U.created_at < now - timedelta(days=2)))
        recent, tokens, daily, total = db.execute(
            select(
                func.sum(U.units).filter(U.created_at >= minute),
                func.sum(U.estimate).filter(U.created_at >= minute),
                func.sum(U.units).filter(U.created_at >= midnight),
                func.sum(U.estimate).filter(U.created_at >= midnight),
            ).where(U.model == model)
        ).one()
        if (daily or 0) + units > rpd or (
            groq and (total or 0) + estimate > settings.groq_tpd
        ):
            raise Limit("perday")
        if (recent or 0) + units > rpm or ((tokens or 0) + estimate > tpm):
            raise Limit("minute")
        db.execute(
            U.__table__.insert().values(
                model=model,
                units=units,
                estimate=estimate,
                attempt=attempt,
                created_at=now,
            )
        )
    logging.getLogger("uvicorn.error").info(
        "Generation model=%s units=%d estimated_tokens=%d retry=%d",
        model,
        units,
        estimate,
        attempt,
    )


async def guarded(model, units, estimate, call):
    for attempt in range(3):
        await asyncio.to_thread(reserve, model, units, estimate, attempt)
        try:
            return await call()
        except Exception as exc:
            if attempt == 2 or getattr(exc, "code", 0) not in (500, 502, 503, 504):
                raise
            await asyncio.sleep(2**attempt + random.random())

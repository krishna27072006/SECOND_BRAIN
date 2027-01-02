"""Gemini transport. Keep prompts, responses and SDK exceptions out of logs."""

import asyncio
import json
import logging

from google import genai
from google.genai import types

from ..config import settings
from .dialogue import budget
from .usage import guarded


def client():
    key = settings.gemini_api_key.get_secret_value()
    if not key:
        raise RuntimeError("Gemini is not configured")
    return genai.Client(
        api_key=key,
        http_options=types.HttpOptions(
            timeout=30000, retry_options=types.HttpRetryOptions(attempts=1)
        ),
    ).aio


async def embed_remote(model, texts, query):
    vectors = []
    prefix = "task: question answering | query: " if query else "title: none | text: "
    async with client() as api:
        start = 0
        while start < len(texts):
            end = start
            estimate = 0
            while end < min(len(texts), start + min(16, settings.gemini_embed_rpm)):
                cost = len((prefix + texts[end]).encode()) + 8
                if end > start and cost + estimate > settings.gemini_embed_tpm:
                    break
                estimate += cost
                end += 1
            batch = [
                types.Content(parts=[types.Part.from_text(text=prefix + t)])
                for t in texts[start:end]
            ]
            async with asyncio.timeout(35):
                result = await guarded(
                    model,
                    len(batch),
                    estimate,
                    lambda batch=batch: api.models.embed_content(
                        model=model,
                        contents=batch,
                        config=types.EmbedContentConfig(output_dimensionality=768),
                    ),
                )
            start = end
            vectors.extend(item.values for item in result.embeddings)
    return vectors


async def generate(system, payload, schema):
    model = settings.gemini_chat_model
    config = types.GenerateContentConfig(
        system_instruction=system,
        response_mime_type="application/json",
        response_json_schema=schema,
        max_output_tokens=budget(
            payload["question"], sum(len(p["text"]) for p in payload["passages"])
        ),
        thinking_config=types.ThinkingConfig(thinking_level="minimal")
        if model.startswith("gemini-3")
        else None,
    )
    async with client() as api:
        body = json.dumps(payload, ensure_ascii=False)
        stream = await guarded(
            model,
            1,
            len(system)
            + len(body)
            + len(json.dumps(schema))
            + config.max_output_tokens,
            lambda: api.models.generate_content_stream(
                model=model, contents=body, config=config
            ),
        )
        tokens = None
        async for part in stream:
            if part.usage_metadata:
                tokens = part.usage_metadata.total_token_count
            if any(
                c.finish_reason == types.FinishReason.MAX_TOKENS
                for c in getattr(part, "candidates", []) or []
            ):
                raise ValueError("Incomplete Gemini output")
            if part.text:
                yield part.text
        logging.getLogger("uvicorn.error").info(
            json.dumps({"event": "chat", "model": model, "tokens": tokens})
        )

"""Gemini transport. Keep prompts, responses and SDK exceptions out of logs."""

import asyncio
import json
import logging

from google import genai
from google.genai import types

from ..config import settings
from .dialogue import budget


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
        for start in range(0, len(texts), 16):
            batch = [
                types.Content(parts=[types.Part.from_text(text=prefix + t)])
                for t in texts[start : start + 16]
            ]
            async with asyncio.timeout(35):
                result = await api.models.embed_content(
                    model=model,
                    contents=batch,
                    config=types.EmbedContentConfig(output_dimensionality=768),
                )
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
        stream = await api.models.generate_content_stream(
            model=model, contents=json.dumps(payload, ensure_ascii=False), config=config
        )
        tokens = None
        async for part in stream:
            if part.usage_metadata:
                tokens = part.usage_metadata.total_token_count
            if part.text:
                yield part.text
        logging.getLogger("uvicorn.error").info(
            json.dumps({"event": "chat", "model": model, "tokens": tokens})
        )

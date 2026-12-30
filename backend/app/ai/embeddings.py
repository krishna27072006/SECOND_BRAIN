import asyncio
import json
import logging
from collections import OrderedDict
from functools import lru_cache
from hashlib import sha256
from threading import Lock
from time import monotonic

import numpy as np
from sqlalchemy import select

from ..config import settings
from ..models import Chunk, Document
from .provider import embed_remote

LOCAL_MODEL = "minishlab/potion-base-8M"


def profile() -> tuple[str, int]:
    if settings.embedding_provider == "local":
        return LOCAL_MODEL, 256
    return settings.gemini_embedding_model, 768


@lru_cache(maxsize=1)
def local_model():
    from model2vec import StaticModel

    path = settings.storage_dir / "models" / "potion"
    return StaticModel.from_pretrained(
        path if path.is_dir() else LOCAL_MODEL, max_length=None, force_download=False
    )


def embed(texts: list[str], *, query: bool = False) -> tuple[str, list[list[float]]]:
    local = settings.embedding_provider == "local"
    model, dimensions = profile()
    if local:
        vectors = local_model().encode(texts, max_length=None)
    else:
        vectors = asyncio.run(embed_remote(model, texts, query))
    matrix = np.asarray(vectors, dtype=np.float32)
    if (
        matrix.shape != (len(texts), dimensions)
        or not np.isfinite(matrix).all()
        or (np.linalg.norm(matrix, axis=1) == 0).any()
    ):
        raise ValueError("Invalid embeddings")
    logging.getLogger("uvicorn.error").info(
        json.dumps({"event": "embedded", "model": model, "chunks": len(texts)})
    )
    return model, matrix.tolist()


# Each stripe coalesces simultaneous misses within a workspace and mode.
_stripes = [(Lock(), OrderedDict()) for _ in range(32)]


def cached(workspace, texts, *, query=False, sessions=None):
    model, dim = profile()
    lock, cache = _stripes[hash((workspace, query)) % len(_stripes)]

    def key(text):
        return workspace, query, model, dim, sha256(text.encode()).digest()

    with lock:
        found = {}
        missing = set(texts)
        for text in list(missing):
            k = key(text)
            if k in cache and cache[k][0] > monotonic():
                found[text] = cache[k][1]
                cache.move_to_end(k)
                missing.remove(text)
        if sessions and missing and not query:
            with sessions() as db:
                for text, vector in db.execute(
                    select(Chunk.content, Chunk.embedding)
                    .join(Document, Document.id == Chunk.document_id)
                    .where(
                        Document.workspace_id == workspace,
                        Chunk.embedding_model == model,
                        Chunk.content.in_(missing),
                    )
                    .distinct(Chunk.content)
                ):
                    if len(vector) == dim:
                        found[text] = list(vector)
        pending = [t for t in dict.fromkeys(texts) if t not in found]
        if pending:
            name, generated = embed(pending, query=True) if query else embed(pending)
            if name != model or any(len(v) != dim for v in generated):
                raise ValueError("Embedding profile changed")
            found.update(zip(pending, generated, strict=True))
        for text, vector in found.items():
            k = key(text)
            cache[k] = (monotonic() + (600 if query else 3600), vector)
            cache.move_to_end(k)
            if len(cache) > 64:
                cache.popitem(last=False)
        logging.getLogger("uvicorn.error").info(
            "Embedding reuse query=%s hits=%d inputs=%d",
            query,
            len(texts) - len(pending),
            len(texts),
        )
        return model, [found[t] for t in texts]

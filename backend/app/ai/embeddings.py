import asyncio
import json
import logging
from functools import lru_cache

import numpy as np

from ..config import settings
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

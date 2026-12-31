import asyncio
import json
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text
from starlette.concurrency import run_in_threadpool

from . import ingestion
from .config import settings
from .dependencies import DB, limiter
from .graph import jobs
from .routers import (
    auth,
    chat,
    documents,
    graph,
    insights,
    memory,
    synthesis,
    workspaces,
)


@asynccontextmanager
async def lifespan(app):
    await run_in_threadpool(ingestion.recover)
    if app.dependency_overrides:
        yield
        return
    await run_in_threadpool(jobs.recover)
    task = asyncio.create_task(jobs.worker())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="SecondBrain", lifespan=lifespan)
app.state.limiter = limiter
for router in (
    auth.router,
    workspaces.router,
    documents.router,
    chat.router,
    insights.router,
    graph.router,
    synthesis.router,
    memory.router,
):
    app.include_router(router, prefix="/api/v1")


@app.middleware("http")
async def protect(request: Request, call_next):
    if (
        request.method not in {"GET", "HEAD", "OPTIONS"}
        and request.headers.get("origin") != settings.app_origin
    ):
        return JSONResponse({"detail": "Invalid request origin."}, 403)
    if request.url.path.startswith("/api/v1/documents") and request.method in {
        "POST",
        "PATCH",
    }:
        length = request.headers.get("content-length", "0")
        limit = (
            (settings.max_pdf_mb * 1024**2 + 65536)
            if request.url.path.endswith("/upload")
            else 4 * 1024**2
            if request.url.path.endswith(("/documents/url", "/retry"))
            else 1024**2
        )
        if not length.isdigit() or len(length) > 10 or int(length) > limit:
            return JSONResponse({"detail": "Request too large."}, 413)
        if (
            "transfer-encoding" in request.headers
            or "content-length" not in request.headers
        ):
            return JSONResponse({"detail": "Content length required."}, 411)
    try:
        response = await call_next(request)
    except Exception as exc:  # noqa: BLE001 - keep internal errors out of HTTP responses
        logging.getLogger(__name__).error(
            json.dumps({"event": "request_failed", "error": type(exc).__name__})
        )
        return JSONResponse({"detail": "Service unavailable."}, 500)
    response.headers["Cache-Control"] = "no-store"
    # Compression proxies can buffer a short event stream until it is complete.
    if response.headers.get("content-type", "").startswith("text/event-stream"):
        response.headers["Cache-Control"] = "no-store, no-transform"
    logging.getLogger("uvicorn.error").info(
        json.dumps({"method": request.method, "status": response.status_code})
    )
    return response


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse(
        {
            "detail": "Check your inputs. Passwords must contain 12–128 characters."
            if "/auth/" in request.url.path
            else "Check the title, text and tags."
            if "/documents" in request.url.path
            else "Check the question, selection or title."
        },
        422,
    )


@app.exception_handler(RateLimitExceeded)
async def throttled(request, exc):
    return JSONResponse({"detail": "Too many attempts. Try again in a minute."}, 429)


@app.get("/api/v1/health")
def health(db: DB):
    db.execute(
        text("SELECT '[1,2]'::vector <-> '[1,3]'::vector FROM alembic_version")
    ).scalar_one()
    return {"status": "ok"}

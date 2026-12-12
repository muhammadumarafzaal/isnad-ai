"""FastAPI application.  Run: uv run uvicorn isnad.api.main:app --reload --port 8000"""
from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from isnad.config import get_settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("isnad.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    import asyncio

    from isnad.api.runtime import get_graph
    from isnad.rag.retriever import encode_query

    # Warm up in a thread: DB setup for checkpointer/store + load the query encoder once, so the
    # first user doesn't pay the model load. (The cross-encoder is not used online; see retriever.)
    await asyncio.to_thread(get_graph)
    await asyncio.to_thread(encode_query, "warm up")
    log.info("Isnad AI ready")
    yield


app = FastAPI(title="Isnad AI", version="0.1.0", lifespan=lifespan,
              description="Multilingual agentic RAG over authentic hadith collections.")

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_credentials=True,  # cookies; therefore origins must be explicit, never "*"
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type", "Authorization"],
)


@app.middleware("http")
async def security_and_logging(request: Request, call_next):
    rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
    t0 = time.perf_counter()
    response = await call_next(request)
    response.headers.update({
        "X-Request-ID": rid,
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "Permissions-Policy": "camera=(), geolocation=(), microphone=(self)",
        "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    })
    if get_settings().cookie_secure:
        response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
    log.info("%s %s %s %dms rid=%s", request.method, request.url.path, response.status_code,
             (time.perf_counter() - t0) * 1000, rid)
    return response


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("unhandled error on %s", request.url.path)
    return JSONResponse({"detail": "Internal server error"}, status_code=500)


@app.get("/health")
def health():
    return {"status": "ok"}


from isnad.api.routes import auth, chat, hadith, voice  # noqa: E402

app.include_router(auth.router)
app.include_router(chat.router)
app.include_router(hadith.router)
app.include_router(voice.router)

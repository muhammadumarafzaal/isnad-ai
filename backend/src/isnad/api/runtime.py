"""Process-wide agent runtime: Postgres checkpointer (short-term memory) + Postgres store
(long-term memory) + compiled graph, and a sync->async bridge for streaming."""
from __future__ import annotations

import asyncio
import threading
from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Any

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.store.postgres import PostgresStore
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from isnad.config import get_settings
from isnad.rag.agent import build_graph
from isnad.rag.llm import _export_keys


@lru_cache
def _pool() -> ConnectionPool:
    url = get_settings().database_url.replace("postgresql+psycopg://", "postgresql://")
    return ConnectionPool(url, max_size=10, kwargs={"autocommit": True, "prepare_threshold": 0,
                                                    "row_factory": dict_row}, open=True)


@lru_cache
def get_graph():
    _export_keys()
    saver, store = PostgresSaver(_pool()), PostgresStore(_pool())
    saver.setup()
    store.setup()
    return build_graph(checkpointer=saver, store=store)


_SENTINEL = object()


async def astream_graph(inputs: dict, config: dict) -> AsyncIterator[tuple[str, Any]]:
    """Run the (sync) graph in a worker thread and yield (mode, chunk) pairs asynchronously.
    Sync nodes keep the code simple and the sync Postgres store safe to call from nodes."""
    loop = asyncio.get_running_loop()
    q: asyncio.Queue = asyncio.Queue()

    def worker() -> None:
        try:
            for item in get_graph().stream(inputs, config, stream_mode=["updates", "messages"]):
                loop.call_soon_threadsafe(q.put_nowait, item)
        except Exception as e:  # noqa: BLE001  surfaced to the client as an error event
            loop.call_soon_threadsafe(q.put_nowait, ("error", e))
        finally:
            loop.call_soon_threadsafe(q.put_nowait, _SENTINEL)

    threading.Thread(target=worker, daemon=True).start()
    while (item := await q.get()) is not _SENTINEL:
        yield item

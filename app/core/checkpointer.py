"""
Wires up the LangGraph Postgres checkpointer so agent conversation state
(in-progress drafts, chat history per session) survives a page refresh.

The checkpointer manages its OWN tables (checkpoints, checkpoint_writes, etc.)
via `.setup()` — these are separate from our Alembic-managed app tables and
should not be added to Base.metadata.

Usage (typically in main.py's lifespan / startup):

    from app.core.checkpointer import get_checkpointer

    async with get_checkpointer() as checkpointer:
        await checkpointer.setup()          # idempotent, safe to call every startup
        graph = build_agent_graph(checkpointer=checkpointer)
        ...
"""
from contextlib import asynccontextmanager

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from app.core.config import settings


@asynccontextmanager
async def get_checkpointer():
    async with AsyncPostgresSaver.from_conn_string(settings.CHECKPOINTER_DATABASE_URL) as checkpointer:
        yield checkpointer
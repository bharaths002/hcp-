"""
FastAPI entry point. Run with:  uvicorn app.main:app --reload

The LangGraph checkpointer is opened once at startup (not per-request) and
kept alive for the app's lifetime via FastAPI's lifespan — reopening a
Postgres connection pool on every chat message would be wasteful and slow.
The compiled graph is built once here and stored on app.state, so every
request in app/api/chat.py reuses the same graph + connection pool.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.agents.graph import build_agent_graph
from app.api.chat import router as chat_router
from app.api.interactions import router as interactions_router
from app.core.checkpointer import get_checkpointer
from app.core.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with get_checkpointer() as checkpointer:
        await checkpointer.setup()  # idempotent — creates checkpoint tables if missing
        app.state.graph = build_agent_graph(checkpointer=checkpointer)
        yield
    # checkpointer's connection pool closes automatically on context exit


def create_app() -> FastAPI:
    app = FastAPI(title=settings.APP_NAME, lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(chat_router, prefix="/api")
    app.include_router(interactions_router, prefix="/api")

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok"}

    return app


app = create_app()
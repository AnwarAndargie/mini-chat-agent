"""FastAPI application."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core import settings
from app.core.logging import configure_logging
from app.middleware import REQUEST_ID_HEADER, RequestContextMiddleware
from app.routers import auth, chat, health
from app.services.db import close_http_client

configure_logging(settings.log_level, settings.log_format)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await close_http_client()


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Tool-using chat agent API (Claude or Gemini) with Supabase, a news & trends MCP server and Tavily",
    lifespan=lifespan,
)

# CORS: every response gets CORS headers, errors included.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[REQUEST_ID_HEADER, "Retry-After"],
)
# Request id and access log (outermost, so every response carries the id).
app.add_middleware(RequestContextMiddleware)

# Authentication is a dependency on the routes that need it (app.dependencies).
app.include_router(health.router, prefix="/health", tags=["health"])
app.include_router(auth.router, prefix="/auth", tags=["auth"])
app.include_router(chat.router, prefix="/chat", tags=["chat"])


@app.get("/")
async def root():
    return {"message": settings.app_name, "version": "1.0.0", "status": "running"}

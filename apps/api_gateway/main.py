"""
API Gateway - Public entrypoint for the Multi-Agent System.
Handles routing, goal submission, and HITL endpoints.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from apps.api_gateway.routes import goals, hitl, health, ingest
from common.config import settings
from common.logging import get_logger
from common import tracing

log = get_logger("api_gateway")


@asynccontextmanager
async def lifespan(app: FastAPI):
    from common import database as db
    await db.init_db()
    log.info("api_startup", host=settings.api_host, port=settings.api_port)
    log.info("langfuse_status", enabled=tracing.langfuse is not None)
    yield
    # Flush traces on shutdown
    tracing.flush()
    log.info("api_shutdown")


app = FastAPI(
    title="Multi-Agent System API",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routes
app.include_router(health.router, tags=["health"])
app.include_router(goals.router, prefix="/api/v1", tags=["goals"])
app.include_router(hitl.router, prefix="/api/v1", tags=["hitl"])
app.include_router(ingest.router, prefix="/api/v1", tags=["ingest"])


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=settings.api_host, port=settings.api_port)

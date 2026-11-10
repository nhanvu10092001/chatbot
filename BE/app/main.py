"""FastAPI Application Entry Point."""

import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.services.file_storage import init_minio
from app.routers import router
from app.agent.patch_langchain import apply_langchain_patches

logger = logging.getLogger("app.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan context manager for startup and shutdown events."""
    logger.info("Ensuring database schema tables exist...")
    try:
        from app.database import Base, engine
        import app.models  # noqa: F401
        Base.metadata.create_all(bind=engine)
        from app.services.auth_service import ensure_seed_data_sync, sync_live_models_to_db
        ensure_seed_data_sync()
        sync_res = await sync_live_models_to_db()
        logger.info(f"Startup live model sync: {sync_res.get('status')} ({sync_res.get('synced_count', 0)} models)")
    except Exception as e:
        logger.warning(f"Database schema auto-initialization or model sync warning: {e}")

    logger.info("Initializing file storage bucket...")
    try:
        init_minio()
    except Exception as e:
        logger.error(f"Failed to initialize file storage: {e}")
    yield
    logger.info("Shutting down FastAPI application...")


app = FastAPI(
    title="RAG & Agent Backend",
    version="1.0.0",
    lifespan=lifespan,
)

# Enable CORS for frontend integration using explicit origins from configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["health"])
async def health_check():
    """Simple liveness probe — returns 200 when the server is running."""
    return {"status": "ok"}


# Register endpoints from routers
app.include_router(router)

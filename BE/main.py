"""FastAPI bootstrapper script."""

import logging
import os
import uvicorn
from app.config import settings
from app.main import app, health_check  # Expose /health check endpoint

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("BE.main")

if __name__ == "__main__":
    host = settings.server_host or "0.0.0.0"
    logger.info(f"Starting FastAPI server via bootstrapper on {host}:{settings.server_port}")
    uvicorn.run(
        "app.main:app",
        host=host,
        port=settings.server_port,
        reload=True
    )

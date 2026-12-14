"""FastAPI application entry point."""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

import hmac

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from artomate.api.routes import analytics, assets, health, jobs, products, telegram, metrics, upload, viral
from artomate.core.config import get_config
from artomate.db.database import init_db
from artomate.utils.init import initialize_system, shutdown_system


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan handler.

    Args:
        app: FastAPI application

    Yields:
        None
    """
    # Startup
    logger.info("Starting Artomate API...")
    
    # Initialize all system components
    try:
        initialize_system()
        logger.info("✅ System components initialized")
    except Exception as e:
        logger.error(f"System initialization failed: {e}")
        raise
    
    # Ensure database is initialized
    try:
        init_db()
        logger.info("Database ready")
    except Exception as e:
        logger.warning(f"Database initialization skipped: {e}")

    yield

    # Shutdown
    logger.info("Shutting down Artomate API...")
    shutdown_system()


# Create FastAPI app
config = get_config()

app = FastAPI(
    title="Artomate API",
    description="Content-to-Commerce Automation System",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in config.cors_origins.split(",") if o.strip()],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    """All /api/* routes need the X-API-Key header (API_SECRET_KEY in .env)."""
    key = get_config().api_secret_key
    if not key or key == "change-this-secret-key":
        raise HTTPException(status_code=503, detail="Set API_SECRET_KEY in .env to use the API")
    if not x_api_key or not hmac.compare_digest(x_api_key, key):
        raise HTTPException(status_code=401, detail="Missing or wrong X-API-Key")


_auth = [Depends(require_api_key)]

# Register routes
app.include_router(health.router, prefix="/health", tags=["Health"])
app.include_router(metrics.router, prefix="/metrics", tags=["Metrics"])
app.include_router(upload.router, prefix="/api/upload", dependencies=_auth, tags=["Upload"])
app.include_router(viral.router, prefix="/api/viral", dependencies=_auth, tags=["Viral Content"])
app.include_router(jobs.router, prefix="/api/jobs", dependencies=_auth, tags=["Jobs"])
app.include_router(assets.router, prefix="/api/assets", dependencies=_auth, tags=["Assets"])
app.include_router(products.router, prefix="/api/products", dependencies=_auth, tags=["Products"])
app.include_router(analytics.router, prefix="/api/analytics", dependencies=_auth, tags=["Analytics"])
app.include_router(telegram.router, prefix="/telegram", tags=["Telegram"])


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "name": "Artomate API",
        "version": "0.1.0",
        "docs": "/docs",
        "health": "/health",
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)

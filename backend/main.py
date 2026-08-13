# THIRD EYE - FastAPI Application Entry Point (Sprint 1)
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.config.config import settings
from backend.routes.api_v1 import api_router
from backend.utils.exceptions import DomainException
from backend.middleware.exception_handler import (
    domain_exception_handler, generic_exception_handler
)
from backend.utils.logger import logger
from database.seed import seed_database

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="Enterprise API backend for AI-Based Criminal Identification System (Third Eye).",
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url="/docs",
    redoc_url="/redoc",
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Exception Handlers
app.add_exception_handler(DomainException, domain_exception_handler)
app.add_exception_handler(Exception, generic_exception_handler)

import os
from fastapi.staticfiles import StaticFiles

# Mount Uploads directory for serving criminal mugshots
uploads_dir = os.path.abspath("backend/uploads")
os.makedirs(uploads_dir, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=uploads_dir), name="uploads")

# Mount CCTV derived artifacts (sampled frames + face snapshots)
cctv_output_dir = os.path.abspath(settings.CCTV_OUTPUT_DIR)
os.makedirs(cctv_output_dir, exist_ok=True)
app.mount(
    settings.CCTV_OUTPUT_PREFIX,
    StaticFiles(directory=cctv_output_dir),
    name="cctv_output",
)

# Include API v1 Routers
app.include_router(api_router, prefix=settings.API_V1_STR)

@app.on_event("startup")
def startup_event():
    logger.info(f"Starting {settings.PROJECT_NAME} (v{settings.VERSION})...")
    seed_database()
    _recover_stale_jobs()


def _recover_stale_jobs():
    """Reset videos left in queued/processing by a crash or restart."""
    try:
        from backend.database.session import SessionLocal
        from backend.repositories.cctv_repository import CCTVRepository
        session = SessionLocal()
        try:
            fixed = CCTVRepository(session).reset_stale_processing()
            if fixed:
                logger.warning(
                    "cctv | recovered %d stale processing job(s) after restart", fixed
                )
        finally:
            session.close()
    except Exception as exc:
        logger.warning("cctv | stale job recovery skipped: %s", exc)

@app.get("/health", tags=["System Health"])
def health_check():
    return {
        "status": "healthy",
        "system": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "environment": settings.ENV
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=True)

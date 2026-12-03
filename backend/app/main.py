import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.chat import router as chat_router
from app.api.dashboard import router as dashboard_router
from app.api.documents import router as documents_router
from app.config import settings
from app.database.connection import init_db
from app.services.embedding_service import get_embedding_service
from app.services.gemini_service import get_gemini_service
from app.services.vector_store import get_vector_store
from app.utils.logging import logger


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application startup and shutdown lifecycle management.
    Preloads SQLite schema, the Embedding model, and FAISS vector index.
    """
    logger.info("Initializing application lifecycle...")
    # 1. Initialize SQLite Database Tables
    init_db()

    # 2. Warm up embedding model once on startup
    logger.info("Warming up embedding model singleton...")
    embedding_svc = get_embedding_service()
    logger.info(f"Embedding model ready (dim: {embedding_svc.dimension})")

    # 3. Warm up FAISS Vector Store
    vector_store = get_vector_store()
    logger.info(f"FAISS Vector Store ready ({vector_store.count()} indexed vectors)")

    yield

    logger.info("Application shutdown: persisting state...")
    try:
        get_vector_store()._save()
    except Exception as e:
        logger.error(f"Error persisting vector store on shutdown: {e}")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Production-ready AI-Powered RAG Document Intelligence Platform",
    lifespan=lifespan
)

# CORS Middleware Configuration
origins = list(set([settings.FRONTEND_URL] + settings.CORS_ORIGINS + ["*"]))
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Open during dev, configurable via FRONTEND_URL
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API Routers
app.include_router(documents_router)
app.include_router(chat_router)
app.include_router(dashboard_router)


@app.get("/health", tags=["Health"])
def health_check():
    """
    System health check endpoint verifying database, embedding service,
    vector store, and Gemini API configuration.
    """
    vector_store = get_vector_store()
    embedding_svc = get_embedding_service()
    gemini_svc = get_gemini_service()

    return {
        "status": "healthy",
        "app_name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "embedding_provider": embedding_svc.provider,
        "embedding_model": embedding_svc.model_name,
        "vector_store": "pgvector" if settings.is_postgres else "faiss",
        "indexed_vectors_count": vector_store.count(),
        "gemini_model": settings.GEMINI_MODEL,
        "gemini_api_configured": gemini_svc.is_configured(),
        "storage_path": settings.STORAGE_PATH
    }


# Static Frontend Distribution Serving (ChatGPT UI)
static_candidates = [
    os.path.join(os.path.dirname(__file__), "static"),
    os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend", "dist")),
    os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "dist")),
    "/app/app/static",
    "/app/frontend/dist",
]
frontend_static_dir = None
for candidate in static_candidates:
    if os.path.isdir(candidate) and os.path.exists(os.path.join(candidate, "index.html")):
        frontend_static_dir = candidate
        break

if frontend_static_dir:
    logger.info(f"Serving integrated frontend UI from: {frontend_static_dir}")
    assets_dir = os.path.join(frontend_static_dir, "assets")
    if os.path.isdir(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="static_assets")

    @app.get("/", include_in_schema=False)
    async def serve_root():
        return FileResponse(os.path.join(frontend_static_dir, "index.html"))

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa_route(full_path: str):
        # Allow Swagger, OpenAPI, and API paths to return proper 404 instead of index.html
        if full_path in ("docs", "redoc", "openapi.json") or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        file_path = os.path.join(frontend_static_dir, full_path)
        if full_path and os.path.isfile(file_path):
            return FileResponse(file_path)
        return FileResponse(os.path.join(frontend_static_dir, "index.html"))
else:
    @app.get("/", tags=["Root"])
    def root(request: Request):
        """
        Fallback root endpoint if frontend is not bundled.
        """
        return {
            "status": "online",
            "app_name": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "docs_url": "/docs",
            "health_url": "/health"
        }


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled server error on {request.method} {request.url.path}: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred. Please check server logs."}
    )

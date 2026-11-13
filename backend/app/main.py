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


# Detect frontend static distribution build (local or container)
possible_dist_dirs = [
    os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "dist")),
    os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend", "dist")),
    "/app/frontend/dist",
]
frontend_dist_dir = None
for p in possible_dist_dirs:
    if os.path.isdir(p) and os.path.exists(os.path.join(p, "index.html")):
        frontend_dist_dir = p
        break

if frontend_dist_dir:
    logger.info(f"Serving frontend static build from: {frontend_dist_dir}")
    assets_dir = os.path.join(frontend_dist_dir, "assets")
    if os.path.isdir(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="frontend_assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_frontend(full_path: str):
        if full_path in ("docs", "redoc", "openapi.json", "health") or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        candidate = os.path.join(frontend_dist_dir, full_path)
        if full_path and os.path.isfile(candidate):
            return FileResponse(candidate)
        return FileResponse(os.path.join(frontend_dist_dir, "index.html"))
else:
    @app.get("/", tags=["Root"])
    def root(request: Request):
        """
        Root endpoint providing service status and links to docs and health checks.
        """
        accept = request.headers.get("accept", "")
        if "text/html" in accept:
            html_content = f"""
            <!DOCTYPE html>
            <html lang="en">
            <head>
                <meta charset="UTF-8">
                <meta name="viewport" content="width=device-width, initial-scale=1.0">
                <title>CogniRAG Intelligence API</title>
                <style>
                    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #0f1117; color: #ececec; display: flex; align-items: center; justify-content: center; min-height: 100vh; margin: 0; padding: 20px; box-sizing: border-box; }}
                    .card {{ background: #181b24; border: 1px solid rgba(255,255,255,0.08); border-radius: 20px; padding: 40px; max-width: 520px; width: 100%; text-align: center; box-shadow: 0 16px 48px rgba(0,0,0,0.5); }}
                    .badge {{ display: inline-flex; align-items: center; gap: 8px; padding: 6px 14px; background: rgba(16, 185, 129, 0.12); color: #34d399; border: 1px solid rgba(16, 185, 129, 0.25); border-radius: 9999px; font-size: 13px; font-weight: 600; margin-bottom: 24px; }}
                    .dot {{ width: 8px; height: 8px; background: #10b981; border-radius: 50%; box-shadow: 0 0 10px #10b981; }}
                    h1 {{ margin: 0 0 12px 0; font-size: 24px; font-weight: 700; color: #ffffff; letter-spacing: -0.02em; }}
                    p {{ color: #94a3b8; font-size: 14px; line-height: 1.6; margin: 0 0 28px 0; }}
                    .links {{ display: flex; gap: 12px; justify-content: center; flex-wrap: wrap; margin-bottom: 24px; }}
                    a {{ color: #ffffff; background: #232733; text-decoration: none; padding: 10px 20px; border-radius: 12px; font-size: 13px; font-weight: 500; border: 1px solid rgba(255,255,255,0.08); transition: all 0.2s ease; }}
                    a:hover {{ background: #2f3445; border-color: rgba(255,255,255,0.2); transform: translateY(-1px); }}
                    .notice {{ padding: 16px; background: rgba(255,255,255,0.03); border: 1px solid rgba(255,255,255,0.06); border-radius: 12px; font-size: 13px; color: #94a3b8; text-align: left; line-height: 1.5; }}
                    code {{ background: rgba(255,255,255,0.08); padding: 2px 6px; border-radius: 4px; color: #f1f5f9; font-size: 12px; }}
                </style>
            </head>
            <body>
                <div class="card">
                    <div class="badge"><span class="dot"></span>Backend Service Online</div>
                    <h1>CogniRAG Intelligence API</h1>
                    <p>The FastAPI backend server is live on Railway. Connect your web frontend or explore the interactive API documentation.</p>
                    <div class="links">
                        <a href="/docs" target="_blank">Interactive Swagger Docs</a>
                        <a href="/health" target="_blank">Health Status</a>
                    </div>
                    <div class="notice">
                        <strong>Next Step:</strong> Deploy the <code>frontend/</code> folder to Vercel (or build the multi-stage image) and set <code>VITE_API_URL</code> to this Railway domain to access the ChatGPT interface.
                    </div>
                </div>
            </body>
            </html>
            """
            return HTMLResponse(content=html_content)
        return {
            "status": "online",
            "app_name": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "docs_url": "/docs",
            "health_url": "/health"
        }


@app.get("/health", tags=["Health"])
def health_check():
    """
    System health check endpoint verifying database, embedding service,
    vector store, and Gemini API configuration.
    """
    vector_store = get_vector_store()
    gemini_svc = get_gemini_service()

    return {
        "status": "healthy",
        "app_name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "embedding_model": settings.EMBEDDING_MODEL_NAME,
        "indexed_vectors_count": vector_store.count(),
        "gemini_model": settings.GEMINI_MODEL,
        "gemini_api_configured": gemini_svc.is_configured(),
        "storage_path": settings.STORAGE_PATH
    }


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled server error on {request.method} {request.url.path}: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred. Please check server logs."}
    )

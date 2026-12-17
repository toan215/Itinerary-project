"""
LocalMate Da Nang V2 - Multi-Modal Contextual Agent API.

FastAPI application entry point with /chat endpoint for testing.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from google.genai.errors import APIError
from sqlalchemy import text

from app.api.router import router as api_router
from app.planner.router import router as planner_router
from app.users.router import router as users_router
from app.itineraries.router import router as itineraries_router
from app.auth.router import router as auth_router
from app.shared.db.session import engine
from app.core.config import settings

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler for startup/shutdown."""
    yield

    await engine.dispose()


app = FastAPI(
    title="LocalMate Da Nang V2",
    description="""
## Multi-Modal Contextual Agent (MMCA) API

Intelligent travel assistant for Da Nang with 3 MCP tools + Trip Planner:

### Tools Available:
1. **retrieve_context_text** - Semantic search in text descriptions (reviews, menus)
2. **retrieve_similar_visuals** - Image similarity search (find similar vibes)
3. **find_nearby_places** - Spatial search (find places near a location)

### Trip Planner:
- Create plans and add places
- Optimize route with TSP algorithm
- Reorder, replace, and manage places

### Examples:
- "Tìm quán cafe gần bãi biển Mỹ Khê"
- "Nhà hàng hải sản nào được review tốt?"
- "Quán nào có không gian xanh mát?" (with image_url)
""",
    version="0.3.0",
    lifespan=lifespan,
)

@app.exception_handler(APIError)
async def ai_provider_error(request: Request, exc: APIError) -> JSONResponse:
    """Gemini refused or failed: its message stays in the log, not in the response."""
    logger.error("AI provider error on %s: %s", request.url.path, exc)
    return JSONResponse(status_code=502, content={"detail": "The AI service is unavailable"})


# Added before CORS so it sits inside it: a crash response still carries CORS headers
# and the browser can read it instead of reporting a network failure.
@app.middleware("http")
async def unhandled_errors(request: Request, call_next):
    try:
        return await call_next(request)
    except Exception:
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})


# CORS middleware - only the web origins we list
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip().rstrip("/") for o in settings.cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API routers
app.include_router(api_router, prefix="/api/v1", tags=["Chat"])
app.include_router(planner_router, prefix="/api/v1", tags=["Trip Planner"])
app.include_router(users_router, prefix="/api/v1", tags=["Users"])
app.include_router(itineraries_router, prefix="/api/v1", tags=["Itineraries"])
app.include_router(auth_router, prefix="/api/v1", tags=["Authentication"])

# Upload router
from app.upload import router as upload_router
app.include_router(upload_router, prefix="/api/v1", tags=["Upload"])


@app.get("/health", tags=["System"])
async def health_check():
    """
    Health check endpoint.

    Returns status of the application and connected services.
    """
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        database = "connected"
    except Exception:
        database = "disconnected"
    return {
        "status": "healthy" if database == "connected" else "degraded",
        "version": "0.3.0",
        "services": {"database": database},
    }


@app.get("/", tags=["System"])
async def root():
    """Root endpoint with API info."""
    return {
        "name": "LocalMate Da Nang V2 - MMCA API",
        "version": "0.2.0",
        "docs": "/docs",
        "description": "Multi-Modal Contextual Agent for Da Nang Tourism",
    }

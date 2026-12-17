# LocalMate Da Nang API

Multi-Modal Contextual Agent (MMCA) API for Da Nang Tourism.

## Architecture

Based on **Model Context Protocol (MCP)** with 3 tools:
- **retrieve_context_text** - RAG Text search (pgvector)
- **retrieve_similar_visuals** - Photo search: Gemini describes the photo, then text search
- **find_nearby_places** - Spatial search (PostGIS)

## Quick Start

```bash
# Install dependencies
pip install -e ".[dev]"

# Copy env file
cp .env.example .env
# Edit .env with your credentials

# Run dev server
uvicorn app.main:app --reload --port 8000

# Open Swagger UI
open http://localhost:8000/docs
```

## Testing

Use the `/api/v1/chat` endpoint in Swagger to test:

```json
{
  "message": "Tìm quán cafe gần bãi biển Mỹ Khê"
}
```

## Tech Stack

- **Framework**: FastAPI
- **Database**: Supabase (PostgreSQL + PostGIS + pgvector)
- **LLM**: Gemini (`gemini-3.8-flash` by default), MegaLLM optional
- **Embeddings**: `gemini-embedding-2`, 768 dimensions
- **Data**: © OpenStreetMap contributors (ODbL)

Deployment: [DEPLOYMENT.md](DEPLOYMENT.md)

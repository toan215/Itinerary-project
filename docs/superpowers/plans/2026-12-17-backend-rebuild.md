# Backend Rebuild Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task (inline, no subagents).

**Goal:** Run the existing FastAPI backend on the user's own Supabase + Gemini + Render, with OpenStreetMap place data.

**Architecture:** Neo4j queries become PostGIS SQL behind the same function signatures. Image search describes the photo with Gemini and reuses text search. User identity comes only from a verified JWT.

**Tech Stack:** FastAPI, SQLAlchemy + asyncpg, Postgres (PostGIS, pgvector), google-genai, React 19 + Vite.

**Spec:** `docs/superpowers/specs/2026-12-17-backend-rebuild-design.md`

## Global Constraints

- Chat model `gemini-3.8-flash` (env `DEFAULT_GEMINI_MODEL`); embeddings `gemini-embedding-2`, 768 dimensions.
- No `torch`, `open_clip_torch` or `neo4j` dependency.
- RLS on every table, no grants to `anon` or `authenticated`.
- No secrets in git. No commits unless the user asks (overrides the skill's commit steps). Work on branch `backend-rebuild`.
- Leave existing Vietnamese strings unchanged.
- Leave the user's uncommitted edits in `Header.jsx` and `LoginPage.jsx` alone.

## Review Focus

1. Place without a rating: API returns `rating: null`, never `0`.
2. "cafe", "coffee", "cà phê" all find places stored as `Coffee shop`.
3. Expired or garbage token: 401, never silently treated as anonymous.
4. `image_url` outside the project's own storage is refused (server must not fetch arbitrary addresses).
5. Import interrupted or rate limited, then re-run: no duplicates, only missing embeddings are created.

---

### Task 1: Schema and OpenStreetMap import

**Files:** Create `backend/db/schema.sql`, `backend/app/places/__init__.py`, `backend/app/places/osm.py`, `backend/scripts/import_osm.py`, `backend/tests/conftest.py`, `backend/tests/test_osm.py`.

**Interfaces produced:**
- Tables `profiles` (with `email`), `itineraries`, `itinerary_stops` (`tags jsonb`), `places_metadata` (`lat`, `lng`, generated `coordinates`), `place_text_embeddings` (`content_type`, `content_hash`, unique `(place_id, content_type)`), all cascading; public storage bucket `image`. No vector index (about 2,300 rows: exact scan).
- `to_category(tags: dict) -> str | None`
- `normalize_category(category: str) -> str` (alias to the substring stored in the database)
- `element_to_place(element: dict) -> dict | None` (`place_id` = `osm_{type}_{id}`)
- `build_source_text(place: dict) -> str`, `content_hash(text: str) -> str`
- `needs_embedding(places: list[dict], existing_hashes: dict[str, str]) -> list[dict]`
- `OVERPASS_QUERY` with bbox `15.92,107.95,16.20,108.35`

- [ ] **Step 1:** Write `tests/test_osm.py`: cafe → `Coffee shop`; `cuisine=seafood` restaurant → `Seafood restaurant`; unnamed or coordinate-less element → `None`; way uses `center`; `normalize_category("cà phê") == "coffee"`; `needs_embedding` skips unchanged hashes. `conftest.py` sets dummy env vars before `app` is imported.
- [ ] **Step 2:** Run `pytest tests/test_osm.py -q`, expect import failure.
- [ ] **Step 3:** Implement `osm.py`, `schema.sql`, `import_osm.py` (`--dry-run`, `--skip-embeddings`, `--limit N`; batches of 50; exponential backoff on 429; safe to re-run).
- [ ] **Step 4:** `pytest tests/test_osm.py -q` passes; `python scripts/import_osm.py --dry-run` prints more than 2,000 places.

### Task 2: Replace Neo4j with PostGIS

**Files:** Modify `backend/app/mcp/tools/graph_tool.py`, `backend/app/main.py`, `backend/app/core/config.py`, `backend/app/api/router.py` (docstrings), `backend/pyproject.toml`; delete `backend/app/shared/integrations/neo4j_client.py`; create `backend/tests/test_places.py`.

**Interfaces:** Consumes `normalize_category`. Public signatures in `graph_tool.py` are unchanged; each opens its own `async_session_maker()` session. `rating` is `float | None`.

- [ ] **Step 1:** Tests with a fake session: null rating stays `None`; `category="cafe"` binds `coffee`; `get_location_coordinates` tries exact name, then Nominatim, then substring.
- [ ] **Step 2:** Run, expect failure.
- [ ] **Step 3:** Rewrite queries with `ST_DWithin` / `ST_Distance`; photos and reviews are empty lists. `/health` runs `SELECT 1` and reports `services.database`.
- [ ] **Step 4:** `pytest tests/test_places.py -q` passes; no `neo4j` left under `backend/app`.

### Task 3: Gemini models, image search by description, no torch

**Files:** Modify `embedding_client.py`, `visual_tool.py`, `config.py`, `main.py` (lifespan), `agent/mmca_agent.py`, `agent/react_agent.py`, `api/router.py`, `pyproject.toml`; delete `siglip_client.py`; create `tests/test_visual.py`.

**Interfaces produced:**
- `embedding_client.embed_text(str) -> list[float]`, `embed_texts(list[str]) -> list[list[float]]` (one vector per input; check the google-genai docs for how `gemini-embedding-2` batches)
- `is_allowed_image_url(url: str) -> bool` (only `{SUPABASE_URL}/storage/v1/object/public/`)
- `retrieve_similar_visuals(...)` keeps its signature and result type.

- [ ] **Step 1:** Tests: foreign, internal and look-alike-host URLs rejected, own storage URL accepted; image search passes the description to text search and maps the results.
- [ ] **Step 2:** Run, expect failure.
- [ ] **Step 3:** Implement. Agents default to provider `Google`; MegaLLM without a key returns 400.
- [ ] **Step 4:** `pytest tests/test_visual.py -q` passes; `python -c "import app.main"` works without torch installed.

### Task 4: Authentication (backend and frontend)

**Files:** Create `backend/app/auth/dependencies.py`, `backend/tests/test_auth.py`; modify `auth/controls.py`, `auth/router.py`, `itineraries/router.py`, `users/router.py`, `planner/router.py`, `api/router.py`, `upload/`, `main.py` (CORS from `CORS_ORIGINS`); frontend `utils/apiHelper.js`, `utils/constants.js`, `apis/*.js`, Google provider entry point, `.env.example`.

**Interfaces produced:**
- `get_current_user_id(...) -> str` (401), `get_optional_user_id(...) -> str | None`
- `verify_google_token(access_token: str) -> dict` (checks `aud == GOOGLE_CLIENT_ID`, verified email)

- [ ] **Step 1:** Tests: no token → 401 on itineraries, planner, users, upload, chat history; bad or expired token → 401 also on `/chat`; a `user_id` query parameter is ignored; Google token issued to another app → 401; anonymous chats with different `session_id` do not share history.
- [ ] **Step 2:** Run, expect failure.
- [ ] **Step 3:** Backend: identity from the token only; `/users/{id}` and chat history paths return 403 on mismatch; anonymous history keyed `anon:{session_id}`, none for `default`; remove the demo profile insert and `audit_log` insert; `json.dumps` tags in `update_stop`.
- [ ] **Step 4:** Frontend: per-request token interceptor, no `user_id` in URLs, random per-browser anonymous session id, no hard-coded model, `VITE_GOOGLE_CLIENT_ID`, remove `HARDCODED_TEST_USER` and the Hugging Face fallback, OpenStreetMap credit on maps.
- [ ] **Step 5:** `pytest tests/test_auth.py -q` passes; `npm run build` passes; lint count not above 53.

### Task 5: Packaging for Render

**Files:** Rewrite `backend/Dockerfile`, `backend/DEPLOYMENT.md`; create `render.yaml`; modify `backend/.env.example`, `README.md`.

- [ ] **Step 1:** Single slim image listening on `${PORT:-8000}`; `render.yaml` free web service with `rootDir: backend`, secrets `sync: false`; `.env.example` notes the Supabase **session pooler** connection string.
- [ ] **Step 2:** Run all new tests together and `import app.main` in a clean venv.

"""Settings the backend needs to run as a Vercel function."""

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
from fastapi.testclient import TestClient
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.main import app
from app.shared.db.session import engine_options

HOST = "postgresql+asyncpg://postgres.ref:pw@aws-0-ap-south-1.pooler.supabase.com"


def test_transaction_pooler_gets_no_cached_prepared_statements():
    options = engine_options(f"{HOST}:6543/postgres")

    assert options["poolclass"] is NullPool
    args = options["connect_args"]
    assert args["statement_cache_size"] == 0
    assert args["prepared_statement_cache_size"] == 0
    assert args["prepared_statement_name_func"]() != args["prepared_statement_name_func"]()


def test_session_pooler_keeps_the_normal_pool():
    assert engine_options(f"{HOST}:5432/postgres") == {"pool_pre_ping": True}


def test_image_larger_than_vercel_accepts_is_refused_with_a_reason():
    token = jwt.encode(
        {"user_id": "u1", "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
        settings.jwt_secret,
        algorithm="HS256",
    )
    response = TestClient(app).post(
        "/api/v1/upload/image",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("big.jpg", b"0" * (4 * 1024 * 1024 + 1), "image/jpeg")},
    )

    assert response.status_code == 400
    assert "4MB" in response.json()["detail"]


def test_every_api_path_is_routed_to_the_backend_service():
    """A path no rewrite sends to the backend would be answered by the frontend."""
    config = json.loads((Path(__file__).parents[2] / "vercel.json").read_text("utf-8"))

    def service_for(path):
        return next(
            rule["destination"]["service"]
            for rule in config["rewrites"]
            if re.fullmatch(rule["source"], path)
        )

    paths = [re.sub(r"\{[^}]+\}", "x", p) for p in app.openapi()["paths"] if p != "/"]

    assert paths
    assert [p for p in paths if service_for(p) != "backend"] == []
    assert service_for("/my-trips") == "frontend"

"""Test settings: dummy values so `app` can be imported without a real .env."""

import os

_DUMMY_ENV = {
    "SUPABASE_URL": "https://project.supabase.co",
    "SUPABASE_ANON_KEY": "test-anon",
    "SUPABASE_SERVICE_ROLE_KEY": "test.service.role",
    "DATABASE_URL": "postgresql+asyncpg://postgres:test@127.0.0.1:5/postgres",
    "GOOGLE_API_KEY": "test-google-key",
    "GOOGLE_CLIENT_ID": "our-client.apps.googleusercontent.com",
    "JWT_SECRET": "test-secret-test-secret-test-secret",
}

# Environment variables win over .env, so a developer's real keys are never used by tests
os.environ.update(_DUMMY_ENV)

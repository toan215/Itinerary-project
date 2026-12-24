"""Daily limits on AI answers, so the free model tiers last the whole day.

The counter lives in the database: a serverless instance remembers nothing.
"""

import hashlib
import hmac
import logging
from contextvars import ContextVar

from fastapi import Request
from google.genai.errors import ClientError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings

logger = logging.getLogger(__name__)

TOTAL = "total"
MESSAGE = "Đã hết lượt hỏi AI hôm nay, bạn thử lại vào ngày mai nhé."

_blocked: ContextVar[bool] = ContextVar("ai_blocked", default=False)

# Takes one use unless the limit is reached; the row lock makes simultaneous questions queue
_TAKE = text("""
    insert into public.ai_usage (day, subject, used)
    values ((now() at time zone 'Asia/Ho_Chi_Minh')::date, :subject, 1)
    on conflict (day, subject) do update set used = ai_usage.used + 1 where ai_usage.used < :limit
    returning used
""")


class AIQuotaExhausted(ClientError):
    """Raised instead of calling a model. An APIError, so the agents' place list takes over."""

    def __init__(self):
        super().__init__(429, {"error": {"code": 429, "message": "daily AI quota used up", "status": "QUOTA"}})


def block_ai() -> None:
    """No model is called for the rest of this request."""
    _blocked.set(True)


def ai_blocked() -> bool:
    return _blocked.get()


def subject_of(user_id: str | None, request: Request) -> str:
    """The account, or for a guest a hash of the address (the address itself is not stored)."""
    if user_id:
        return f"user:{user_id}"
    # Vercel sets these itself, so a caller cannot pick another address
    address = (
        request.headers.get("x-real-ip")
        or request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        or (request.client.host if request.client else "")
    )
    digest = hmac.new(settings.jwt_secret.encode(), address.encode(), hashlib.sha256)
    return f"ip:{digest.hexdigest()[:32]}"


async def consume(db: AsyncSession, subject: str) -> bool:
    """Count one AI answer for `subject` and the app; False when either has none left."""
    try:
        for name, limit in ((subject, settings.ai_daily_limit_per_user), (TOTAL, settings.ai_daily_limit_total)):
            taken = limit > 0 and (await db.execute(_TAKE, {"subject": name, "limit": limit})).first()
            if not taken:
                await db.rollback()
                return False
        await db.commit()
    except Exception:
        # A broken counter must not take the chat down with it
        logger.exception("AI quota could not be checked; allowing the request")
        if db is not None:
            await db.rollback()
    return True

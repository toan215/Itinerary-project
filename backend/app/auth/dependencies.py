"""Who is calling: decided only by the token we signed, never by anything else in the request."""

import jwt
from fastapi import Depends, Header, HTTPException

from app.core.config import settings

JWT_ALGORITHM = "HS256"


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status_code=401, detail=detail, headers={"WWW-Authenticate": "Bearer"})


def get_optional_user_id(authorization: str | None = Header(None)) -> str | None:
    """The signed-in user, or None when no token was sent. A bad token is an error, not a guest."""
    if authorization is None:
        return None

    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise _unauthorized("Invalid authorization header")

    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["exp", "user_id"]},
        )
    except jwt.InvalidTokenError:
        raise _unauthorized("Invalid or expired token") from None

    return str(payload["user_id"])


def get_current_user_id(user_id: str | None = Depends(get_optional_user_id)) -> str:
    """The signed-in user. Refuses guests."""
    if user_id is None:
        raise _unauthorized("Sign in required")
    return user_id

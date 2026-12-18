"""Chat history manager for per-user conversation storage."""

import json
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass
class ChatMessage:
    """Single chat message."""

    role: str  # "user" or "assistant"
    content: str
    timestamp: datetime = field(default_factory=datetime.now)


class ChatHistoryManager:
    """
    Manages chat history per user with multiple sessions, stored in chat_sessions.

    Each user can have up to max_sessions active sessions.
    Oldest sessions are removed when limit is exceeded.
    """

    def __init__(self, max_sessions_per_user: int = 3, max_messages_per_session: int = 20):
        """
        Initialize the chat history manager.

        Args:
            max_sessions_per_user: Maximum sessions to keep per user (default 3)
            max_messages_per_session: Maximum messages per session (default 20)
        """
        self.max_sessions = max_sessions_per_user
        self.max_messages = max_messages_per_session

    async def add_message(
        self,
        db: AsyncSession,
        user_id: str,
        role: str,
        content: str,
        session_id: str | None = None,
    ) -> None:
        """
        Add a message to user's session.

        Args:
            db: Database session
            user_id: User identifier
            role: "user" or "assistant"
            content: Message content
            session_id: Optional session ID (uses "default" if not provided)
        """
        message = {"role": role, "content": content, "timestamp": datetime.now().isoformat()}
        # One statement appends and trims, so messages sent at the same time are not lost
        await db.execute(
            text("""
                INSERT INTO public.chat_sessions (user_id, session_id, messages)
                VALUES (:user_id, :session_id, CAST(:messages AS jsonb))
                ON CONFLICT (user_id, session_id) DO UPDATE SET messages = (
                    SELECT jsonb_agg(m ORDER BY n)
                    FROM jsonb_array_elements(chat_sessions.messages || excluded.messages)
                        WITH ORDINALITY AS t(m, n)
                    WHERE n > jsonb_array_length(chat_sessions.messages || excluded.messages) - :keep
                )
            """),
            {
                "user_id": user_id,
                "session_id": session_id or "default",
                "messages": json.dumps([message]),
                "keep": self.max_messages,
            },
        )
        # Enforce max sessions limit
        await db.execute(
            text("""
                DELETE FROM public.chat_sessions
                WHERE user_id = :user_id AND session_id NOT IN (
                    SELECT session_id FROM public.chat_sessions
                    WHERE user_id = :user_id ORDER BY created_at DESC LIMIT :keep
                )
            """),
            {"user_id": user_id, "keep": self.max_sessions},
        )
        await db.commit()

    async def get_history(
        self,
        db: AsyncSession,
        user_id: str,
        session_id: str | None = None,
        max_messages: int = 10,
    ) -> str:
        """Get formatted chat history for prompt."""
        messages = await self.get_messages(db, user_id, session_id)
        return "\n".join(
            f"{'User' if m.role == 'user' else 'Assistant'}: {m.content}"
            for m in messages[-max_messages:]
        )

    async def get_messages(
        self,
        db: AsyncSession,
        user_id: str,
        session_id: str | None = None,
    ) -> list[ChatMessage]:
        """Get all messages for a session."""
        data = await db.scalar(
            text("""
                SELECT messages::text FROM public.chat_sessions
                WHERE user_id = :user_id AND session_id = :session_id
            """),
            {"user_id": user_id, "session_id": session_id or "default"},
        )
        return [
            ChatMessage(m["role"], m["content"], datetime.fromisoformat(m["timestamp"]))
            for m in json.loads(data or "[]")
        ]

    async def clear_session(self, db: AsyncSession, user_id: str, session_id: str | None = None) -> None:
        """Clear a specific session."""
        await db.execute(
            text("DELETE FROM public.chat_sessions WHERE user_id = :user_id AND session_id = :session_id"),
            {"user_id": user_id, "session_id": session_id or "default"},
        )
        await db.commit()

    async def clear_all_sessions(self, db: AsyncSession, user_id: str) -> None:
        """Clear all sessions for a user."""
        await db.execute(text("DELETE FROM public.chat_sessions WHERE user_id = :user_id"), {"user_id": user_id})
        await db.commit()

    async def get_session_ids(self, db: AsyncSession, user_id: str) -> list[str]:
        """Get all session IDs for a user."""
        rows = await db.scalars(
            text("SELECT session_id FROM public.chat_sessions WHERE user_id = :user_id ORDER BY created_at"),
            {"user_id": user_id},
        )
        return list(rows)


# Global chat history manager instance
chat_history = ChatHistoryManager(max_sessions_per_user=3, max_messages_per_session=20)

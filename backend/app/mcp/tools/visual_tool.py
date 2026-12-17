"""Visual search: Gemini describes the photo, then we search place text with that description.

No photos of places are needed, and no image model runs on this server.
"""

from dataclasses import dataclass
from urllib.parse import unquote, urlsplit

import httpx
from google import genai
from google.genai import types
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.mcp.tools.text_tool import retrieve_context_text

client = genai.Client(api_key=settings.google_api_key)

MAX_IMAGE_BYTES = 10 * 1024 * 1024
PUBLIC_PATH = "/storage/v1/object/public/"
DESCRIBE_PROMPT = (
    "Describe the kind of place in this photo as a short search query in Vietnamese: "
    "type of venue, setting, view and style. Reply with the query only, on one line."
)


@dataclass
class ImageSearchResult:
    """Result from visual similarity search."""

    place_id: str
    name: str
    category: str
    rating: float | None
    similarity: float
    matched_images: int = 1
    image_url: str = ""


def is_allowed_image_url(url: str) -> bool:
    """Only photos in our own public storage, so callers cannot make the server fetch anything else."""
    parsed = urlsplit(url)
    path = unquote(parsed.path)
    return (
        parsed.scheme == "https"
        and parsed.netloc == urlsplit(settings.supabase_url).netloc
        and path.startswith(PUBLIC_PATH)
        and ".." not in path
    )


def image_mime_type(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    return None


async def fetch_image(url: str) -> bytes | None:
    """Download from an address that already passed is_allowed_image_url. Redirects are not followed."""
    async with httpx.AsyncClient(timeout=20.0) as http_client:
        async with http_client.stream("GET", url) as response:
            if response.status_code != 200:
                return None
            data = bytearray()
            async for chunk in response.aiter_bytes():
                data.extend(chunk)
                if len(data) > MAX_IMAGE_BYTES:
                    return None
    return bytes(data)


async def describe_image(image_bytes: bytes, mime_type: str) -> str:
    response = await client.aio.models.generate_content(
        model=settings.default_gemini_model,
        contents=[types.Part.from_bytes(data=image_bytes, mime_type=mime_type), DESCRIBE_PROMPT],
    )
    return (response.text or "").strip()


# Tool definition for agent
TOOL_DEFINITION = {
    "name": "retrieve_similar_visuals",
    "description": """Tìm địa điểm có hình ảnh tương tự.

Dùng khi:
- Người dùng gửi ảnh và muốn tìm nơi tương tự
- Mô tả về không gian, decor, view
- "Tìm quán có view như này", "Nơi nào có không gian giống ảnh này"
""",
    "parameters": {
        "image_url": "URL của ảnh cần tìm kiếm tương tự",
        "limit": "Số kết quả tối đa (mặc định 10)",
    },
}


async def retrieve_similar_visuals(
    db: AsyncSession,
    image_url: str | None = None,
    image_bytes: bytes | None = None,
    limit: int = 10,
    threshold: float = 0.2,
) -> list[ImageSearchResult]:
    """
    Find places matching a photo.

    Args:
        db: Database session
        image_url: URL of the query image, in our own storage
        image_bytes: Raw image bytes (alternative to URL)
        limit: Maximum results
        threshold: Minimum similarity threshold

    Returns:
        List of places with similarity scores
    """
    if not image_bytes and image_url and is_allowed_image_url(image_url):
        image_bytes = await fetch_image(image_url)
    if not image_bytes:
        return []

    mime_type = image_mime_type(image_bytes)
    if not mime_type:
        return []

    description = await describe_image(image_bytes, mime_type)
    if not description:
        return []

    matches = await retrieve_context_text(db, description, limit=limit, threshold=threshold)

    return [
        ImageSearchResult(
            place_id=m.place_id,
            name=m.name,
            category=m.category,
            rating=m.rating,
            similarity=m.similarity,
        )
        for m in matches
    ]


async def search_by_image_url(
    db: AsyncSession,
    image_url: str,
    limit: int = 10,
) -> list[ImageSearchResult]:
    """Search places by image URL."""
    return await retrieve_similar_visuals(db=db, image_url=image_url, limit=limit)


async def search_by_image_bytes(
    db: AsyncSession,
    image_bytes: bytes,
    limit: int = 10,
) -> list[ImageSearchResult]:
    """Search places by uploading image bytes."""
    return await retrieve_similar_visuals(db=db, image_bytes=image_bytes, limit=limit)

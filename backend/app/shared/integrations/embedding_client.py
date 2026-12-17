"""Text embeddings with Gemini (768 dimensions)."""

from google import genai
from google.genai import types

from app.core.config import settings

# Initialize Google GenAI client
client = genai.Client(api_key=settings.google_api_key)


class EmbeddingClient:
    """Client for generating text embeddings."""

    def __init__(self):
        """Initialize embedding client."""
        self.text_model = settings.embedding_model
        self.dimensions = settings.embedding_dimensions

    async def embed_text(self, text: str) -> list[float]:
        """
        Embed a search query.

        Args:
            text: What the user is looking for

        Returns:
            768-dimensional embedding vector
        """
        # The model is told the task in the prompt; documents use "title: … | text: …"
        [embedding] = await self.embed_texts([f"task: search result | query: {text}"])
        return embedding

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """
        Embed several texts, one vector each.

        Args:
            texts: Texts to embed, already formatted for their task

        Returns:
            List of embedding vectors in the same order
        """
        # Each text needs its own Content, otherwise the model returns one merged vector
        response = await client.aio.models.embed_content(
            model=self.text_model,
            contents=[types.Content(parts=[types.Part.from_text(text=t)]) for t in texts],
            config=types.EmbedContentConfig(output_dimensionality=self.dimensions),
        )
        return [embedding.values for embedding in response.embeddings]


# Global embedding client instance
embedding_client = EmbeddingClient()

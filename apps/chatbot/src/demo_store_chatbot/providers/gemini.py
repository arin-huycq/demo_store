from google import genai
from google.genai import errors, types

from ..config import Settings
from ..general.errors import ProviderError
from ..prompt.builder import Prompt
from .base import Embedding, Generation, Overloaded


class GeminiProvider:
    name = "gemini"

    def __init__(self, settings: Settings):
        self.chat_model = settings.chat_model
        self.embedding_model = settings.embedding_model
        self.dimension = settings.dimension
        self.client = genai.Client(
            api_key=settings.gemini_key.get_secret_value(),
            http_options=types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1)),
        )

    async def generate(self, request: Prompt) -> Generation:
        system, user = request.render()
        try:
            reply = await self.client.aio.models.generate_content(
                model=self.chat_model,
                contents=user,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    max_output_tokens=1024,
                    temperature=0.2,
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
                ),
            )
        except errors.APIError as exc:
            if exc.code == 429:
                raise Overloaded from None
            raise ProviderError from None
        usage = reply.usage_metadata
        return Generation(
            reply.text or "",
            self.name,
            reply.model_version or self.chat_model,
            usage.prompt_token_count if usage else None,
            usage.candidates_token_count if usage else None,
            usage.total_token_count if usage else None,
        )

    async def embed(self, text: str) -> Embedding:
        try:
            reply = await self.client.aio.models.embed_content(
                model=self.embedding_model,
                contents=text,
                config=types.EmbedContentConfig(output_dimensionality=self.dimension),
            )
        except errors.APIError as exc:
            if exc.code == 429:
                raise Overloaded from None
            raise ProviderError from None
        if not reply.embeddings or len(reply.embeddings) != 1:
            raise ValueError("Invalid embedding count")
        return Embedding(tuple(reply.embeddings[0].values or ()), self.name, self.embedding_model)

    async def close(self) -> None:
        await self.client.aio.aclose()
        self.client.close()

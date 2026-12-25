"""Giả lập đúng hai endpoint cần dùng. MockTransport không mở kết nối mạng."""

import asyncio
import json
from collections import Counter

import httpx

from ..prompt.builder import Prompt
from ..shared.text_normalizer import contains, normalize
from .base import Embedding, Generation


def fixture_vector(text: str) -> tuple[float, ...]:
    # Trục cuối chỉ dùng cho truy vấn ngoài phạm vi, không nạp làm tài liệu.
    query = normalize(text)
    topics = (("bao hanh",), ("lan son", "thi cong", "pha son"), ("doi tra",))
    index = next((i for i, terms in enumerate(topics) if contains(query, terms)), len(topics))
    return tuple(1.0 if i == index else 0.0 for i in range(1536))


class OllamaMock:
    name = "ollama_mock"
    chat_model = "paint-mock"
    embedding_model = "paint-fixture-v1"

    def __init__(self, delay: float = 0):
        self.delay = delay
        self.calls = Counter()
        self.client = httpx.AsyncClient(
            base_url="http://ollama.invalid",
            transport=httpx.MockTransport(self._respond),
            trust_env=False,
            timeout=None,
        )

    async def _respond(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.calls[path] += 1
        payload = json.loads(request.content)
        if request.method == "POST" and path == "/api/embed":
            return httpx.Response(
                200,
                json={
                    "model": self.embedding_model,
                    "embeddings": [fixture_vector(payload["input"])],
                },
            )
        if request.method != "POST" or path != "/api/chat" or payload["stream"]:
            return httpx.Response(400)
        if self.delay:
            await asyncio.sleep(self.delay)
        data = json.loads(payload["messages"][-1]["content"])
        answers = {
            "PAID": "Đơn đã thanh toán. Chưa có thông tin vận chuyển.",
            "PROCESSING": "Đơn đang được xử lý.",
            "PENDING": "Đơn đang chờ xử lý.",
        }
        if data["context"]:
            fact = data["context"][0]
            answer = answers.get(fact, fact)
        elif "son lot" in normalize(data["question"]):
            answer = "Sơn lót tạo lớp nền để lớp sơn phủ bám tốt hơn."
        else:
            answer = "Đây là câu trả lời mô phỏng của trợ lý cửa hàng sơn."
        return httpx.Response(
            200,
            json={
                "model": self.chat_model,
                "message": {"role": "assistant", "content": answer},
                "done": True,
                "prompt_eval_count": 0,
                "eval_count": 0,
            },
        )

    async def embed(self, text: str) -> Embedding:
        response = await self.client.post(
            "/api/embed", json={"model": self.embedding_model, "input": text}
        )
        data = response.raise_for_status().json()
        return Embedding(tuple(data["embeddings"][0]), self.name, data["model"])

    async def generate(self, request: Prompt) -> Generation:
        system, user = request.render()
        response = await self.client.post(
            "/api/chat",
            json={
                "model": self.chat_model,
                "stream": False,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            },
        )
        data = response.raise_for_status().json()
        return Generation(
            data["message"]["content"],
            self.name,
            data["model"],
            data.get("prompt_eval_count"),
            data.get("eval_count"),
        )

    async def close(self) -> None:
        await self.client.aclose()

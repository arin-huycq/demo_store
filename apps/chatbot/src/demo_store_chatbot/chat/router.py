import logging

from ..business.classifier import Intent, classify
from ..cache.policy import reusable, safe_answer
from ..providers.base import StorageUnavailable
from ..shared.text_normalizer import normalize
from .models import ChatRequest, RouteDecision, Source

logger = logging.getLogger(__name__)


class AiRouter:
    def __init__(self, faq, store, business, retriever, settings):
        self.faq = faq
        self.store = store
        self.business = business
        self.retriever = retriever
        self.settings = settings

    async def route(self, request: ChatRequest, usage) -> RouteDecision:
        """Chọn nguồn và trả câu trả lời có sẵn hoặc ngữ cảnh cho ChatService.

        Tách câu nghiệp vụ và dữ liệu riêng tư trước khi tra cứu nguồn công khai.
        Với câu công khai, dừng ở kết quả phù hợp đầu tiên theo thứ tự FAQ,
        CACHE, RAG. Nếu không có kết quả, chọn GENERAL.
        """
        intent = classify(request)
        # Câu riêng tư không đủ điều kiện dùng FAQ/cache công khai.
        if intent != Intent.PUBLIC:
            return await self.business.decide(request, intent)
        question = normalize(request.question)
        answer = await self.faq.match(request.assistant_code, question)
        if answer:
            return RouteDecision(Source.FAQ, answer)
        if reusable(request):
            try:
                cached = await self.store.cached(
                    request.assistant_code, question, self.settings.version
                )
                if cached and safe_answer(cached):
                    return RouteDecision(Source.CACHE, cached)
            except StorageUnavailable:
                logger.warning("code=CACHE_READ_FAILED")
        chunks = await self.retriever.retrieve(request, usage)
        if chunks:
            return RouteDecision(
                Source.RAG,
                context=tuple(c.content[:1800] for c in chunks),
                chunk_ids=tuple(c.id for c in chunks),
            )
        return RouteDecision(Source.GENERAL)

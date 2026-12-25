import asyncio
import logging

from ..business.classifier import filter_history
from ..business.service import BusinessService, FakeBusinessContextProvider
from ..cache.policy import reusable, safe_answer
from ..config import Settings
from ..faq.matcher import FaqMatcher
from ..general.errors import EmptyReplyError
from ..prompt.builder import build_prompt
from ..providers.base import ModelProvider, StorageUnavailable
from ..rag.retriever import HybridRetriever
from ..shared.text_normalizer import normalize
from ..usage.recorder import UsageRecorder
from .models import ChatReply, ChatRequest, Source
from .router import AiRouter

logger = logging.getLogger(__name__)


class ChatService:
    """Điều phối các lượt hỏi đáp FULL của một server gRPC.

    main() tạo service một lần, truyền vào store, provider và cấu hình đã đọc.
    Các RPC dùng chung router, dữ liệu FAQ và giới hạn gọi model. Dữ liệu riêng
    của từng lượt nằm trong các biến cục bộ của answer().
    """

    def __init__(self, store, provider: ModelProvider, settings: Settings, context=None):
        self.settings = settings
        self.store = store
        self.provider = provider
        self.faq = FaqMatcher(store, settings.faq_refresh_s)
        self.router = AiRouter(
            self.faq,
            store,
            BusinessService(context or FakeBusinessContextProvider()),
            HybridRetriever(store, settings),
            settings,
        )
        self.limits = {
            "GENERATION": (
                asyncio.Semaphore(settings.generation_limit),
                settings.generation_timeout_s,
                provider.chat_model,
            ),
            "EMBEDDING": (
                asyncio.Semaphore(settings.embedding_limit),
                settings.embedding_timeout_s,
                provider.embedding_model,
            ),
        }

    async def answer(self, request: ChatRequest) -> ChatReply:
        """Trả lời một lượt chat và ghi nhận các thao tác model của riêng lượt đó.

        Router chọn nguồn và có thể trả sẵn câu trả lời. Nếu chỉ có ngữ cảnh
        hoặc cần trả lời GENERAL, service gọi model để sinh nội dung. ChatReply
        giữ nguồn đã chọn, nội dung, các lần gọi model và ID đoạn tài liệu đã dùng.
        """
        request = filter_history(request)
        # Router có thể gọi embedding trước khi quyết định chọn RAG hay GENERAL.
        # Tạo recorder từ đây để ghi cả lần tìm tài liệu không có kết quả phù hợp.
        usage = UsageRecorder(request, self.store, self.provider, self.settings, self.limits)
        decision = await self.router.route(request, usage)

        # FAQ, CACHE và một số trường hợp BUSINESS đã có câu trả lời trực tiếp.
        content = decision.answer
        if content is None:
            content = await usage.generate(build_prompt(request, decision))
        if not content.strip():
            raise EmptyReplyError

        # Chỉ lưu câu GENERAL đủ điều kiện dùng chung. Khi đọc trúng CACHE,
        # router đã tăng hits. Ghi lại ở đây sẽ đặt lại hits và kéo dài hạn dùng.
        if decision.source == Source.GENERAL and reusable(request) and safe_answer(content):
            try:
                await self.store.cache(
                    request.assistant_code,
                    normalize(request.question),
                    self.settings.version,
                    content,
                    self.settings.cache_ttl_s,
                )
            except StorageUnavailable:
                # Vẫn trả nội dung đã sinh nếu riêng bước ghi cache thất bại.
                logger.warning("code=CACHE_WRITE_FAILED")
        return ChatReply(decision.source, content.strip(), tuple(usage.items), decision.chunk_ids)

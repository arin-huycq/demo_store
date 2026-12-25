import asyncio
import logging
import math
from time import perf_counter

import httpx

from ..chat.models import ModelUsage
from ..general.errors import EmptyReplyError, ProviderError
from ..providers.base import Embedding, Overloaded, StorageUnavailable

logger = logging.getLogger(__name__)


class UsageRecorder:
    """Mỗi RPC có sổ riêng. Hai giới hạn provider được chia sẻ giữa các RPC."""

    def __init__(self, request, store, provider, settings, limits):
        self.request = request
        self.store = store
        self.provider = provider
        self.settings = settings
        self.limits = limits
        self.items: list[ModelUsage] = []

    async def embed(self, text):
        result = await self._call("EMBEDDING", lambda: self.provider.embed(text))
        return result.vector

    async def generate(self, prompt):
        result = await self._call("GENERATION", lambda: self.provider.generate(prompt))
        return result.content.strip()

    async def _call(self, operation, invoke):
        """Ghi trạng thái trước và sau mỗi lần gọi embedding hoặc sinh câu trả lời.

        Mỗi loại thao tác có semaphore riêng. Một lượt giữ suất từ lúc ghi
        PENDING đến khi cập nhật kết quả, nhưng chỉ mượn kết nối DB khi ghi.
        """
        semaphore, timeout, model = self.limits[operation]
        # Khi hết suất, controller chuyển Overloaded thành gRPC RESOURCE_EXHAUSTED.
        if semaphore.locked():
            raise Overloaded
        async with semaphore:
            key = (self.request.request_id, self.request.attempt, len(self.items) + 1)
            # Giao dịch này kết thúc trước khi gọi provider. Khóa trùng không phát lại.
            await self.store.begin_usage(key, operation, self.provider.name, model)
            start = perf_counter()
            status, usage = "UNKNOWN", None
            try:
                async with asyncio.timeout(timeout):
                    result = await invoke()
                elapsed = int((perf_counter() - start) * 1000)
                usage = ModelUsage(
                    operation,
                    result.provider,
                    result.model,
                    elapsed,
                    result.prompt_tokens,
                    result.completion_tokens,
                    result.total_tokens,
                )
                status = "FAILED"
                if isinstance(result, Embedding):
                    if (
                        len(result.vector) != self.settings.dimension
                        or result.model != model
                        or not all(map(math.isfinite, result.vector))
                        or not any(result.vector)
                    ):
                        raise ValueError("Invalid embedding")
                elif not result.content.strip():
                    raise EmptyReplyError
                status = "SUCCESS"
                self.items.append(usage)
                return result
            except asyncio.CancelledError:
                status = "CANCELLED"
                raise
            except (ProviderError, Overloaded):
                status = "FAILED"
                raise
            except httpx.TransportError:
                raise ProviderError from None
            finally:
                try:
                    # Đã gửi model nên không gọi lại khi chỉ thiếu cập nhật đối soát.
                    # Khi hủy, giới hạn phần dọn dẹp trong thời gian dự phòng.
                    async with asyncio.timeout(0.1 if status == "CANCELLED" else None):
                        await self.store.finish_usage(
                            key, status, usage, int((perf_counter() - start) * 1000)
                        )
                except (StorageUnavailable, TimeoutError):
                    logger.error("code=USAGE_PENDING request_id=%s attempt=%d index=%d", *key)

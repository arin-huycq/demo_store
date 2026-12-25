import asyncio
import logging
from time import monotonic

from ..providers.base import StorageUnavailable
from ..shared.text_normalizer import contains, normalize

logger = logging.getLogger(__name__)


class FaqMatcher:
    def __init__(self, store, refresh_s: int):
        self.store = store
        self.refresh_s = refresh_s
        self._loaded = None
        self._rules = {}
        self._lock = asyncio.Lock()

    async def refresh(self) -> None:
        """Nạp lại toàn bộ quy tắc FAQ khi dữ liệu trong RAM hết hạn."""
        async with self._lock:
            # Nhiều RPC có thể cùng thấy dữ liệu cũ. Kiểm tra lại sau khi lấy
            # khóa để dùng ngay dữ liệu mà RPC đi trước vừa nạp thành công.
            if self._loaded is not None and monotonic() - self._loaded < self.refresh_s:
                return
            rules = {}
            for row in await self.store.faqs():
                for pattern in row["patterns"].split("|"):
                    phrase = normalize(pattern)
                    if phrase:
                        rules.setdefault(row["assistant"], []).append(
                            (
                                -len(phrase.split()),
                                -row["priority"],
                                row["id"],
                                phrase,
                                row["answer"],
                            )
                        )
            self._rules = {key: sorted(value) for key, value in rules.items()}
            self._loaded = monotonic()

    async def match(self, assistant: str, text: str) -> str | None:
        if self._loaded is None or monotonic() - self._loaded >= self.refresh_s:
            try:
                await self.refresh()
            except StorageUnavailable:
                if self._loaded is None or monotonic() - self._loaded >= 2 * self.refresh_s:
                    raise
                logger.warning("code=FAQ_REFRESH_FAILED")
        rules = self._rules.get(assistant, ())
        for *_, phrase, answer in rules:
            if text == phrase:
                return answer
        for *_, phrase, answer in rules:
            if contains(text, (phrase,)):
                return answer
        return None

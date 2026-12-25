from dataclasses import dataclass

from ..chat.models import ChatRequest
from ..shared.text_normalizer import contains, normalize


@dataclass(frozen=True)
class Chunk:
    id: int
    content: str
    score: float


def group_for(text: str) -> str:
    if contains(text, ("bao hanh", "doi tra", "tra hang", "chinh sach", "hoan tien")):
        return "POLICY"
    if contains(text, ("huong dan", "thi cong", "cach", "pha son", "su dung", "lan son")):
        return "USER_GUIDE"
    if contains(text, ("faq", "thuong gap")):
        return "FAQ"
    return "COMMON"


def resolve_group(request: ChatRequest) -> str:
    text = normalize(request.question)
    group = group_for(text)
    if group == "COMMON" and (
        len(text) <= 18 or contains(text, ("cai do", "vay thi", "truong hop nay"))
    ):
        for item in reversed(request.history[-6:]):
            previous = group_for(normalize(item.content))
            if previous != "COMMON":
                return previous
    return group


def rank(vector: list[Chunk], keyword: list[Chunk], settings) -> list[Chunk]:
    """Lọc theo điểm thực trước khi dùng Weighted RRF để xếp thứ hạng."""
    scores = {}
    chunks = {}
    for rows, threshold, weight in (
        (vector, settings.min_cosine, 0.7),
        (keyword, settings.min_text, 0.3),
    ):
        for position, row in enumerate(rows, start=1):
            if row.score < threshold or not row.content.strip():
                continue
            chunks[row.id] = row
            scores[row.id] = scores.get(row.id, 0) + weight / (60 + position)
    order = sorted(scores, key=lambda key: (-scores[key], key))
    return [chunks[key] for key in order[: settings.top_k]]


class HybridRetriever:
    def __init__(self, store, settings):
        self.store = store
        self.settings = settings

    async def retrieve(self, request: ChatRequest, usage) -> list[Chunk]:
        group = resolve_group(request)
        scope = (request.assistant_code, group, self.settings.space)
        if not await self.store.has_documents(*scope):
            return []
        vector = await usage.embed(request.question)
        candidates = await self.store.search(
            *scope, vector, normalize(request.question), self.settings.candidates
        )
        return rank(*candidates, self.settings)

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from ..chat.models import ChatRequest, RouteDecision, Source
from .classifier import Intent

SAFE_REPLY = (
    "Mình chưa thể xác nhận thông tin này. Bạn hãy kiểm tra trong tài khoản hoặc liên hệ cửa hàng."
)


class BusinessContextProvider(Protocol):
    async def order_status(self, request: ChatRequest) -> str | None: ...


@dataclass(frozen=True)
class TestOrder:
    owner: str
    status: str


class FakeBusinessContextProvider:
    """Chỉ cho fixture local. Mốc 2 thay bằng RPC xác minh lượt và chủ đơn tại Spring."""

    def __init__(self) -> None:
        self.turns: dict[tuple[UUID, int, UUID], tuple[str, str]] = {}
        self.orders = {
            "ORDER-001": TestOrder("A", "PAID"),
            "ORDER-002": TestOrder("A", "PENDING"),
            "ORDER-003": TestOrder("B", "PROCESSING"),
        }

    async def order_status(self, request: ChatRequest) -> str | None:
        fixture = self.turns.get((request.request_id, request.attempt, request.conversation_id))
        if fixture is None:
            return None
        actor, order_id = fixture
        order = self.orders.get(order_id)
        if not order or order.owner != actor:
            return None
        return order.status


class BusinessService:
    def __init__(self, context: BusinessContextProvider):
        self.context = context

    async def decide(self, request: ChatRequest, intent: Intent) -> RouteDecision:
        if intent == Intent.LIVE_PRODUCT:
            return RouteDecision(
                Source.BUSINESS, "Vui lòng liên hệ shop để kiểm tra giá và tồn kho theo mã sơn."
            )
        if intent == Intent.ORDER:
            status = await self.context.order_status(request)
            if status in {"PENDING", "PROCESSING", "PAID"}:
                return RouteDecision(Source.BUSINESS, context=(status,))
        return RouteDecision(Source.BUSINESS, SAFE_REPLY)

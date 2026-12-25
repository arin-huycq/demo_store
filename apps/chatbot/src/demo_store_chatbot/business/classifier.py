import re
from dataclasses import replace
from enum import StrEnum

from ..chat.models import ChatRequest
from ..shared.text_normalizer import contains, normalize


class Intent(StrEnum):
    PUBLIC = "PUBLIC"
    ORDER = "ORDER"
    PRIVATE = "PRIVATE"
    LIVE_PRODUCT = "LIVE_PRODUCT"


def classify_text(raw: str) -> Intent:
    q = normalize(raw)
    if contains(
        q,
        (
            "don hang cua toi",
            "don cua",
            "don nay",
            "ma don",
            "don vua",
            "trang thai don",
            "don toi",
            "don do",
            "don da",
            "tra cuu don",
            "kiem tra don",
            "don minh",
            "don cua minh",
            "thanh toan chua",
        ),
    ):
        return Intent.ORDER
    if re.search(r"\b(?:order|don|dh)\s*\d+", q) or (
        contains(q, ("don hang", "don", "order", "van don"))
        and not contains(q, ("chinh sach", "huong dan", "lam sao de xem", "cach xem"))
    ):
        return Intent.ORDER
    if (
        "@" in raw
        or re.search(r"(?:\d[\s().+-]*){7,}", raw)
        or contains(
            q,
            (
                "tai khoan",
                "mat khau",
                "sdt",
                "so dien thoai",
                "dia chi cua",
                "cua toi",
                "cua minh",
                "email",
                "thong tin ca nhan",
                "otp",
                "the ngan hang",
            ),
        )
    ):
        return Intent.PRIVATE
    if contains(q, ("con hang", "ton kho", "bao nhieu tien", "gia ban", "bao gia", "gia")):
        return Intent.LIVE_PRODUCT
    return Intent.PUBLIC


def classify(request: ChatRequest) -> Intent:
    intent = classify_text(request.question)
    if intent != Intent.PUBLIC:
        return intent
    # Câu hỏi tiếp nối không được làm lọt dữ kiện của lượt trước sang nguồn chung.
    if any(classify_text(item.content) != Intent.PUBLIC for item in request.history):
        return Intent.PRIVATE
    return Intent.PUBLIC


def filter_history(request: ChatRequest) -> ChatRequest:
    """Chỉ bỏ lịch sử nhạy cảm khi có câu độc lập đã duyệt, tránh gửi cho model."""
    standalone = (
        "chinh sach giao hang",
        "phi giao hang",
        "son lot la gi",
        "son nuoc la gi",
        "cach lan son",
        "chinh sach bao hanh",
    )
    if not request.history or not contains(normalize(request.question), standalone):
        return request
    return replace(
        request,
        history=tuple(
            item for item in request.history if classify_text(item.content) == Intent.PUBLIC
        ),
    )

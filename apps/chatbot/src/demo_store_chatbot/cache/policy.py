from ..business.classifier import Intent, classify_text
from ..chat.models import ChatRequest
from ..shared.text_normalizer import normalize

# Phạm vi công khai hẹp cho demo. Bổ sung ý định đã duyệt khi có dữ liệu.
PUBLIC_QUESTIONS = {
    "son lot la gi",
    "son nuoc la gi",
    "son dau la gi",
    "son ngoai that la gi",
    "son noi that la gi",
    "son lot co tac dung gi",
    "son chong tham la gi",
}


def reusable(request: ChatRequest) -> bool:
    return not request.history and normalize(request.question) in PUBLIC_QUESTIONS


def safe_answer(content: str) -> bool:
    return (
        bool(content.strip()) and len(content) <= 1000 and classify_text(content) == Intent.PUBLIC
    )

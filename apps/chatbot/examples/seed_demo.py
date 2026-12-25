"""Nạp dữ liệu sơn tổng hợp cho Ollama mock trong chatbot_db thử."""

import os

from demo_store_chatbot.config import Settings
from demo_store_chatbot.database.connection import checked_url
from demo_store_chatbot.providers.ollama_mock import fixture_vector
from demo_store_chatbot.shared.text_normalizer import normalize
from pgvector.sqlalchemy import Vector
from sqlalchemy import bindparam, create_engine, text

DOCUMENTS = [
    ("general", "POLICY", "Bảo hành sơn demo cần phiếu mua hàng.", "ACTIVE", False),
    (
        "general",
        "USER_GUIDE",
        "Cách lăn sơn demo theo hướng dẫn trên nhãn sản phẩm.",
        "ACTIVE",
        False,
    ),
    (
        "general",
        "COMMON",
        "Bảng màu sơn demo gồm xanh biển và vàng nhạt.",
        "ACTIVE",
        False,
    ),
    ("general", "POLICY", "Đổi trả tài liệu đã xóa.", "ACTIVE", True),
    ("general", "POLICY", "Đổi trả tài liệu chưa duyệt.", "DRAFT", False),
    ("other", "POLICY", "Đổi trả tài liệu của trợ lý khác.", "ACTIVE", False),
    ("general", "FAQ", "Đổi trả tài liệu sai nhóm.", "ACTIVE", False),
]


def seed():
    settings = Settings(provider="ollama_mock")
    engine = create_engine(checked_url(os.environ["CHATBOT_MIGRATION_URL"]))
    with engine.begin() as conn:
        if conn.scalar(text("SELECT current_database()")) != "chatbot_db":
            raise ValueError("Expected chatbot_db")
        conn.execute(
            text("""
            INSERT INTO chatbot_ai.faq_entry (assistant,patterns,answer,priority) VALUES
            ('general','chính sách giao hàng|phí giao hàng','Shop demo xác nhận phí giao sơn khi đặt hàng.',10),
            ('general','đơn hàng','Mở mục Đơn hàng trong tài khoản.',1)
            ON CONFLICT DO NOTHING
        """)
        )
        conn.execute(
            text("""
            INSERT INTO chatbot_ai.ai_answer_cache (assistant,question,answer,version,expires_at)
            VALUES ('general','son nuoc la gi','Sơn nước demo dùng nước làm dung môi.',:v,now()+interval '1 day')
            ON CONFLICT DO NOTHING
        """),
            {"v": settings.version},
        )
        for i, (assistant, group, content, status, deleted) in enumerate(DOCUMENTS):
            doc = conn.scalar(
                text("""
                INSERT INTO chatbot_ai.rag_document
                (assistant,doc_group,space,source,version,chunk_config,status,deleted)
                VALUES (:assistant,:grp,:space,:src,'v1','single',:status,:deleted)
                ON CONFLICT DO NOTHING RETURNING id
            """),
                {
                    "assistant": assistant,
                    "grp": group,
                    "space": settings.space,
                    "src": f"paint-{i}",
                    "status": status,
                    "deleted": deleted,
                },
            )
            if doc is not None:
                # Tài liệu bảng màu có trục riêng, khác truy vấn ngoài phạm vi.
                vec = list(fixture_vector(content))
                if group == "COMMON":
                    vec[3], vec[4] = 0.0, 1.0
                conn.execute(
                    text("""
                    INSERT INTO chatbot_ai.rag_chunk (document_id,space,chunk_no,content,normalized,embedding)
                    VALUES (:doc,:space,1,:content,:normalized,:vec)
                """).bindparams(bindparam("vec", type_=Vector(1536))),
                    {
                        "doc": doc,
                        "space": settings.space,
                        "content": content,
                        "normalized": normalize(content),
                        "vec": vec,
                    },
                )
    engine.dispose()


if __name__ == "__main__":
    seed()

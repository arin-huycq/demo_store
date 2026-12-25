"""SQLAlchemy Core. Một transaction ngắn cho mỗi thao tác, không giữ DB khi chờ model."""

from contextlib import asynccontextmanager

from pgvector.sqlalchemy import Vector
from sqlalchemy import bindparam, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from ..providers.base import StorageUnavailable
from ..rag.retriever import Chunk

DOCUMENT_FILTER = """
    FROM chatbot_ai.rag_chunk c JOIN chatbot_ai.rag_document d ON d.id=c.document_id
    WHERE d.assistant=:assistant AND d.doc_group=:group AND d.space=:space AND c.space=:space
      AND d.status='ACTIVE' AND NOT d.deleted
"""


class AiStore:
    def __init__(self, engine: AsyncEngine):
        self.engine = engine

    @asynccontextmanager
    async def transaction(self):
        """Cấp một kết nối cho mỗi khối async with self.transaction().

        engine.begin() của SQLAlchemy mượn kết nối từ pool và mở giao dịch.
        yield chuyển kết nối cho khối gọi. Khi thoát khối, kể cả qua return,
        SQLAlchemy commit nếu thành công, rollback nếu có ngoại lệ thoát ra,
        rồi trả kết nối về pool.
        """
        try:
            async with self.engine.begin() as conn:
                yield conn
        except SQLAlchemyError:
            raise StorageUnavailable from None

    async def faqs(self):
        async with self.transaction() as conn:
            return (
                (
                    await conn.execute(
                        text("""
                SELECT id, assistant, patterns, answer, priority
                FROM chatbot_ai.faq_entry WHERE enabled
            """)
                    )
                )
                .mappings()
                .all()
            )

    async def cached(self, assistant, question, version):
        """Tăng hits và lấy câu trả lời trong cùng một lệnh SQL, trả None nếu trượt cache."""
        async with self.transaction() as conn:
            return await conn.scalar(
                text("""
                UPDATE chatbot_ai.ai_answer_cache SET hits=hits+1
                WHERE assistant=:assistant AND question=:question AND version=:version
                  AND expires_at > now() AND source='GENERAL' RETURNING answer
            """),
                {"assistant": assistant, "question": question, "version": version},
            )

    async def cache(self, assistant, question, version, answer, ttl):
        """Lưu câu trả lời mới và tính lại hạn dùng cho đúng trợ lý, câu hỏi và phiên bản."""
        async with self.transaction() as conn:
            await conn.execute(
                text("""
                INSERT INTO chatbot_ai.ai_answer_cache (assistant, question, version, answer, expires_at)
                VALUES (:assistant, :question, :version, :answer, now() + :ttl * interval '1 second')
                ON CONFLICT (assistant,question,version) DO UPDATE
                SET answer=excluded.answer, expires_at=excluded.expires_at, created_at=now(), hits=0
            """),
                {
                    "assistant": assistant,
                    "question": question,
                    "version": version,
                    "answer": answer,
                    "ttl": ttl,
                },
            )

    async def has_documents(self, assistant, group, space):
        async with self.transaction() as conn:
            return await conn.scalar(
                text("SELECT EXISTS(SELECT 1 " + DOCUMENT_FILTER + ")"),
                {"assistant": assistant, "group": group, "space": space},
            )

    async def search(self, assistant, group, space, vector, query, limit):
        params = {"assistant": assistant, "group": group, "space": space, "limit": limit}
        vsql = text(
            "SELECT c.id,c.content,1-(c.embedding <=> :vec) "
            + DOCUMENT_FILTER
            + " ORDER BY c.embedding <=> :vec LIMIT :limit"
        ).bindparams(bindparam("vec", type_=Vector(1536)))
        tsql = text(
            "SELECT c.id,c.content,ts_rank(c.tokens,plainto_tsquery('simple',:q)) "
            + DOCUMENT_FILTER
            + """
                    AND c.tokens @@ plainto_tsquery('simple',:q) ORDER BY 3 DESC,c.id LIMIT :limit"""
        )
        async with self.transaction() as conn:
            vec = await conn.execute(vsql, dict(params, vec=list(vector)))
            terms = await conn.execute(tsql, dict(params, q=query))
            return [Chunk(*r) for r in vec], [Chunk(*r) for r in terms]

    async def reconcile_pending(self):
        # Sau khi tiến trình chết, không biết provider đã xử lý hay chưa.
        async with self.transaction() as conn:
            await conn.execute(
                text("""
                UPDATE chatbot_ai.ai_model_usage SET status='UNKNOWN', finished_at=now()
                WHERE status='PENDING' AND started_at < now() - interval '1 hour'
            """)
            )

    async def begin_usage(self, key, operation, provider, model):
        async with self.transaction() as conn:
            await conn.execute(
                text("""
                INSERT INTO chatbot_ai.ai_model_usage
                    (request_id,attempt,call_index,operation,provider,model)
                VALUES (:request,:attempt,:idx,:operation,:provider,:model)
            """),
                {
                    "request": key[0],
                    "attempt": key[1],
                    "idx": key[2],
                    "operation": operation,
                    "provider": provider,
                    "model": model,
                },
            )

    async def finish_usage(self, key, status, usage, latency_ms):
        async with self.transaction() as conn:
            result = await conn.execute(
                text("""
                UPDATE chatbot_ai.ai_model_usage SET status=:status, finished_at=now(),
                    latency_ms=:ms, model=coalesce(:model,model), prompt_tokens=:prompt,
                    completion_tokens=:completion, total_tokens=:total
                WHERE request_id=:request AND attempt=:attempt AND call_index=:idx AND status='PENDING'
            """),
                {
                    "request": key[0],
                    "attempt": key[1],
                    "idx": key[2],
                    "status": status,
                    "ms": latency_ms,
                    "model": usage.model if usage else None,
                    "prompt": usage.prompt_tokens if usage else None,
                    "completion": usage.completion_tokens if usage else None,
                    "total": usage.total_tokens if usage else None,
                },
            )
            if result.rowcount != 1:
                raise StorageUnavailable

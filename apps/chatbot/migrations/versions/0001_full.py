"""Bảng AI thử nghiệm. Cần extension vector ở public và role chatbot_app."""

from alembic import op

revision = "0001_full"
down_revision = None


def upgrade():
    op.execute("""
        CREATE TABLE chatbot_ai.faq_entry (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            assistant text NOT NULL, patterns text NOT NULL,
            answer text NOT NULL CHECK (btrim(answer) <> ''),
            priority int NOT NULL DEFAULT 0, enabled boolean NOT NULL DEFAULT true,
            UNIQUE (assistant, patterns)
        )
    """)
    op.execute("""
        CREATE TABLE chatbot_ai.ai_answer_cache (
            assistant text NOT NULL, question text NOT NULL, version text NOT NULL,
            answer text NOT NULL, source text NOT NULL DEFAULT 'GENERAL' CHECK (source='GENERAL'),
            created_at timestamptz NOT NULL DEFAULT now(), expires_at timestamptz NOT NULL,
            hits bigint NOT NULL DEFAULT 0,
            PRIMARY KEY (assistant, question, version)
        )
    """)
    op.execute("""
        CREATE TABLE chatbot_ai.rag_document (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            assistant text NOT NULL, doc_group text NOT NULL, space text NOT NULL,
            source text NOT NULL, version text NOT NULL, chunk_config text NOT NULL,
            status text NOT NULL, deleted boolean NOT NULL DEFAULT false,
            UNIQUE (assistant, doc_group, source, version, space), UNIQUE (id,space)
        )
    """)
    op.execute("""
        CREATE TABLE chatbot_ai.rag_chunk (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            document_id bigint NOT NULL, space text NOT NULL,
            FOREIGN KEY (document_id,space) REFERENCES chatbot_ai.rag_document(id,space),
            chunk_no int NOT NULL, content text NOT NULL,
            embedding public.vector(1536) NOT NULL, normalized text NOT NULL,
            tokens tsvector GENERATED ALWAYS AS (to_tsvector('simple',normalized)) STORED,
            UNIQUE (document_id, chunk_no)
        )
    """)
    op.execute("CREATE INDEX ON chatbot_ai.rag_chunk USING gin(tokens)")
    # Chỉ mục riêng từng không gian. Model mới dùng exact search tới khi thêm index.
    op.execute("""CREATE INDEX rag_mock_vectors ON chatbot_ai.rag_chunk
               USING hnsw(embedding public.vector_cosine_ops)
               WHERE space='ollama_mock:paint-fixture-v1:1536'""")
    op.execute("""CREATE INDEX rag_gemini_vectors ON chatbot_ai.rag_chunk
               USING hnsw(embedding public.vector_cosine_ops)
               WHERE space='gemini:gemini-embedding-2:1536'""")
    op.execute("""
        CREATE TABLE chatbot_ai.ai_model_usage (
            request_id uuid NOT NULL, attempt bigint NOT NULL CHECK (attempt>0),
            call_index int NOT NULL CHECK (call_index>0),
            operation text NOT NULL CHECK (operation IN ('GENERATION','EMBEDDING')),
            provider text NOT NULL, model text NOT NULL,
            status text NOT NULL DEFAULT 'PENDING' CHECK (
                status IN ('PENDING','SUCCESS','FAILED','CANCELLED','UNKNOWN')
            ),
            started_at timestamptz NOT NULL DEFAULT now(), finished_at timestamptz,
            latency_ms bigint, prompt_tokens bigint, completion_tokens bigint, total_tokens bigint,
            PRIMARY KEY (request_id,attempt,call_index)
        )
    """)
    op.execute("GRANT USAGE ON SCHEMA chatbot_ai TO chatbot_app")
    op.execute("""GRANT SELECT ON chatbot_ai.faq_entry, chatbot_ai.rag_document,
               chatbot_ai.rag_chunk, chatbot_ai.alembic_version TO chatbot_app""")
    op.execute("""GRANT SELECT, INSERT, UPDATE ON chatbot_ai.ai_answer_cache,
               chatbot_ai.ai_model_usage TO chatbot_app""")


def downgrade():
    for table in ("ai_model_usage", "rag_chunk", "rag_document", "ai_answer_cache", "faq_entry"):
        op.drop_table(table, schema="chatbot_ai")

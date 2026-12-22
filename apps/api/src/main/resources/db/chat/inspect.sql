-- Read-only inventory of the Store schema. Safe to run even when chat tables are absent.
SELECT current_database() AS database_name, current_schema() AS active_schema,
       current_setting('search_path') AS search_path, to_regtype('public.message_status') AS message_status,
       (SELECT extversion FROM pg_extension WHERE extname = 'vector') AS pgvector_version;

-- Column names used by the active mappers. Existing types, defaults and constraints
-- still need review before applying DDL to a partially populated schema.
WITH expected(table_name, columns_used) AS (
    VALUES
        ('users', 'user_id username avatar_url'),
        ('roles', 'role_id role_name'),
        ('user_roles', 'user_id role_id'),
        ('conversations', 'conversation_id type assistant_code last_message_id last_message_at created_at updated_at'),
        ('messages', 'message_id conversation_id sender_user_id sender_type client_message_id content status created_at'),
        ('conversation_participants', 'conversation_participant_id conversation_id user_id last_read_message_id joined_at'),
        ('direct_conversation_pairs', 'conversation_id user_1_id user_2_id'),
        ('ai_conversation_pairs', 'conversation_id user_id assistant_code'),
        ('ai_message_usage', 'usage_id conversation_id user_message_id assistant_message_id provider model prompt_tokens completion_tokens total_tokens latency_ms status error_message created_at'),
        ('notifications', 'notification_id recipient_user_id type title body read read_at actor_user_id target_type target_id target_url image_url metadata_json created_at'),
        ('faq_entry', 'faq_id intent_code question_patterns answer_text enabled created_at updated_at'),
        ('ai_answer_cache', 'cache_id assistant_code normalized_question answer_text source hit_count created_at last_used_at expired_at'),
        ('ai_reply_requests', 'user_message_id conversation_id turn_no status attempt lease_until assistant_message_id error_code created_at updated_at'),
        ('rag_import_job', 'id job_code file_name source_type source_uri status total_documents success_documents failed_documents error_message started_at finished_at created_by created_at'),
        ('rag_document', 'id document_code title file_name file_ext mime_type file_size source_type source_uri checksum_sha256 language_code status metadata_json raw_text page_count imported_at created_by created_at updated_by updated_at deleted import_job_id assistant_code'),
        ('rag_chunk', 'id document_id chunk_no chunk_text chunk_text_norm token_count char_count page_from page_to section_title metadata_json embedding_json embedding_vector chunk_tsv created_at updated_at')
)
SELECT e.table_name,
       CASE WHEN to_regclass('public.' || e.table_name) IS NULL THEN 'MISSING_TABLE'
            WHEN count(a.attname) <> count(*) THEN 'MISSING_COLUMNS'
            ELSE 'COLUMNS_PRESENT' END AS result,
       string_agg(col.name, ', ' ORDER BY col.name) FILTER (WHERE a.attname IS NULL) AS missing_columns
FROM expected e
CROSS JOIN LATERAL unnest(string_to_array(e.columns_used, ' ')) AS col(name)
LEFT JOIN pg_attribute a ON a.attrelid = to_regclass('public.' || e.table_name)
                       AND a.attname = col.name AND NOT a.attisdropped AND a.attnum > 0
GROUP BY e.table_name
ORDER BY e.table_name;

SELECT t.relname AS table_name, a.attname AS column_name,
       format_type(a.atttypid, a.atttypmod) AS data_type, a.attnotnull AS required,
       pg_get_expr(d.adbin, d.adrelid) AS default_or_expression
FROM pg_class t
JOIN pg_attribute a ON a.attrelid = t.oid
LEFT JOIN pg_attrdef d ON d.adrelid = t.oid AND d.adnum = a.attnum
WHERE t.relnamespace = 'public'::regnamespace AND NOT a.attisdropped AND a.attnum > 0
  AND (t.relname, a.attname) IN (('users','user_id'), ('conversations','conversation_id'),
      ('conversations','type'), ('conversation_participants','conversation_participant_id'),
      ('messages','message_id'), ('messages','status'), ('messages','sender_type'),
      ('rag_chunk','embedding_vector'), ('rag_chunk','chunk_tsv'))
ORDER BY t.relname, a.attnum;

SELECT tablename, indexdef FROM pg_indexes
WHERE schemaname = 'public' AND tablename IN (
    'messages', 'conversations', 'conversation_participants', 'direct_conversation_pairs',
    'ai_conversation_pairs', 'ai_reply_requests', 'ai_answer_cache', 'rag_chunk'
)
ORDER BY tablename, indexname;

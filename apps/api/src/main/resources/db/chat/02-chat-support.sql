-- Dependencies of AiReplyTransactions, AiResponseRouter and the notification listener.
-- Apply after 01-chat.sql. This file does not require pgvector.
CREATE TABLE IF NOT EXISTS ai_message_usage (
    usage_id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id      uuid NOT NULL REFERENCES conversations(conversation_id),
    user_message_id      uuid NOT NULL,
    assistant_message_id uuid,
    provider             text NOT NULL,
    model                text NOT NULL,
    prompt_tokens        integer,
    completion_tokens    integer,
    total_tokens         integer,
    latency_ms           bigint,
    status               text NOT NULL CHECK (status IN ('SUCCESS', 'FAILED')),
    error_message        text,
    created_at           timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (conversation_id, user_message_id)
        REFERENCES messages(conversation_id, message_id),
    FOREIGN KEY (conversation_id, assistant_message_id)
        REFERENCES messages(conversation_id, message_id)
);

CREATE INDEX IF NOT EXISTS idx_ai_usage_question ON ai_message_usage (user_message_id);

CREATE TABLE IF NOT EXISTS notifications (
    notification_id   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    recipient_user_id uuid NOT NULL REFERENCES users(user_id),
    type              text NOT NULL,
    title             text NOT NULL,
    body              text,
    read              boolean NOT NULL DEFAULT false,
    read_at           timestamptz,
    actor_user_id     uuid REFERENCES users(user_id),
    target_type       text,
    target_id         uuid,
    target_url        text,
    image_url         text,
    metadata_json     jsonb,
    created_at        timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_notifications_recipient_history
    ON notifications (recipient_user_id, created_at DESC, notification_id DESC);
CREATE INDEX IF NOT EXISTS idx_notifications_unread_target
    ON notifications (recipient_user_id, target_id) WHERE read = false;

CREATE TABLE IF NOT EXISTS faq_entry (
    faq_id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    intent_code       text NOT NULL,
    question_patterns text NOT NULL,
    answer_text       text NOT NULL,
    enabled           boolean NOT NULL DEFAULT true,
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ai_answer_cache (
    cache_id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    assistant_code      text NOT NULL,
    normalized_question text NOT NULL,
    answer_text         text NOT NULL,
    source              text NOT NULL,
    hit_count           integer NOT NULL DEFAULT 0,
    created_at          timestamptz NOT NULL DEFAULT now(),
    last_used_at        timestamptz,
    expired_at          timestamptz,
    UNIQUE (assistant_code, normalized_question)
);

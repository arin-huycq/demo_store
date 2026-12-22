-- Apply once, after the existing Store chat schema, before starting the BE-01 API.
-- No historical messages are enqueued. Run this file in a single transaction.
CREATE TABLE ai_reply_requests (
    user_message_id      uuid PRIMARY KEY REFERENCES messages(message_id) ON DELETE CASCADE,
    conversation_id      uuid NOT NULL REFERENCES conversations(conversation_id) ON DELETE CASCADE,
    turn_no              bigint GENERATED ALWAYS AS IDENTITY,
    status               text NOT NULL DEFAULT 'PENDING',
    attempt              integer NOT NULL DEFAULT 0 CHECK (attempt >= 0),
    lease_until          timestamptz,
    assistant_message_id uuid UNIQUE REFERENCES messages(message_id),
    error_code           text,
    created_at           timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at           timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (conversation_id, turn_no),
    CHECK (assistant_message_id IS DISTINCT FROM user_message_id),
    CHECK (status IN ('PENDING', 'PROCESSING', 'COMPLETED', 'FAILED')),
    CHECK ((status = 'PROCESSING') = (lease_until IS NOT NULL)),
    CHECK ((status = 'FAILED') = (error_code IS NOT NULL)),
    CHECK (status = 'PENDING' OR attempt > 0),
    CHECK ((status = 'COMPLETED') = (assistant_message_id IS NOT NULL))
);

CREATE INDEX ai_reply_pending ON ai_reply_requests (turn_no) WHERE status = 'PENDING';
CREATE INDEX ai_reply_open ON ai_reply_requests (conversation_id, turn_no)
    WHERE status IN ('PENDING', 'PROCESSING');
CREATE INDEX ai_reply_expiry ON ai_reply_requests (lease_until) WHERE status = 'PROCESSING';
CREATE UNIQUE INDEX ai_reply_one_processing ON ai_reply_requests (conversation_id)
    WHERE status = 'PROCESSING';

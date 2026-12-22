-- Reconstructed from the chat mappers. Run within a transaction in the Store schema.
-- Requires users(user_id uuid PRIMARY KEY). No users or historical messages are inserted.
DO $chat$
BEGIN
    IF to_regtype('message_status') IS NULL THEN
        CREATE TYPE message_status AS ENUM ('SENT', 'FAILED');
    END IF;
    -- MessageMapper casts its bound parameter to this PostgreSQL type.
    PERFORM 'SENT'::message_status, 'FAILED'::message_status;
END;
$chat$;

CREATE TABLE IF NOT EXISTS conversations (
    conversation_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    type            text NOT NULL CHECK (type IN ('USER_DIRECT', 'USER_AI')),
    assistant_code  text,
    last_message_id uuid,
    last_message_at timestamptz,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    CHECK (type <> 'USER_AI' OR (assistant_code IS NOT NULL AND btrim(assistant_code) <> ''))
);

CREATE TABLE IF NOT EXISTS messages (
    message_id        uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id   uuid NOT NULL REFERENCES conversations(conversation_id),
    sender_user_id    uuid REFERENCES users(user_id),
    sender_type       text NOT NULL CHECK (sender_type IN ('USER', 'AI')),
    client_message_id text,
    content           text NOT NULL,
    status            message_status NOT NULL DEFAULT 'SENT',
    created_at        timestamptz NOT NULL DEFAULT now(),
    CHECK ((sender_type = 'USER' AND sender_user_id IS NOT NULL)
        OR (sender_type = 'AI' AND sender_user_id IS NULL AND client_message_id IS NULL)),
    UNIQUE (sender_user_id, client_message_id)
);

-- Scope last-message and read pointers to their own conversation.
CREATE UNIQUE INDEX IF NOT EXISTS uq_messages_conversation_message
    ON messages (conversation_id, message_id);
CREATE INDEX IF NOT EXISTS idx_messages_history
    ON messages (conversation_id, created_at DESC, message_id DESC);

-- conversations and messages refer to each other. Close the cycle after creating both.
DO $chat$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint c
        JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = ANY(c.conkey)
        WHERE c.conrelid = 'conversations'::regclass AND c.contype = 'f'
          AND c.confrelid = 'messages'::regclass AND a.attname = 'last_message_id'
    ) THEN
        ALTER TABLE conversations ADD CONSTRAINT fk_conversations_last_message
            FOREIGN KEY (conversation_id, last_message_id)
            REFERENCES messages(conversation_id, message_id);
    END IF;
END;
$chat$;

CREATE TABLE IF NOT EXISTS conversation_participants (
    conversation_participant_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id             uuid NOT NULL REFERENCES conversations(conversation_id),
    user_id                     uuid NOT NULL REFERENCES users(user_id),
    last_read_message_id        uuid,
    joined_at                   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (conversation_id, user_id),
    FOREIGN KEY (conversation_id, last_read_message_id)
        REFERENCES messages(conversation_id, message_id)
);

CREATE INDEX IF NOT EXISTS idx_conversation_participants_user
    ON conversation_participants (user_id, conversation_id);

CREATE TABLE IF NOT EXISTS direct_conversation_pairs (
    conversation_id uuid PRIMARY KEY REFERENCES conversations(conversation_id),
    user_1_id       uuid NOT NULL REFERENCES users(user_id),
    user_2_id       uuid NOT NULL REFERENCES users(user_id),
    CHECK (user_1_id <> user_2_id),
    -- ConversationService normalizes the pair with Java UUID.compareTo.
    UNIQUE (user_1_id, user_2_id)
);

CREATE TABLE IF NOT EXISTS ai_conversation_pairs (
    conversation_id uuid PRIMARY KEY REFERENCES conversations(conversation_id),
    user_id         uuid NOT NULL REFERENCES users(user_id),
    assistant_code  text NOT NULL CHECK (btrim(assistant_code) <> ''),
    UNIQUE (user_id, assistant_code)
);

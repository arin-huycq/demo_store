package com.quochuy.ai.chat.model;

import java.util.UUID;

/** Identifies a single attempt. A later attempt invalidates the earlier worker. */
public record AiReplyClaim(UUID userMessageId, UUID conversationId, long turnNo, int attempt) {
}

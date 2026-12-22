package com.quochuy.ai.chat.model;

import com.quochuy.chat.conversation.model.Conversation;
import com.quochuy.chat.message.model.Message;

import java.util.List;

/** Detached input for the Java router. The last USER message is the question. */
public record AiReplyWork(AiReplyClaim claim, Conversation conversation, List<Message> messages) {
	public AiReplyWork {
		messages = List.copyOf(messages);
	}

	public Message question() {
		return messages.get(messages.size() - 1);
	}
}

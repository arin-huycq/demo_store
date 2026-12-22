package com.quochuy.ai.chat;

import com.quochuy.ai.business.dto.AiBusinessContext;
import com.quochuy.ai.prompt.DefaultAiPromptBuilder;
import com.quochuy.ai.rag.dto.RagRetrieveResult;
import com.quochuy.chat.conversation.model.Conversation;
import com.quochuy.chat.message.enums.MessageSenderType;
import com.quochuy.chat.message.model.Message;
import org.junit.jupiter.api.Test;

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;

class AiPromptHistoryTest {
	@Test
	void currentQuestionAppearsOnceAndAfterPreviousMessages() {
		var builder = new DefaultAiPromptBuilder();
		var chat = new Conversation();
		var history = List.of(question("old-1"), question("old-2"), question("current-3"));
		var business = AiBusinessContext.builder().latestQuestion("current-3").facts(List.of("fact")).build();
		var rag = RagRetrieveResult.builder().chunks(List.of()).build();

		for (String prompt : List.of(
				builder.buildBusinessPrompt(chat, history, business).userPrompt(),
				builder.buildRagPrompt(chat, history, rag).userPrompt(),
				builder.buildGeneralPrompt(chat, history).userPrompt())) {
			assertThat(prompt).containsSubsequence("old-1", "old-2", "current-3")
					.containsOnlyOnce("current-3");
		}
	}

	private Message question(String content) {
		Message message = new Message();
		message.setSenderType(MessageSenderType.USER);
		message.setContent(content);
		return message;
	}
}

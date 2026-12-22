package com.quochuy.ai.chat.service;

import com.quochuy.ai.cache.service.AiAnswerCacheService;
import com.quochuy.ai.chat.dto.AiRoutedResponse;
import com.quochuy.ai.chat.enums.AiAnswerSource;
import com.quochuy.ai.chat.mapper.AiMessageUsageMapper;
import com.quochuy.ai.chat.mapper.AiReplyRequestMapper;
import com.quochuy.ai.chat.model.AiMessageUsage;
import com.quochuy.ai.chat.model.AiReplyClaim;
import com.quochuy.ai.chat.model.AiReplyWork;
import com.quochuy.chat.conversation.enums.ConversationType;
import com.quochuy.chat.conversation.mapper.ConversationMapper;
import com.quochuy.chat.conversation.mapper.ConversationParticipantMapper;
import com.quochuy.chat.conversation.model.Conversation;
import com.quochuy.chat.message.enums.MessageStatus;
import com.quochuy.chat.message.mapper.MessageMapper;
import com.quochuy.chat.message.model.Message;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.OffsetDateTime;
import java.util.List;
import java.util.Objects;
import java.util.Optional;
import java.util.UUID;

/** Each public call is a short database transaction. Never invoke the router here. */
@Service
@RequiredArgsConstructor
public class AiReplyTransactions {
	private final AiReplyRequestMapper requests;
	private final ConversationMapper conversations;
	private final ConversationParticipantMapper participants;
	private final MessageMapper messages;
	private final AiMessageCommandService commands;
	private final AiMessageUsageMapper usage;
	private final AiAnswerCacheService cache;

	@Transactional
	public Optional<AiReplyWork> claimNext(int leaseSeconds) {
		AiReplyClaim claim = requests.claimNext(leaseSeconds);
		if (claim == null) {
			return Optional.empty();
		}

		Conversation conversation = conversations.findById(claim.conversationId());
		List<Message> history = messages.findUserHistoryThrough(claim.conversationId(), claim.turnNo(), 20);
		if (conversation == null || conversation.getType() != ConversationType.USER_AI || history.isEmpty()) {
			requests.fail(claim, "INVALID_CONTEXT");
			return Optional.empty();
		}

		AiReplyWork work = new AiReplyWork(claim, conversation, history);
		Message question = work.question();
		if (!claim.userMessageId().equals(question.getMessageId()) || question.getStatus() != MessageStatus.SENT
				|| question.getContent() == null || question.getContent().isBlank()
				|| !participants.existsParticipant(claim.conversationId(), question.getSenderUserId())) {
			requests.fail(claim, "QUESTION_UNAVAILABLE");
			return Optional.empty();
		}
		// Avoid starting a provider call if reading the context already exhausted the lease.
		return requests.lockActive(claim) == null ? Optional.empty() : Optional.of(work);
	}

	@Transactional
	public void complete(AiReplyWork work, AiRoutedResponse answer) {
		AiReplyClaim claim = work.claim();
		if (requests.lockActive(claim) == null) {
			return; // Already completed, expired or owned by another attempt.
		}

		Conversation current = conversations.lockAiById(claim.conversationId());
		Message question = work.question();
		if (current == null || !Objects.equals(current.getAssistantCode(), work.conversation().getAssistantCode())
				|| !question.getContent().equals(requests.lockEligibleQuestion(claim, question.getSenderUserId()))) {
			requests.fail(claim, "CONTEXT_CHANGED");
			return;
		}

		String content = answer.getContent().trim();
		UUID replyId = commands.createAiMessage(claim.conversationId(), content);
		if (answer.getSource() == AiAnswerSource.AI && answer.isCacheable()) {
			cache.saveReusableAnswer(current.getAssistantCode(), question.getContent(), content, answer.getSource().name());
		}
		usage.insert(usageFor(claim).assistantMessageId(replyId)
				.provider(answer.getProvider()).model(answer.getModel())
				.promptTokens(answer.getPromptTokens()).completionTokens(answer.getCompletionTokens())
				.totalTokens(answer.getTotalTokens()).latencyMs(answer.getLatencyMs())
				.status("SUCCESS").build());

		// A lock wait or a slow write may have consumed the remaining lease.
		if (requests.complete(claim, replyId) != 1) {
			throw new IllegalStateException("AI reply attempt expired during save");
		}
	}

	@Transactional
	public void fail(AiReplyClaim claim, String code) {
		if (requests.fail(claim, code) == 1) {
			usage.insert(usageFor(claim).provider("unknown").model("unknown")
					.status("FAILED").errorMessage(code).build());
		}
	}

	private AiMessageUsage.AiMessageUsageBuilder usageFor(AiReplyClaim claim) {
		return AiMessageUsage.builder().usageId(UUID.randomUUID())
				.conversationId(claim.conversationId()).userMessageId(claim.userMessageId())
				.createdAt(OffsetDateTime.now());
	}
}

package com.quochuy.ai.chat.service;

import com.quochuy.ai.chat.dto.AiRoutedResponse;
import com.quochuy.ai.chat.model.AiReplyClaim;
import com.quochuy.ai.chat.model.AiReplyWork;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionSynchronizationManager;
import org.springframework.util.Assert;

import java.util.Optional;

@Service
@RequiredArgsConstructor
@Slf4j
public class AiChatService {
	private final AiReplyTransactions transactions;
	private final AiResponseRouter router;

	/** Called on a worker thread. Only the calls to the transaction bean open a transaction. */
	public void processNext(int leaseSeconds) {
		Assert.state(!TransactionSynchronizationManager.isSynchronizationActive()
						&& !TransactionSynchronizationManager.isActualTransactionActive(),
				"AI work requires a thread outside any transaction");

		Optional<AiReplyWork> next = transactions.claimNext(leaseSeconds);
		if (next.isEmpty()) {
			return;
		}
		AiReplyWork work = next.get();
		AiRoutedResponse answer;
		try {
			answer = router.route(work.conversation(), work.question(), work.messages());
		} catch (RuntimeException ex) {
			recordFailure(work.claim(), "ROUTING_FAILED", ex);
			return;
		}
		if (answer == null || answer.getContent() == null || answer.getContent().isBlank()) {
			transactions.fail(work.claim(), "EMPTY_REPLY");
			return;
		}
		try {
			transactions.complete(work, answer);
		} catch (RuntimeException ex) {
			// The transaction proxy has rolled back the message, cache and usage by now.
			recordFailure(work.claim(), "SAVE_FAILED", ex);
		}
	}

	private void recordFailure(AiReplyClaim claim, String code, RuntimeException ex) {
		log.warn("AI request_id={} attempt={} code={} exception={}", claim.userMessageId(),
				claim.attempt(), code, ex.getClass().getSimpleName());
		transactions.fail(claim, code);
	}
}

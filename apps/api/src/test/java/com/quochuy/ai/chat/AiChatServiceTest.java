package com.quochuy.ai.chat;

import com.quochuy.ai.chat.dto.AiRoutedResponse;
import com.quochuy.ai.chat.model.AiReplyClaim;
import com.quochuy.ai.chat.model.AiReplyWork;
import com.quochuy.ai.chat.service.AiChatService;
import com.quochuy.ai.chat.service.AiReplyTransactions;
import com.quochuy.ai.chat.service.AiResponseRouter;
import com.quochuy.chat.conversation.model.Conversation;
import com.quochuy.chat.message.model.Message;
import org.junit.jupiter.api.Test;
import org.springframework.transaction.support.TransactionSynchronizationManager;

import java.util.List;
import java.util.Optional;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.Mockito.*;

class AiChatServiceTest {
	private final AiReplyTransactions transactions = mock(AiReplyTransactions.class);
	private final AiResponseRouter router = mock(AiResponseRouter.class);
	private final AiChatService service = new AiChatService(transactions, router);
	private final AiReplyClaim claim = new AiReplyClaim(UUID.randomUUID(), UUID.randomUUID(), 5, 1);
	private final AiReplyWork work = new AiReplyWork(claim, new Conversation(), List.of(new Message()));

	@Test
	void idleWorkerDoesNotCallRouter() {
		when(transactions.claimNext(30)).thenReturn(Optional.empty());
		service.processNext(30);
		verifyNoInteractions(router);
	}

	@Test
	void neverCallsRouterFromAnOuterTransaction() {
		TransactionSynchronizationManager.setActualTransactionActive(true);
		try {
			assertThrows(IllegalStateException.class, () -> service.processNext(30));
			verifyNoInteractions(transactions, router);
		} finally {
			TransactionSynchronizationManager.setActualTransactionActive(false);
		}
	}

	@Test
	void recordsSanitizedCodeWithoutRetryingRouter() {
		when(transactions.claimNext(30)).thenReturn(Optional.of(work));
		when(router.route(any(), any(), anyList())).thenThrow(new IllegalStateException("private detail"));
		service.processNext(30);
		verify(router).route(work.conversation(), work.question(), work.messages());
		verify(transactions).fail(claim, "ROUTING_FAILED");
		verify(transactions, never()).complete(any(), any());
	}

	@Test
	void saveFailureIsRecordedAfterTheWriteTransactionExits() {
		AiRoutedResponse answer = AiRoutedResponse.builder().content("OK").build();
		when(transactions.claimNext(30)).thenReturn(Optional.of(work));
		when(router.route(any(), any(), anyList())).thenReturn(answer);
		doThrow(new IllegalStateException()).when(transactions).complete(work, answer);
		service.processNext(30);
		var order = inOrder(transactions);
		order.verify(transactions).complete(work, answer);
		order.verify(transactions).fail(claim, "SAVE_FAILED");
		verify(router, times(1)).route(any(), any(), anyList());
	}
}

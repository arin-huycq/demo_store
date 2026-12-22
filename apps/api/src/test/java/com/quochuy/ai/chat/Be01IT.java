package com.quochuy.ai.chat;

import com.quochuy.ai.cache.service.AiAnswerCacheService;
import com.quochuy.ai.chat.dto.AiRoutedResponse;
import com.quochuy.ai.chat.enums.AiAnswerSource;
import com.quochuy.ai.chat.mapper.AiReplyRequestMapper;
import com.quochuy.ai.chat.model.AiReplyWork;
import com.quochuy.ai.chat.service.AiChatService;
import com.quochuy.ai.chat.service.AiMessageCommandService;
import com.quochuy.ai.chat.service.AiReplyTransactions;
import com.quochuy.ai.chat.service.AiReplyWorker;
import com.quochuy.ai.chat.service.AiResponseRouter;
import com.quochuy.ai.faq.mapper.FaqEntryMapper;
import com.quochuy.chat.conversation.service.ConversationService;
import com.quochuy.chat.message.event.MessageCreatedEvent;
import com.quochuy.chat.message.model.Message;
import com.quochuy.chat.message.service.MessageService;
import com.quochuy.notification.mapper.NotificationMapper;
import com.quochuy.notification.model.Notification;
import com.quochuy.store.mapper.UserMapper;
import com.quochuy.store.model.User;
import com.zaxxer.hikari.HikariDataSource;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.context.annotation.Bean;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.annotation.Import;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.junit.jupiter.SpringJUnitConfig;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.event.TransactionalEventListener;
import org.springframework.transaction.support.TransactionSynchronizationManager;
import org.springframework.transaction.support.TransactionTemplate;

import java.time.OffsetDateTime;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

import static org.awaitility.Awaitility.await;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

/** Explicitly run with -Dtest=Be01IT against the disposable PostgreSQL fixture. */
@SpringJUnitConfig(Be01IT.Config.class)
class Be01IT {
	@TestConfiguration(proxyBeanMethods = false)
	@Import({Be01Database.class, ConversationService.class, MessageService.class, AiChatService.class,
			AiReplyTransactions.class, AiMessageCommandService.class, AiAnswerCacheService.class, Events.class})
	static class Config {
		@Bean UserMapper users() { return mock(UserMapper.class); }
		@Bean AiResponseRouter router() { return mock(AiResponseRouter.class); }
	}

	static class Events {
		final List<UUID> committed = new CopyOnWriteArrayList<>();

		@TransactionalEventListener
		public void onMessage(MessageCreatedEvent event) {
			committed.add(event.getMessageId());
		}
	}

	@Autowired HikariDataSource pool;
	@Autowired PlatformTransactionManager txManager;
	@Autowired MessageService messages;
	@Autowired UserMapper users;
	@Autowired ConversationService conversations;
	@Autowired AiAnswerCacheService cache;
	@Autowired FaqEntryMapper faq;
	@Autowired NotificationMapper notifications;
	@Autowired AiReplyRequestMapper requests;
	@Autowired AiReplyTransactions transactions;
	@Autowired AiChatService worker;
	@Autowired AiResponseRouter router;
	@Autowired Events events;

	private final UUID user = UUID.randomUUID();
	private JdbcTemplate db;
	private UUID chat;

	@BeforeEach
	void prepare() {
		db = new JdbcTemplate(pool);
		db.execute("""
				TRUNCATE ai_reply_requests, ai_message_usage, messages, conversation_participants,
				         direct_conversation_pairs, ai_conversation_pairs, conversations, notifications,
				         ai_answer_cache, faq_entry, users
				""");
		db.update("INSERT INTO users(user_id) VALUES (?)", user);
		chat = conversation("USER_AI");
		events.committed.clear();
		reset(router);
		when(router.route(any(), any(), anyList())).thenReturn(answer());
	}

	@Test
	void generatedIdsAndPairConstraintsSupportBothConversationTypes() {
		UUID peer = UUID.randomUUID();
		db.update("INSERT INTO users(user_id) VALUES (?)", peer);
		when(users.findById(user)).thenReturn(Optional.of(new User()));
		when(users.findById(peer)).thenReturn(Optional.of(new User()));

		UUID ai = conversations.createOrGetAiConversation(user, "helper");
		assertEquals(ai, conversations.createOrGetAiConversation(user, "helper"));
		UUID direct = conversations.createOrGetDirectConversation(user, peer);
		assertEquals(direct, conversations.createOrGetDirectConversation(peer, user));
		assertEquals(1, count("ai_conversation_pairs"));
		assertEquals(1, count("direct_conversation_pairs"));
		assertEquals(3, count("conversations")); // Includes the initial chat from prepare().
		assertEquals(4, count("conversation_participants"));
		send(direct, "direct");
		assertEquals("PENDING", status(send(ai, "question")));
		assertEquals(1, count("ai_reply_requests"));
	}

	@Test
	void supportTablesMatchTheFaqCacheAndNotificationMappers() {
		db.update("INSERT INTO faq_entry(intent_code, question_patterns, answer_text) VALUES ('HELLO','hello','Hi')");
		assertEquals("Hi", faq.findAllEnabled().get(0).getAnswerText());
		cache.saveReusableAnswer("general", "sample question", "first", "AI");
		cache.saveReusableAnswer("general", "sample question", "second", "AI");
		assertEquals(1, count("ai_answer_cache"));
		assertEquals("second", cache.findReusableAnswer("general", "sample question").getAnswerText());

		Notification notification = new Notification();
		notification.setNotificationId(UUID.randomUUID());
		notification.setRecipientUserId(user);
		notification.setTitle("Test");
		notification.setType("chat.message.created");
		notification.setTargetId(chat);
		notification.setMetadataJson("{}");
		notification.setCreatedAt(OffsetDateTime.now());
		assertEquals(1, notifications.insert(notification));
		assertEquals(1, notifications.countUnread(user));
		assertEquals(1, notifications.markReadByConversation(chat, user));
		assertEquals(0, notifications.countUnread(user));
	}

	@Test
	void messageAndRequestRollBackTogether() {
		new TransactionTemplate(txManager).executeWithoutResult(status -> {
			send(chat, "rollback");
			assertEquals(1, count("ai_reply_requests"));
			assertTrue(events.committed.isEmpty());
			status.setRollbackOnly();
		});
		assertEquals(0, count("messages"));
		assertEquals(0, count("ai_reply_requests"));
		assertTrue(events.committed.isEmpty());
	}

	@Test
	void onlyOneRequestForRepeatedSendsAndNoRequestsForDirectChatOrAssistant() {
		UUID first = send(chat, "M1");
		assertEquals(first, send(chat, "M1"));
		assertEquals(0, requests.enqueue(first, chat));
		UUID direct = send(conversation("USER_DIRECT"), "human");
		assertThrows(IllegalArgumentException.class,
				() -> messages.sendMessage(UUID.randomUUID(), chat, "invalid", "not a member"));
		assertEquals(List.of(first, direct), events.committed);
		assertEquals("PENDING", status(first));

		// Simulate losing all in-memory work after commit. The new worker sees only the database.
		new AiChatService(transactions, router).processNext(30);
		worker.processNext(30);
		assertEquals("COMPLETED", status(first));
		assertEquals(1, count("ai_reply_requests"));
		assertEquals(1, count("ai_message_usage"));
		assertEquals(3, count("messages"));
		assertEquals(List.of(first, direct, replyId(first)), events.committed);
		verify(router).route(any(), any(), anyList());
	}

	@Test
	void restartedSchedulerRecoversExpiredAndPendingTurnsFromTheDatabase() {
		UUID first = send(chat, "M1");
		UUID second = send(chat, "M2");
		transactions.claimNext(30).orElseThrow(); // Simulate process loss after the claim commits.
		db.update("UPDATE ai_reply_requests SET lease_until = now() - interval '1 second' WHERE user_message_id=?", first);

		var replacement = new AiReplyWorker(worker, requests, 2, 30, 50);
		try {
			replacement.start();
			await().atMost(6, TimeUnit.SECONDS).untilAsserted(() -> {
				assertEquals("LEASE_EXPIRED", error(first));
				assertEquals("COMPLETED", status(second));
				assertEquals(List.of(first, second, replyId(second)), events.committed);
			});
		} finally {
			replacement.stop();
		}
		verify(router).route(any(), argThat(m -> second.equals(m.getMessageId())), anyList());
	}

	@Test
	void slowRouterHoldsNoConnectionAndIndependentChatCanFinish() throws Exception {
		UUID first = send(chat, "M1");
		UUID other = conversation("USER_AI");
		CountDownLatch entered = new CountDownLatch(1);
		CountDownLatch release = new CountDownLatch(1);
		when(router.route(any(), any(), anyList())).thenAnswer(call -> {
			assertFalse(TransactionSynchronizationManager.isActualTransactionActive());
			assertFalse(TransactionSynchronizationManager.hasResource(pool));
			Message question = call.getArgument(1);
			if (first.equals(question.getMessageId())) {
				entered.countDown();
				assertTrue(release.await(15, TimeUnit.SECONDS));
			}
			return answer();
		});

		var slow = CompletableFuture.runAsync(() -> worker.processNext(30));
		try {
			assertTrue(entered.await(5, TimeUnit.SECONDS));
			assertEquals(0, pool.getHikariPoolMXBean().getActiveConnections());
			assertEquals("PROCESSING", status(first));
			UUID second = CompletableFuture.supplyAsync(() -> send(chat, "M2")).get(4, TimeUnit.SECONDS);
			UUID third = send(other, "other");
			worker.processNext(30);
			assertEquals("COMPLETED", status(third));
			assertEquals("PENDING", status(second));
			assertFalse(slow.isDone());
		} finally {
			release.countDown();
			slow.get(5, TimeUnit.SECONDS);
		}
		assertEquals("COMPLETED", status(first));
	}

	@Test
	void lockedHeadCannotBeSkippedWithinTheSameChat() {
		UUID first = send(chat, "M1");
		send(chat, "M2");
		UUID independent = send(conversation("USER_AI"), "independent");
		new TransactionTemplate(txManager).executeWithoutResult(tx -> {
			db.queryForObject("SELECT user_message_id FROM ai_reply_requests WHERE user_message_id=? FOR UPDATE",
					UUID.class, first);
			var concurrent = CompletableFuture.supplyAsync(() -> transactions.claimNext(30));
			AiReplyWork work = concurrent.orTimeout(4, TimeUnit.SECONDS).join().orElseThrow();
			assertEquals(independent, work.claim().userMessageId());
		});
	}

	@Test
	void sourceHistoryIncludesLegacyMessagesAndStopsAtTheQuestionEvenWithClockSkew() {
		db.update("""
				INSERT INTO messages(message_id, conversation_id, sender_user_id, sender_type, content, status, created_at)
				SELECT gen_random_uuid(), ?, ?, 'USER', 'old-' || i, 'SENT', now() + i * interval '1 minute'
				FROM generate_series(1, 25) AS i
				""", chat, user);
		UUID first = send(chat, "M1");
		UUID second = send(chat, "M2");
		db.update("UPDATE messages SET created_at = now() - interval '1 day' WHERE message_id=?", second);
		AiReplyWork work = transactions.claimNext(30).orElseThrow();
		assertEquals(20, work.messages().size());
		assertEquals("old-7", work.messages().get(0).getContent());
		assertEquals(first, work.question().getMessageId());
		assertTrue(work.messages().stream().noneMatch(m -> second.equals(m.getMessageId())));
		assertTrue(transactions.claimNext(30).isEmpty());
		transactions.complete(work, answer());
		assertEquals(second, transactions.claimNext(30).orElseThrow().question().getMessageId());
	}

	@Test
	void onlyTheWinnerCanPersistAnAnswerAndPublishItsEvent() throws Exception {
		UUID first = send(chat, "M1");
		AiReplyWork work = transactions.claimNext(30).orElseThrow();
		assertEquals(1, work.claim().attempt());
		var one = CompletableFuture.runAsync(() -> transactions.complete(work, answer()));
		var two = CompletableFuture.runAsync(() -> transactions.complete(work, answer()));
		CompletableFuture.allOf(one, two).get(6, TimeUnit.SECONDS);
		transactions.fail(work.claim(), "STALE_FAILURE");
		assertEquals("COMPLETED", status(first));
		assertEquals(2, count("messages"));
		assertEquals(1, count("ai_message_usage"));
		assertEquals(List.of(first, replyId(first)), events.committed);
	}

	@Test
	void staleAttemptCannotWriteEvenIfTheNewLeaseIsActive() {
		UUID first = send(chat, "M1");
		AiReplyWork stale = transactions.claimNext(30).orElseThrow();
		// Simulate a later generation of this claim, without issuing another provider call.
		db.update("UPDATE ai_reply_requests SET attempt = attempt + 1 WHERE user_message_id=?", first);
		transactions.complete(stale, answer());
		transactions.fail(stale.claim(), "STALE_FAILURE");
		assertEquals("PROCESSING", status(first));
		assertEquals(1, count("messages"));
		assertEquals(0, count("ai_message_usage"));
	}

	@Test
	void expiryDiscardsLateResultsBeforeAndAfterTheSweepAndUnblocksNextTurn() {
		UUID first = send(chat, "M1");
		UUID second = send(chat, "M2");
		AiReplyWork lost = transactions.claimNext(30).orElseThrow();
		db.update("UPDATE ai_reply_requests SET lease_until = now() - interval '1 second' WHERE user_message_id=?", first);
		transactions.complete(lost, answer());
		assertNull(replyId(first));
		assertEquals(1, requests.expireLeases());
		assertEquals(0, requests.expireLeases());
		transactions.complete(lost, answer());
		assertEquals("FAILED", status(first));
		assertEquals("LEASE_EXPIRED", error(first));
		worker.processNext(30);
		assertEquals("COMPLETED", status(second));
		assertNull(replyId(first));
		assertEquals(List.of(first, second, replyId(second)), events.committed);
		verify(router).route(any(), argThat(m -> second.equals(m.getMessageId())), anyList());
	}

	@Test
	void membershipIsCheckedBothBeforeRoutingAndBeforeSaving() {
		UUID first = send(chat, "M1");
		UUID second = send(chat, "M2");
		AiReplyWork work = transactions.claimNext(30).orElseThrow();
		db.update("DELETE FROM conversation_participants WHERE conversation_id=?", chat);
		transactions.complete(work, answer());
		worker.processNext(30);
		assertEquals("CONTEXT_CHANGED", error(first));
		assertEquals("QUESTION_UNAVAILABLE", error(second));
		assertEquals(2, count("messages"));
		verifyNoInteractions(router);
	}

	@Test
	void failedSuccessUsageRollsBackReplyLastMessageAndAfterCommitEvent() {
		UUID first = send(chat, "M1");
		// The test schema rejects a null model after the assistant INSERT.
		when(router.route(any(), any(), anyList())).thenReturn(AiRoutedResponse.builder()
				.content("discard me").source(AiAnswerSource.FAQ).provider("test").build());
		worker.processNext(30);
		assertEquals("FAILED", status(first));
		assertEquals("SAVE_FAILED", error(first));
		assertNull(replyId(first));
		assertEquals(1, count("messages"));
		assertEquals(first, db.queryForObject("SELECT last_message_id FROM conversations WHERE conversation_id=?",
				UUID.class, chat));
		assertEquals(List.of(first), events.committed);
		assertEquals("FAILED", db.queryForObject("SELECT status FROM ai_message_usage", String.class));
	}

	@Test
	void blankAndExceptionEndTheTurnWithoutAReplyOrAutomaticRetry() {
		UUID first = send(chat, "M1");
		UUID second = send(chat, "M2");
		when(router.route(any(), any(), anyList()))
				.thenReturn(AiRoutedResponse.builder().content("  ").build())
				.thenThrow(new IllegalStateException("private detail"));
		worker.processNext(30);
		worker.processNext(30);
		worker.processNext(30);
		verify(router, times(2)).route(any(), any(), anyList());
		assertEquals("EMPTY_REPLY", error(first));
		assertEquals("ROUTING_FAILED", error(second));
		assertEquals(List.of(first, second), events.committed);
		assertEquals(2, count("messages"));
		assertEquals(2, count("ai_message_usage"));
	}

	private UUID conversation(String type) {
		UUID id = UUID.randomUUID();
		db.update("INSERT INTO conversations (conversation_id, type, assistant_code) VALUES (?, ?, ?)",
				id, type, type.equals("USER_AI") ? "general" : null);
		db.update("INSERT INTO conversation_participants (conversation_id, user_id) VALUES (?, ?)", id, user);
		return id;
	}

	private UUID send(UUID conversation, String key) {
		return messages.sendMessage(user, conversation, key, key).getMessageId();
	}

	private AiRoutedResponse answer() {
		return AiRoutedResponse.builder().source(AiAnswerSource.AI).content("OK")
				.provider("fake").model("test-model").build();
	}

	private String status(UUID question) {
		return db.queryForObject("SELECT status FROM ai_reply_requests WHERE user_message_id=?", String.class, question);
	}

	private String error(UUID question) {
		return db.queryForObject("SELECT error_code FROM ai_reply_requests WHERE user_message_id=?", String.class, question);
	}

	private UUID replyId(UUID question) {
		return db.queryForObject("SELECT assistant_message_id FROM ai_reply_requests WHERE user_message_id=?", UUID.class, question);
	}

	private int count(String table) {
		return db.queryForObject("SELECT count(*) FROM " + table, Integer.class);
	}
}

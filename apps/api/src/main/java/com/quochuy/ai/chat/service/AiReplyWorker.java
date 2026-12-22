package com.quochuy.ai.chat.service;

import com.quochuy.ai.chat.mapper.AiReplyRequestMapper;
import jakarta.annotation.PreDestroy;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.event.EventListener;
import org.springframework.scheduling.concurrent.CustomizableThreadFactory;
import org.springframework.stereotype.Component;
import org.springframework.util.Assert;

import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;

/**
 * Each task claims work only when its thread is free. Pending work lives in
 * PostgreSQL.
 */
@Component
@ConditionalOnProperty(name = "app.ai.reply.enabled", matchIfMissing = true)
@Slf4j
public class AiReplyWorker {
	private final AiChatService chat;
	private final AiReplyRequestMapper requests;
	private final int workers;
	private final int leaseSeconds;
	private final long pollMs;
	private final ScheduledExecutorService executor;

	public AiReplyWorker(AiChatService chat, AiReplyRequestMapper requests,
			@Value("${app.ai.reply.workers:2}") int workers,
			@Value("${app.ai.reply.lease.seconds:120}") int leaseSeconds,
			@Value("${app.ai.reply.poll.ms:500}") long pollMs) {
		Assert.isTrue(workers > 0 && leaseSeconds > 0 && pollMs > 0, "AI worker settings must be positive");
		this.chat = chat;
		this.requests = requests;
		this.workers = workers;
		this.leaseSeconds = leaseSeconds;
		this.pollMs = pollMs;
		// One extra thread keeps recovering expired attempts even when all router calls
		// block.
		CustomizableThreadFactory threads = new CustomizableThreadFactory("ai-reply-");
		threads.setDaemon(true);
		this.executor = Executors.newScheduledThreadPool(workers + 1, threads);
	}

	@EventListener(ApplicationReadyEvent.class)
	public void start() {
		executor.scheduleWithFixedDelay(
				() -> runSafely("expire", this::expire),
				0,
				1,
				TimeUnit.SECONDS);
		// executor.scheduleWithFixedDelay(
		// new Runnable() {
		// @Override
		// public void run() {
		// runSafely("expire", AiReplyWorker.this::expire);
		// }
		// },
		// 0,
		// 1,
		// TimeUnit.SECONDS);
		for (int i = 0; i < workers; i++) {
			executor.scheduleWithFixedDelay(
					() -> runSafely("poll", () -> chat.processNext(leaseSeconds)),
					0, pollMs, TimeUnit.MILLISECONDS);
		}
	}

	private void expire() {
		int expired = requests.expireLeases();
		if (expired > 0) {
			log.warn("AI requests marked LEASE_EXPIRED count={}", expired);
		}
	}

	private void runSafely(String operation, Runnable task) {
		try {
			task.run();
		} catch (RuntimeException ex) {
			// Escaping this method would suppress all subsequent executions of this
			// periodic task.
			log.error("AI worker operation={} exception={}", operation, ex.getClass().getSimpleName());
		}
	}

	@PreDestroy
	public void stop() {
		executor.shutdownNow();
		try {
			if (!executor.awaitTermination(5, TimeUnit.SECONDS)) {
				log.warn("AI workers still active during shutdown");
			}
		} catch (InterruptedException ex) {
			Thread.currentThread().interrupt();
		}
	}
}

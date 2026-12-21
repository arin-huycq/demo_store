package com.quochuy.chatbot;

import com.quochuy.chatbot.v1.*;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Files;
import java.nio.file.Path;

import static org.junit.jupiter.api.Assertions.*;

class Rpc01IT {
	
	@Test
	void javaAndPythonReadSameContract(
			@TempDir Path directory
	) throws Exception {
		
		GenerateReplyRequest request =
				GenerateReplyRequest.newBuilder()
						.setRequestId(
								"11111111-1111-4111-8111-111111111111"
						)
						.setAttempt(1)
						.setConversationId(
								"22222222-2222-4222-8222-222222222222"
						)
						.setAssistantCode("general")
						.setQuestion("Gỗ sồi có đặc điểm gì?")
						.setRoutingMode(RoutingMode.GENERAL_ONLY)
						.build();
		
		Files.write(
				directory.resolve("request.bin"),
				request.toByteArray()
		);
		
		Process process = new ProcessBuilder(
				"uv", "run", "--locked", "python",
				"tests/rpc01_reply.py",
				directory.toAbsolutePath().toString()
		)
				.directory(Path.of("../chatbot").toFile())
				.inheritIO()
				.start();
		
		assertEquals(0, process.waitFor());
		
		GenerateReplyResponse response =
				GenerateReplyResponse.parseFrom(
						Files.readAllBytes(
								directory.resolve("response.bin")
						)
				);
		
		assertEquals(request.getRequestId(), response.getRequestId());
		assertEquals(request.getAttempt(), response.getAttempt());
		assertEquals("Gỗ sồi có vân rõ.", response.getContent());
		assertEquals(AnswerSource.GENERAL, response.getSource());
		assertEquals(1, response.getUsageCount());
		
		ModelUsage usage = response.getUsage(0);
		
		assertEquals("test-double", usage.getProvider());
		assertEquals("demo-model", usage.getModel());
		assertFalse(usage.hasPromptTokens());
		
		GenerateReplyResponse zeroResponse =
				GenerateReplyResponse.parseFrom(
						Files.readAllBytes(
								directory.resolve("response_zero.bin")
						)
				);
		
		ModelUsage zeroUsage = zeroResponse.getUsage(0);
		
		assertTrue(zeroUsage.hasPromptTokens());
		assertEquals(0, zeroUsage.getPromptTokens());
	}
}
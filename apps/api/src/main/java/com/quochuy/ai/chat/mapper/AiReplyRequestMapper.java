package com.quochuy.ai.chat.mapper;

import com.quochuy.ai.chat.model.AiReplyClaim;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import java.util.UUID;

@Mapper
public interface AiReplyRequestMapper {
	int enqueue(@Param("messageId") UUID messageId, @Param("conversationId") UUID conversationId);

	AiReplyClaim claimNext(@Param("leaseSeconds") int leaseSeconds);

	UUID lockActive(@Param("claim") AiReplyClaim claim);

	String lockEligibleQuestion(@Param("claim") AiReplyClaim claim, @Param("senderId") UUID senderId);

	int complete(@Param("claim") AiReplyClaim claim, @Param("replyId") UUID replyId);

	int fail(@Param("claim") AiReplyClaim claim, @Param("code") String code);

	int expireLeases();
}

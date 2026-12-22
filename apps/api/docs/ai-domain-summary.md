# AI Domain Summary

This module owns the AI reply pipeline for `USER_AI` conversations and the
RAG document pipeline used by that reply flow.

## Runtime Reply Flow

See the [BE-01 walkthrough, schema and PowerShell tests](../../../specs/chatbot-python/be-01.md).

1. `MessageService` saves a new USER message and a `PENDING` request in one transaction for `USER_AI` only.
2. `AiReplyWorker` polls PostgreSQL after startup. `AiReplyTransactions.claimNext` claims the earliest outstanding turn per conversation, checks membership and reads up to 20 USER messages ending with the question.
3. `AiChatService.processNext` calls `AiResponseRouter` after the claim commits. The router checks these sources in order.
   - FAQ rule match
   - reusable answer cache
   - business facts
   - RAG document context
   - general LLM fallback
4. `AiReplyTransactions.complete` checks the attempt, lease, conversation and sender again. `AiMessageCommandService` stores the assistant message in that transaction. The cache write, success usage and `COMPLETED` transition commit together. Realtime listeners run after commit.
5. Failed and expired attempts end in `FAILED` without a reply or automatic replay. A separate sweep expires abandoned work. The default lease is 120 seconds.

## RAG Import Flow

1. `RagAdminController` receives an admin upload.
2. `RagImportService` creates an import job.
3. `DocumentStorageService` stores the uploaded file.
4. One `DocumentTextExtractor` is selected by mime type or file name.
5. The extracted text is chunked by `TextChunker`.
6. `EmbeddingService` generates a vector for each chunk.
7. RAG document and chunk rows are written through MyBatis mappers.

## Package Roles

- `ai.chat` coordinates durable reply requests and assistant messages.
- `ai.cache`: reusable answer cache for safe, generic questions.
- `ai.faq`: deterministic FAQ matching before LLM/RAG.
- `ai.business`: business fact classification and prompt input.
- `ai.prompt`: builds provider prompts from conversation history and context.
- `ai.general`: general LLM fallback.
- `ai.rag`: RAG import, retrieval, answer generation, and document handling.
- `ai.embedding`: shared embedding provider for import and retrieval.
- `ai.shared`: DTOs shared across multiple AI subdomains.

## Design Notes

- Keep MyBatis mappers as interfaces.
- Keep `DocumentTextExtractor` as an interface because multiple extractors are
  loaded as a list and selected at runtime.
- Prefer concrete service classes when there is only one implementation and no
  clear provider boundary.
- `AiResponseRouter` should remain the only place that decides answer source
  priority. Other services should gather data or execute a chosen path.

## Historical flow before BE-01

The diagram below describes the earlier event-based worker. See the [current sequence](../../../specs/chatbot-python/be-01.md) for the transaction boundaries.
![img.png](img.png)

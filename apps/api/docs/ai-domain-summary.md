# AI Domain Summary

Spring currently owns AI replies for `USER_AI` conversations and the RAG document pipeline. The [three-milestone plan](../../../specs/chatbot-python/tasks.md) moves AI routing to Python in the first Spring integration.

## Current runtime reply flow (BE-01)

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

## Planned Spring integration (FULL)

The [milestone 1 design](../../../specs/chatbot-python/moc-1-python-ai.md#hien-trang) maps Java responsibilities to Python modules. The standalone tests use the [same request fields and history boundaries](../../../specs/chatbot-python/moc-1-python-ai.md#du-lieu-rpc) that the Java client will send.

In [milestone 2](../../../specs/chatbot-python/tasks.md#moc-2), [AiChatService.processNext](../src/main/java/com/quochuy/ai/chat/service/AiChatService.java#L34) will choose the existing Java path or a single `GenerateReply(FULL)` call for a turn. The Python path bypasses all Java source selection, embedding, prompt building and model calls.

- Build the [request](../../../docs/contracts/chatbot-v1.md#generate-reply) from `AiReplyWork` after the claim commits. Use the saved question ID and attempt, the assistant code and up to 19 earlier USER messages. Keep the original claim for completion or failure.
- Validate response ID, attempt, source, content and every usage entry. Python owns its cache and per-operation usage. Spring checks the active claim and permissions again, stores the chat result and publishes after commit. Adapt the current single-usage write for FULL.
- On failure, record a sanitized error for the active attempt. Switching back to Java affects new turns only. Recheck the [transaction and concurrency guarantees](../../../specs/chatbot-python/requirements.md#acceptance) with a delayed RPC.

## Current RAG import flow

1. `RagAdminController` receives an admin upload.
2. `RagImportService` creates an import job.
3. `DocumentStorageService` stores the uploaded file.
4. One `DocumentTextExtractor` is selected by mime type or file name.
5. The extracted text is chunked by `TextChunker`.
6. `EmbeddingService` generates a vector for each chunk.
7. RAG document and chunk rows are written through MyBatis mappers.

## Current package roles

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
- For a Java turn, `AiResponseRouter` owns source priority. For a FULL turn, the Python router owns it.

## Historical flow before BE-01

The diagram below describes the earlier event-based worker. See the [current sequence](../../../specs/chatbot-python/be-01.md) for the transaction boundaries.
![img.png](img.png)

# Demo Store architecture

The active frontend in this checkout is React 18 with TypeScript, React Router, TanStack Query and Vite. Spring Boot on Java 17 serves the API and owns the current AI reply pipeline. Start with the [local setup](../README.md#local-development) or the [working agreement](../AGENTS.md).

## Local request flow

```mermaid
flowchart LR
    U["Browser"] --> W["React via Vite :3000"]
    W -->|"/api/backend, OAuth, /ws"| A["Spring Boot :8080"]
    A --> D["PostgreSQL"]
    A --> R["Redis"]
    A -.->|"optional STOMP relay or AMQP events"| Q["RabbitMQ"]
    A -->|"product revalidation callback"| W
    A -->|"AI generation and embeddings"| M["Model provider"]
```

- [Web](../apps/web/AGENTS.md) starts in [main.tsx](../apps/web/src/main.tsx). [App.tsx](../apps/web/src/App.tsx) defines the routes. The browser uses [api.ts](../apps/web/src/api.ts) for API requests and cookie-based refresh. The [Vite proxy](../apps/web/vite.config.ts) forwards API, OAuth and WebSocket traffic to Spring.
- The [web middleware](../apps/web/server/store-middleware.ts) handles logout, product image upload and `POST /api/revalidate/products`. The Spring variable `NEXT_REVALIDATE_PRODUCTS_URL` still names this callback after the React migration.
- [Spring Boot](../apps/api/AGENTS.md) handles login, Google OAuth, access and refresh tokens, authorization, catalog, reviews, favorites, admin operations, carts, orders and payments. MyBatis maps requests to SQL in [the mapper directory](../apps/api/src/main/resources/mapper/).
- PostgreSQL runs separately from [infrastructure Compose](../infra/docker-compose.infra.yml). It stores business data and supports product search and RAG retrieval with full-text search and pgvector. Redis caches [user authentication state](../apps/api/src/main/java/com/quochuy/redis/service/AuthStateCache.java). In the dev profile, `WS_RELAY_ENABLED` and `CHAT_RABBIT_EVENTS_ENABLED` independently enable the STOMP relay and AMQP chat events. Both default to off.

## Flows worth checking across apps

| Task | Trace |
| --- | --- |
| Cart counts | [cart.tsx](../apps/web/src/cart.tsx) reads separate endpoints for the badge and details. Compare the two statements in [CartMapper.xml](../apps/api/src/main/resources/mapper/CartMapper.xml) using the [same test account](known-issues.md). |
| Checkout | React creates an order and opens checkout. Spring creates the Stripe session. Webhook delivery and verification after the browser redirect are independent checks. See the [local runbook](runbooks/stripe-local.md). |
| Chat | The browser uses HTTP for messages and SockJS/STOMP for updates. Spring saves each new `USER_AI` question and its request together. Workers claim requests in order per conversation, release the connection before routing and save each valid reply in a separate transaction. See [BE-01](../specs/chatbot-python/be-01.md) and the [AI and RAG flow](../apps/api/docs/ai-domain-summary.md). |

## Target Python chatbot architecture

Spring currently runs the Java router after the BE-01 claim transaction commits. The [standalone Python server](../apps/chatbot/README.md#py-01) accepts `FULL` with a separate `chatbot_db` and an in-process Ollama API mock by default.

The [three milestones](../specs/chatbot-python/tasks.md) implement the [direct FULL decision](decisions/0001-grpc-chat.md).

1. Build and test the [Python AI service](../specs/chatbot-python/moc-1-python-ai.md) independently for FAQ, CACHE, BUSINESS, RAG and GENERAL. Reuse its [test cases and measurements](../specs/chatbot-python/moc-1-python-ai.md#kiem-thu) when integrating Spring.
2. For each turn assigned to Python, `AiChatService` calls [GenerateReply with FULL](contracts/chatbot-v1.md#generate-reply) after the claim commits. The call bypasses the Java AI router. Python selects the source, builds prompts and calls providers as needed. Spring keeps authorization, store data, chat history, [durable processing](decisions/0002-ai-reply-queue.md) and realtime delivery. Verify the chat page, widget, reload and failure cases.
3. Transfer AI data and document ingestion to Python. Verify deployment, performance and rollback before removing the old Java AI path. Keep one active router per turn and never replay a failed Python request through Java.

See the [request flow and ownership table](../specs/chatbot-python/architecture-evolution.md#full). Milestone 2 also adds a reverse RPC to Spring for authorized order data. Streaming and [RabbitMQ jobs for large documents](contracts/chatbot-v1.md#document-jobs) are separate extensions.

## Deployment context

The previous deployment design uses Nginx for public HTTPS, Docker Compose on EC2 and a private PostgreSQL RDS database. [Deployment notes](deployment.md) and the [Nginx example](../infra/nginx.md) describe the earlier setup. The checked-in [Nginx template](../infra/nginx/app.conf.template) sends `/api/backend/` and `/ws` to backend nodes.

The [web Dockerfile](../apps/web/Dockerfile) still copies Next.js `.next/standalone` and `.next/static`. The current [web build](../apps/web/package.json) produces Vite `dist/`. A local build alone does not verify the container or the [deployment workflow](../.github/workflows/deploy.yml). The previous frontend is kept in `apps/web-nextjs-backup/`.

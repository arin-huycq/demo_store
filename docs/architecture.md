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

The [accepted design](../specs/chatbot-python/requirements.md) moves AI routing, FAQ, answer caching, prompts, model calls, RAG retrieval and ingestion to Python in stages. Spring keeps authorization, store data, chat history and realtime delivery. The [internal contract](contracts/chatbot-v1.md) uses gRPC for replies and RabbitMQ for document jobs and result events. The first integration exercises GENERAL with a fake provider.

The [standalone Python server](../apps/chatbot/README.md#py-01) uses a fake provider. Spring still routes answers locally at BE-01. [BE-02](../specs/chatbot-python/tasks.md#be-02) adds the Spring client for GENERAL. INT-01 will exercise the full UI path. See the [migration diagrams](../specs/chatbot-python/architecture-evolution.md) and the decisions on [service communication](decisions/0001-grpc-chat.md) and [durable processing](decisions/0002-ai-reply-queue.md).

## Deployment context

The previous deployment design uses Nginx for public HTTPS, Docker Compose on EC2 and a private PostgreSQL RDS database. [Deployment notes](deployment.md) and the [Nginx example](../infra/nginx.md) describe the earlier setup. The checked-in [Nginx template](../infra/nginx/app.conf.template) sends `/api/backend/` and `/ws` to backend nodes.

The [web Dockerfile](../apps/web/Dockerfile) still copies Next.js `.next/standalone` and `.next/static`. The current [web build](../apps/web/package.json) produces Vite `dist/`. A local build alone does not verify the container or the [deployment workflow](../.github/workflows/deploy.yml). The previous frontend is kept in `apps/web-nextjs-backup/`.

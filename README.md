# Demo Store

Demo Store is an e-commerce application with a React storefront and a Spring Boot API. PostgreSQL stores orders, chat messages and pending AI requests. Redis supports session state. RabbitMQ can relay realtime events. The Python gRPC service runs independently with a fake provider. The application currently routes chat requests in Java.

## Repository Layout

```text
apps/
  web/                # React/Vite frontend
  api/                # Spring Boot API
  chatbot/            # standalone Python gRPC server with a fake provider
  contracts/proto/    # shared gRPC schema for Java and Python
  web-nextjs-backup/  # previous Next.js frontend
deploy/               # environment templates
infra/                # Compose, Nginx, and AWS notes
docs/                 # architecture, deployment, database, and known issues
specs/                # feature requirements and acceptance criteria
```

## Documentation

- [Contributing, reviewing and verifying changes](CONTRIBUTING.md)
- [Repository guidance for coding agents](AGENTS.md)
- [Known issues](docs/known-issues.md)
- [Stripe local runbook](docs/runbooks/stripe-local.md) and [acceptance criteria](specs/stripe-local/requirements.md)
- [Architecture](docs/architecture.md), [chatbot requirements](specs/chatbot-python/requirements.md) and [current and planned chat flows](specs/chatbot-python/architecture-evolution.md)
- [Three-milestone chatbot roadmap](specs/chatbot-python/tasks.md) · [Milestone 1 Python AI design](specs/chatbot-python/moc-1-python-ai.md) · [Acceptance criteria](specs/chatbot-python/requirements.md#acceptance) · [Reply worker and verification](specs/chatbot-python/be-01.md) · [gRPC contract](docs/contracts/chatbot-v1.md#generate-reply)
- Architecture decisions for [chat transport](docs/decisions/0001-grpc-chat.md) and [durable reply processing](docs/decisions/0002-ai-reply-queue.md)
- [Deployment notes for the previous setup](docs/deployment.md)
- [Database migration](docs/database-migration.md)
- [Nginx reverse proxy](infra/nginx.md)
- [AWS RDS notes](infra/aws-rds-notes.md)

## Local Development

Use JDK 17, Docker Compose, and a Node.js version that matches `^20.19.0 || >=22.12.0` in `apps/web/package.json`.

### PostgreSQL, Redis, and RabbitMQ

Prepare a development PostgreSQL database with the Store schema and test data. PostgreSQL runs separately from the infrastructure Compose file. Install the `vector` extension if the schema includes the RAG tables. [Database restore notes](docs/database-migration.md)

Before starting the BE-01 API, [inspect the chat schema](apps/api/docs/chat-schema.md) on a development copy. Apply the [AI reply request migration](apps/api/src/main/resources/db/be01-ai-reply-requests.sql) only if the table is missing and its dependencies exist. The worker starts automatically and can process pending requests. See the [isolated test instructions](specs/chatbot-python/be-01.md#powershell).

From the repository root, copy `deploy/infra.example.env` to `deploy/infra.env` on first setup and set local RabbitMQ credentials in `RABBITMQ_STOMP_LOGIN` and `RABBITMQ_STOMP_PASSCODE`. Set `SPRING_DATA_REDIS_PASSWORD` if you want Redis to require authentication. Start both services.

```powershell
docker compose --env-file deploy/infra.env -f infra/docker-compose.infra.yml up -d redis rabbitmq
docker compose --env-file deploy/infra.env -f infra/docker-compose.infra.yml ps
```

### API

Set these environment variables in the API terminal. Compose reads its `--env-file` separately.

| Service | Variables |
| --- | --- |
| PostgreSQL | `SPRING_DATASOURCE_URL` (for example, `jdbc:postgresql://localhost:5432/store?prepareThreshold=0`), `SPRING_DATASOURCE_USERNAME`, `SPRING_DATASOURCE_PASSWORD` |
| Redis | `SPRING_DATA_REDIS_HOST` and `SPRING_DATA_REDIS_PORT` default to `localhost` and `6379`. Match `SPRING_DATA_REDIS_PASSWORD` to Compose when configured. |
| RabbitMQ | Set `RABBITMQ_STOMP_LOGIN` and `RABBITMQ_STOMP_PASSCODE` to match Compose. AMQP and STOMP default to `localhost:5672` and `localhost:61613`. Set `RABBITMQ_AMQP_PORT` and `RABBITMQ_STOMP_PORT` if you changed those ports. |

Set `WS_RELAY_ENABLED=true` for the RabbitMQ STOMP relay and `CHAT_RABBIT_EVENTS_ENABLED=true` for chat events over AMQP. Both switches default to off in the `dev` profile.

```powershell
Set-Location apps/api
$env:FRONTEND_URL = 'http://localhost:3000'
$env:NEXT_REVALIDATE_PRODUCTS_URL = 'http://localhost:3000/api/revalidate/products'
.\mvnw.cmd '-Dspring-boot.run.profiles=dev' spring-boot:run
```

The API listens on port 8080 by default. Check `http://localhost:8080/health` after startup.

### Web

In a second terminal at the repo root, install dependencies from the lockfile and start Vite.

```powershell
Set-Location apps/web
npm.cmd ci
npm.cmd run dev
```

Open `http://localhost:3000`. Vite proxies `/api/backend`, OAuth, and `/ws` to `http://127.0.0.1:8080`. To override the target or port, copy `apps/web/.env.example` to `apps/web/.env` and set `STORE_BACKEND_URL` or `STORE_PORT`. Keep `FRONTEND_URL` and `NEXT_REVALIDATE_PRODUCTS_URL` in sync with the web origin.

Keep credentials in local environment variables or ignored local files. Configure Google OAuth, Stripe, Supabase uploads, and Gemini only for the integrations you need to exercise.

### Standalone Python chatbot

The [local gRPC service](apps/chatbot/README.md#py-01) uses Python 3.12, uv and a fake provider on loopback. The sample client calls `GenerateReply(FULL)` with synthetic paint store data. See the [isolated PostgreSQL and pgvector tests](apps/chatbot/README.md). Spring integration is [milestone 2](specs/chatbot-python/tasks.md#moc-2).

### Build and test

Run each command from its app directory. On macOS or Linux, use `npm` and `./mvnw` in place of `npm.cmd` and `.\mvnw.cmd`.

| Directory | PowerShell command | Purpose |
| --- | --- | --- |
| `apps/web` | `npm.cmd run check` | TypeScript check |
| `apps/web` | `npm.cmd run build` | TypeScript check and Vite build into `dist/` |
| `apps/api` | `.\mvnw.cmd clean package -DskipTests` | Package the API as in the CI workflow |
| `apps/api` | `.\mvnw.cmd test` | Run the Maven test phase, including the Spring context test. Run [Be01IT](specs/chatbot-python/be-01.md#powershell) separately. |
| `apps/chatbot` | `uv run --locked pytest -q` | Run the Python suite with fake data |

`apps/web/package.json` has no test script. Use `npm.cmd run preview` after building for browser smoke checks. Stop the Vite dev server first because preview uses the same port.

Use an isolated development configuration with dummy values for both `GEMINI_API_KEY` and `GEMINI_EMBEDDING_API_KEY` for the API test. `StoreApplicationTests` prints the configured Gemini API key properties to its test log.

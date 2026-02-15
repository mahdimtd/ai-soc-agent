# Local Langfuse for AI_SOC_Agent

This folder contains a local Langfuse v3 Docker Compose stack.

## 1) Start Langfuse locally

```bash
cd src/langfuse
cp .env.example .env
```

Generate secure values and paste them into `src/langfuse/.env`:

```bash
openssl rand -base64 32   # NEXTAUTH_SECRET
openssl rand -base64 32   # SALT
openssl rand -hex 32      # ENCRYPTION_KEY (must be 64 hex chars)
```

Then run:

```bash
docker compose --env-file .env up -d
```

Wait until `langfuse-web` is ready, then open:

- `http://localhost:3000` (Langfuse UI)

## 2) Create project API keys (if not bootstrapped)

In Langfuse UI, create a project and generate API keys:

- `public key` (`pk-lf-...`)
- `secret key` (`sk-lf-...`)

## 3) Point this app to local Langfuse

Set these values in project-root `.env`:

```dotenv
LANGFUSE_HOST=http://localhost:3000
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
LANGFUSE_TIMEOUT=15
```

## 4) Run dashboard with tracing

```bash
uv run streamlit run dashboard.py
```

`dashboard.py` is instrumented to emit traces per consumed alert and flush after each report.

## 5) Stop local Langfuse

```bash
cd src/langfuse
docker compose down
```

Use `docker compose down -v` only if you want to remove local Langfuse data volumes.

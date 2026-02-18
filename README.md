# AI SOC Agent

<p align="center">
  <img src="img/logo.jpg" alt="AI SOC Agent Logo" width="170" />
</p>

![Python](https://img.shields.io/badge/Python-3.11%2B-blue.svg)
![Kafka](https://img.shields.io/badge/Kafka-2.12%2B-red.svg)
![LangGraph](https://img.shields.io/badge/LangGraph-1.x-orange.svg)
![Elasticsearch](https://img.shields.io/badge/Elasticsearch-8.x-green.svg)
![MCP](https://img.shields.io/badge/MCP-Model%20Context%20Protocol-blueviolet.svg)
![Ollama](https://img.shields.io/badge/Ollama-LLM-black.svg)

AI SOC Agent is a Kafka-driven SOC pipeline that consumes Elasticsearch security alerts, triages them with LLM agents, optionally enriches them with Elasticsearch context via MCP, and produces a final analyst report.

## Table of Contents
- [Overview](#overview)
- [Architecture](#architecture)
- [How It Works](#how-it-works)
- [Repository Structure](#repository-structure)
- [Prerequisites](#prerequisites)
- [Quick Start (uv)](#quick-start-uv)
- [Configuration](#configuration)
- [Run Options](#run-options)
- [Infrastructure Stack (Optional)](#infrastructure-stack-optional)
- [Testing](#testing)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [License](#license)

## Overview
- Recommended app runtime is the Streamlit dashboard (`dashboard.py`).
- Dashboard consumes alerts from Kafka topic `KAFKA_ALERTS_TOPIC` and renders them live.
- For each alert, `ReportAgent` generates a streaming AI SOC analysis report.
- Advanced backend pipeline (`main.py`) still exists for full triage/search/report orchestration.

## Architecture
![Flow Diagram](img/flow.png)

## How It Works
1. `dashboard.py` starts a Streamlit UI and creates a Kafka consumer.
2. New alerts are polled from Kafka and shown in the dashboard.
3. `ReportAgent` receives raw alert JSON and streams report tokens to the UI in real time.
4. Analysts can inspect both raw alert payload and generated AI report in one place.

Note: The full LangGraph pipeline (`triage -> search -> report`) remains available in backend runner files, but dashboard mode is the recommended way to run the app.

## Repository Structure
```text
.
├── dashboard.py                     # Recommended Streamlit app runtime
├── main.py                          # Advanced backend runtime (LangGraph pipeline)
├── src/
│   ├── config/settings.py           # Env-backed app settings
│   ├── consumers/                   # Kafka consumer logic
│   ├── soc_agents/                  # Triage/Search/Report agents + graph
│   ├── prompts/                     # YAML prompts for each agent
│   └── utils/                       # Logging, exceptions, prompt loader
├── infrastructure/                  # ELK + Kafka + Nginx compose stack
├── test/                            # Script-style integration checks
├── img/
│   ├── flow.png                     # System flow diagram
│   └── logo.jpg                     # Project logo
└── ...
```

## Prerequisites
- Python `>=3.11`
- `uv` installed: https://docs.astral.sh/uv/
- `streamlit` installed in environment
- Kafka reachable from this host
- Ollama-compatible endpoint hosting model `qwen2.5:32b-instruct`
- System libs for Kafka client (`librdkafka`) on Linux

Optional:
- Langfuse credentials for tracing
- Elasticsearch reachable from this host
- Docker + Docker Compose for full local lab stack under `infrastructure/`

## Quick Start (uv)
1. Clone and enter the project:
```bash
git clone <YOUR_REPO_URL>
cd AI_SOC_Agent
```

2. Install dependencies with lockfile:
```bash
uv sync --frozen
```

3. Install Streamlit (if it is not already installed):
```bash
uv pip install streamlit
```

4. Create `.env` from the root template:
```bash
cp env.example .env
```
Then update values for your environment.

5. Run the dashboard app:
```bash
uv run streamlit run dashboard.py
```

Expected behavior:
- Streamlit starts locally (usually `http://localhost:8501`)
- Dashboard waits for incoming Kafka alerts
- Each new alert appears in UI, then AI report is streamed live

## Configuration
The application reads environment values from `.env` (`dotenv` + Pydantic settings).
Start from the root template file:
```bash
cp env.example .env
```

### Required Variables (Dashboard Runtime)
| Variable | Required | Description |
|---|---|---|
| `KAFKA_BOOTSTRAP_SERVERS` | Yes | Kafka bootstrap address (example: `localhost:9095`) |
| `KAFKA_SECURITY_PROTOCOL` | Yes | `PLAINTEXT`, `SSL`, or `SASL_SSL` |
| `KAFKA_ALERTS_TOPIC` | Yes | Source topic for alerts |
| `Amin_RAAY_API_BASE` | Yes | LLM API base URL used by agents (note exact key casing) |

### Common Optional Variables
| Variable | Default | Description |
|---|---|---|
| `KAFKA_GROUP_ID` | Generated dynamically | Consumer group id |
| `KAFKA_AUTO_OFFSET_RESET` | `latest` | Kafka offset behavior |
| `KAFKA_SSL_CA_LOCATION` | empty | CA cert path for SSL |
| `KAFKA_SSL_CERT_LOCATION` | empty | Client certificate path |
| `KAFKA_SSL_KEY_LOCATION` | empty | Client key path |
| `LOG_LEVEL` | `INFO` | Logger level |
| `LOG_FORMAT` | `json` | `json` or `console` |
| `ENVIRONMENT` | `development` | `development`, `staging`, `production` |
| `METRICS_ENABLED` | `true` | Enable Prometheus exporter |
| `METRICS_PORT` | `9090` | Metrics endpoint port |
| `LANGFUSE_TIMEOUT` | `15` | Langfuse client timeout |

### SSL Variables (Required when using `SSL`/`SASL_SSL`)
| Variable | Description |
|---|---|
| `KAFKA_SSL_CA_LOCATION` | CA cert path |
| `KAFKA_SSL_CERT_LOCATION` | Client cert path |
| `KAFKA_SSL_KEY_LOCATION` | Client key path |

### Additional Variables (Only for full backend search pipeline)
| Variable | Description |
|---|---|
| `ES_URL` | Elasticsearch URL used by SearchAgent (preferred) |
| `ES_HOST2` | Backward-compatible Elasticsearch URL alias |
| `ES_API_KEY` | Elasticsearch API key (preferred auth method) |
| `ES_USERNAME2` | Elasticsearch username (fallback auth) |
| `ES_PASSWORD2` | Elasticsearch password (fallback auth) |
| `ES_SSL_SKIP_VERIFY` | Set `true` for self-signed certificates |
| `ELASTIC_MCP_DOCKER_IMAGE` | Docker image used for official Elastic MCP server (default: `docker.elastic.co/mcp/elasticsearch:0.4.6`) |
| `ELASTIC_MCP_SOURCE_IMAGE` | Fallback source image used for auto-setup/retag |
| `ELASTIC_MCP_AUTO_PULL` | If `true` (default), SearchAgent auto-pulls/prepares image when missing |
| `ELASTIC_MCP_ENFORCE_LOCAL_IMAGE` | If `true`, app fails fast when image is missing locally (strict offline mode) |
Use `env.example` in the project root as the full template.

### Production Note (No Internet at Runtime)
SearchAgent now uses the official Elastic MCP Docker server.  
For production/offline runtime, preload the image once during deployment:

```bash
bash scripts/setup_elastic_mcp_image.sh
```

By default this keeps a single canonical local image tag (`docker.elastic.co/mcp/elasticsearch:0.4.6`).

If you want a custom local alias/tag:
```bash
bash scripts/setup_elastic_mcp_image.sh docker.elastic.co/mcp/elasticsearch:0.4.6 ai-soc-elastic-mcp:0.4.6
```
Then set `ELASTIC_MCP_DOCKER_IMAGE=ai-soc-elastic-mcp:0.4.6`.

## Run Options
### 1) Dashboard app (recommended)
```bash
uv run streamlit run dashboard.py
```
This is the recommended analyst-facing runtime.

### 1b) Web UI (HTML/CSS/JS + FastAPI)
```bash
uv run uvicorn web_ui_server:app --host 0.0.0.0 --port 8088
```
Then open: `http://localhost:8088`

### 2) Full backend pipeline (advanced/optional)
```bash
uv run python main.py
```
Use this when you specifically want the backend LangGraph flow (`triage -> search -> report`) in terminal mode.

### 3) CLI utilities (advanced/optional)
```bash
uv run python src/kafka.py check-config
uv run python src/kafka.py test-connection --topic <TOPIC_NAME>
uv run python src/kafka.py consume-alerts
```
Note: `consume-alerts` in this CLI currently runs with `enable_agent=False` (debug/no AI analysis).

## Infrastructure Stack (Optional)
For a local ELK + Kafka lab:

1. Configure:
```bash
cd infrastructure
cp .env.example .env
```

2. Start stack:
```bash
docker compose \
  -f network.yml \
  -f kafka-stack.yml \
  -f elk-stack.yml \
  -f nginx-stack.yml \
  up -d
```

3. Create Kafka Connect connector (example is documented in `infrastructure/README.md`).

## Testing
Current `test/` directory contains script-style checks that require external services/endpoints.

Examples:
```bash
uv run python test/mcp_tset.py
uv run python test/chatollama_test.py
uv run python test/langfuse_test.py
```

There is no stable offline unit-test suite in this repository yet.

## Troubleshooting
- `ModuleNotFoundError: streamlit`: run `uv pip install streamlit`.
- `Missing required Elasticsearch env vars`: set `ES_URL` (or `ES_HOST2`) and auth (`ES_API_KEY` or username/password vars).
- `Prompt file not found`: verify files under `src/prompts/` were not moved.
- SSL file validation error: confirm paths in `KAFKA_SSL_*` exist.
- No alerts consumed: verify topic name and producer path.
- Docker image not found for MCP: enable `ELASTIC_MCP_AUTO_PULL=true` (default) or run `bash scripts/setup_elastic_mcp_image.sh` and ensure `ELASTIC_MCP_DOCKER_IMAGE` points to an existing local/remote image.
- Metrics port conflict: change `METRICS_PORT`.

## Contributing
1. Fork the repo.
2. Create a branch (`feature/<name>`).
3. Commit focused changes with clear messages.
4. Open a PR with:
   - problem statement
   - approach
   - test evidence

## License
A root `LICENSE` file is not currently present in this repository. Add one before publishing under an explicit license.

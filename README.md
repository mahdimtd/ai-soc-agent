# AI SOC Agent

<p align="center">
  <img src="logo.jpg" alt="AI SOC Agent Logo" width="170" />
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
- [Run Modes](#run-modes)
- [Infrastructure Stack (Optional)](#infrastructure-stack-optional)
- [Testing](#testing)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [License](#license)

## Overview
- Ingests alerts from Kafka topic `KAFKA_ALERTS_TOPIC`.
- Extracts alert identifier (for traceability).
- Runs a LangGraph pipeline:
  - `TriageAgent`: decide if extra context is needed.
  - `SearchAgent`: execute Elasticsearch queries via `search_documents` MCP tool.
  - `ReportAgent`: produce final SOC report in Markdown.
- Exposes Prometheus metrics from the consumer process.

## Architecture
![Flow Diagram](flow.png)

## How It Works
1. `main.py` validates Kafka connectivity and agent initialization.
2. `src/consumers/alerts_consumer.py` polls Kafka and decodes each message.
3. `src/soc_agents/wrapper.py` sends the alert into the LangGraph app.
4. `src/soc_agents/graph.py` routes:
   - `triage -> report` when no query is needed.
   - `triage -> search -> report` when enrichment is required.
5. `src/soc_agents/search_agent.py` calls Elasticsearch MCP server over stdio.
6. Final report is printed to stdout (and can be traced through Langfuse callbacks if configured).

## Repository Structure
```text
.
├── main.py                          # Main runtime (AI pipeline enabled)
├── src/
│   ├── config/settings.py           # Env-backed app settings
│   ├── consumers/                   # Kafka consumer logic
│   ├── soc_agents/                  # Triage/Search/Report agents + graph
│   ├── prompts/                     # YAML prompts for each agent
│   └── utils/                       # Logging, exceptions, prompt loader
├── infrastructure/                  # ELK + Kafka + Nginx compose stack
├── test/                            # Script-style integration checks
├── flow.png                         # System flow diagram
└── logo.jpg                         # Project logo
```

## Prerequisites
- Python `>=3.11`
- `uv` installed: https://docs.astral.sh/uv/
- Kafka reachable from this host
- Elasticsearch reachable from this host
- Ollama-compatible endpoint hosting model `qwen2.5:32b-instruct`
- System libs for Kafka client (`librdkafka`) on Linux

Optional:
- Langfuse credentials for tracing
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

3. Ensure MCP server source exists at `src/vendor/elasticsearch-mcp-server`:
```bash
test -f src/vendor/elasticsearch-mcp-server/src/server.py || \
git clone https://github.com/cr7258/elasticsearch-mcp-server.git src/vendor/elasticsearch-mcp-server
```

4. Create `.env` in project root (see [Configuration](#configuration)).

5. Run the full AI SOC pipeline:
```bash
uv run python main.py
```

Expected behavior:
- Kafka connection check
- Agent initialization check
- Consumer starts and waits for alerts
- Each alert is triaged, optionally enriched, and reported

## Configuration
The application reads environment values from `.env` (`dotenv` + Pydantic settings).

### Required Variables (for AI pipeline)
| Variable | Required | Description |
|---|---|---|
| `KAFKA_BOOTSTRAP_SERVERS` | Yes | Kafka bootstrap address (example: `localhost:9095`) |
| `KAFKA_SECURITY_PROTOCOL` | Yes | `PLAINTEXT`, `SSL`, or `SASL_SSL` |
| `KAFKA_ALERTS_TOPIC` | Yes | Source topic for alerts |
| `Amin_RAAY_API_BASE` | Yes | LLM API base URL used by agents (note exact key casing) |
| `ES_HOST2` | Yes | Elasticsearch URL used by SearchAgent |
| `ES_USERNAME2` | Yes | Elasticsearch username |
| `ES_PASSWORD2` | Yes | Elasticsearch password |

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

### Example `.env`
```dotenv
KAFKA_BOOTSTRAP_SERVERS=localhost:9095
KAFKA_SECURITY_PROTOCOL=SSL
KAFKA_SSL_CA_LOCATION=/path/to/ca.crt
KAFKA_SSL_CERT_LOCATION=/path/to/client.crt
KAFKA_SSL_KEY_LOCATION=/path/to/client.key
KAFKA_ALERTS_TOPIC=es_alerts_.internal.alerts-security.alerts-default-000002
KAFKA_GROUP_ID=soc-agent-local

LOG_LEVEL=INFO
LOG_FORMAT=json
ENVIRONMENT=development
METRICS_ENABLED=true
METRICS_PORT=9090

Amin_RAAY_API_BASE=http://localhost:11434

ES_HOST2=https://localhost:9200
ES_USERNAME2=elastic
ES_PASSWORD2=change-me
```

## Run Modes
### 1) Full AI pipeline (recommended)
```bash
uv run python main.py
```
This path enables triage/search/report flow.

### 2) CLI utilities (`src/kafka.py`)
```bash
uv run python src/kafka.py check-config
uv run python src/kafka.py test-connection --topic <TOPIC_NAME>
uv run python src/kafka.py consume-alerts
```
Note: `consume-alerts` in this CLI currently runs with `enable_agent=False` (debug/no AI analysis).

### 3) Legacy Streamlit dashboard (optional)
`dashboard._old.py` contains Streamlit logic but `streamlit` is not pinned in `pyproject.toml`.
If needed:
```bash
uv pip install streamlit
uv run streamlit run dashboard._old.py
```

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
- `Missing required Elasticsearch env vars`: ensure `ES_HOST2`, `ES_USERNAME2`, `ES_PASSWORD2` are set.
- `Prompt file not found`: verify files under `src/prompts/` were not moved.
- SSL file validation error: confirm paths in `KAFKA_SSL_*` exist.
- No alerts consumed: verify topic name and producer path.
- MCP server not found: ensure `src/vendor/elasticsearch-mcp-server/src/server.py` exists.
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

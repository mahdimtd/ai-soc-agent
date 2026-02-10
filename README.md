# AI SOC Agent                                                                                 

  <img src="logo.jpg" alt="Logo" width="150" height="150" />

  
![Python](https://img.shields.io/badge/Python-3.11%2B-blue.svg)
![License](https://img.shields.io/badge/License-MIT-green.svg)
![Kafka](https://img.shields.io/badge/Kafka-2.12%2B-red.svg)
![LangGraph](https://img.shields.io/badge/LangGraph-0.x-orange.svg)
![Elasticsearch](https://img.shields.io/badge/Elasticsearch-8.x-green.svg)
![MCP](https://img.shields.io/badge/MCP-Model%20Context%20Protocol-blueviolet.svg)
![LangChain MCP Adapters](https://img.shields.io/badge/LangChain%20MCP%20Adapters-0.6%2B-9cf.svg)
![Ollama](https://img.shields.io/badge/Ollama-000000?style=flat&logo=ollama&logoColor=white)
![vLLM](https://img.shields.io/badge/vLLM-000000?style=flat&logo=vllm&logoColor=white)


AI SOC Agent is an intelligent Security Operations Center (SOC) tool designed to consume raw Elasticsearch alerts from a Kafka topic, perform automated triage using AI agents, fetch additional context from Elasticsearch if needed, and generate detailed security reports. It leverages LangGraph for multi-agent workflows, Ollama for local LLM inference (using models like Qwen2.5), and integrates with SIEM environments (e.g., Elastic Stack) for enhanced alert analysis.

The system routes alerts through a triage agent to determine if additional context (e.g., historical logs or related events) is required from Elasticsearch. If so, a search agent translates natural language instructions into Elasticsearch DSL queries via an MCP (Multi-Server Client) adapter and fetches the data. Finally, a report agent assesses the alert (with or without context), extracts indicators, maps to MITRE ATT&CK, and recommends next steps. This setup is ideal for scaling SOC operations in high-volume alert environments.

**Note:** This project assumes access to a Kafka broker publishing Elasticsearch alerts and an Elasticsearch cluster for querying. Some files (e.g., older models like `alerts.py`) may be deprecated in favor of updated versions (e.g., `complete_alerts.py`); refer to the core modules for active components.

![Flow Diagram](flow.png)

## Features

- **Kafka Consumer**: Real-time consumption of raw Elasticsearch alerts from specified Kafka topics, with robust error handling and logging.
- **AI Triage Agent**: Analyzes alerts to classify type, provide reasoning, and decide if Elasticsearch context is needed. If yes, generates precise query instructions (e.g., index patterns, time ranges, filters) for the search agent.
- **AI Search Agent**: Translates triage instructions into Elasticsearch DSL queries using LLM (Qwen2.5) and MCP adapters. Fetches historical/enriched data without direct access to the original alert.
- **AI Report Agent**: Generates structured reports integrating alert data and Elasticsearch context (if available), including:
  - Integrated analysis (malicious/benign/inconclusive).
  - Key evidence summary (who/what/where/when).
  - Observable indicators (IPs, hashes, domains, etc.).
  - MITRE ATT&CK mapping (if evidence supports).
  - Recommended next steps (containment, investigation, hardening).
  - Executive summary with classification, severity, and confidence scoring.
- **Multi-Agent Workflow**: Powered by LangGraph, with conditional routing (triage → search → report or triage → report).
- **Structured Logging**: Uses Structlog for JSON or console output, with Prometheus metrics support.
- **Pydantic Models**: For alert parsing, validation, and state management.
- **Configurable Settings**: Environment-based via `.env` and Pydantic, including Kafka SSL and Elasticsearch credentials.
- **Error Handling**: Custom exceptions for Kafka, processing, configuration, and SSL issues.
- **Extensibility**: Modular design allows adding more agents or integrations (e.g., threat intelligence).

## Prerequisites

- Python 3.11 or higher.
- Kafka broker (version 2.12+), configured with SSL (if enabled), publishing Elasticsearch alerts.
- Elasticsearch cluster (version 8.x+) accessible for querying.
- Ollama installed and running locally (with model `qwen2.5:32b-instruct` pulled).
- MCP Server tools: Requires `uvx` and `elasticsearch-mcp-server` for Elasticsearch integration (install via `uvx install elasticsearch-mcp-server` or similar).
- Optional: Langfuse for tracing LLM/agent workflows (configured via callback handler).

Ensure you have access to:
- Kafka bootstrap servers and SSL certificates.
- Elasticsearch host, username, and password.
- API base URL for Ollama (e.g., via `.env`).

## Installation

1. **Clone the Repository**:
   ```
   git clone https://github.com/yourusername/ai-soc-agent.git
   cd ai-soc-agent
   ```

2. **Set Up Virtual Environment** (recommended):
   ```
   python -m venv .venv
   source .venv/bin/activate  # On Windows: .venv\Scripts\activate
   ```

3. **Install Dependencies**:
   Use `requirements.txt` for pip, or `uv.lock` for UV (a faster pip alternative).
   ```
   pip install -r requirements.txt
   ```
   Or with UV:
   ```
   uv sync --locked uv.lock
   ```

   **Note:** The project uses dependencies like `confluent-kafka`, `langchain-ollama`, `langchain-mcp-adapters`, `pydantic`, and `asyncio`. Ensure system libs for Kafka (e.g., `librdkafka-dev` on Ubuntu) and MCP tools are installed.

4. **Configure Environment Variables**:
   Create a `.env` file in the root directory and populate it with your settings. Example:
   ```
   KAFKA_BOOTSTRAP_SERVERS=localhost:9095
   KAFKA_SECURITY_PROTOCOL=SSL
   KAFKA_SSL_CA_LOCATION=/path/to/ca.pem
   KAFKA_SSL_CERT_LOCATION=/path/to/cert.pem
   KAFKA_SSL_KEY_LOCATION=/path/to/key.pem
   KAFKA_ALERTS_TOPIC=es_alerts_.internal.alerts-security.alerts-default-000002
   KAFKA_GROUP_ID=alert-consumer-group-v2
   LOG_LEVEL=INFO
   LOG_FORMAT=json
   AMIN_RAAY_API_BASE=http://localhost:11434  # Ollama API base
   ES_HOST2=https://your-es-host:9200  # Elasticsearch host
   ES_USERNAME2=your_username
   ES_PASSWORD2=your_password
   ```
   Refer to `src/config/settings.py` for all configurable options.

## Usage

### Running the Agent

1. **Start the Consumer**:
   Execute the main entry point to start consuming alerts:
   ```
   python src/real_main.py
   ```
   - This tests Kafka connection, initializes AI agents (triage, search, report), and begins polling the topic.
   - If triage determines context is needed, the search agent queries Elasticsearch asynchronously via MCP.
   - Logs display in console (or JSON format based on config).
   - On receiving an alert, it extracts UUID, runs triage, fetches context if required, and generates a report.

2. **Example Workflow**:
   - **Triage**: Analyzes alert JSON; outputs needs_query, reasoning, alert_type, and query_instruction (if needed).
   - **Search (if needed)**: Uses LLM to build DSL query from instruction; returns context as string.
   - **Report**: Integrates alert + context; outputs Markdown-formatted report.
   
   Sample console output:
   ```
   [2026-01-31 12:00:00] [INFO] 📨 New alert received
   [2026-01-31 12:00:00] [INFO] 🚩 Alert UUID: abc123
   [2026-01-31 12:00:00] [INFO] 🤖 Starting AI Agent analysis...
   --- Search Agent executing query... ---
   [2026-01-31 12:00:05] [INFO] Elasticsearch context fetched
   --- Report Agent generating analysis... (Context: Yes) ---
   ...
   ### Key Evidence (From Alert and Context)
   - ...
   ### Technical Assessment
   - ...
   ```

3. **Debug Mode** (Disable AI Agent):
   Set `enable_agent=False` in `AlertsConsumer` initialization to print raw TOON-formatted payloads without AI processing.

4. **Stopping the Agent**:
   Use `Ctrl+C` for graceful shutdown.

### Testing

- **Unit Tests**: Use `src/soc_agents/testing.ipynb` (Jupyter notebook) for agent workflows and LLM outputs.
- **Manual Testing**: Produce sample alerts to the Kafka topic using `kafka-console-producer`. Test Elasticsearch queries via MCP setup.
- **Error Simulation**: Trigger exceptions (e.g., invalid ES credentials) to verify handling.
- **End-to-End**: Simulate alerts requiring context (e.g., brute-force) and verify report integration.

## Configuration Details

- **Kafka Settings**: Supports PLAINTEXT/SSL/SASL_SSL; configurable in `settings.py`.
- **Elasticsearch Integration**: Via MCP client; async execution for queries. LLM handles instruction-to-DSL translation.
- **Logging**: JSON (production) or console (development); metrics on port 9090.
- **AI Agents**:
  - Triage: Structured output with query instructions (if needed); uses Chain-of-Thought examples.
  - Search: ReAct strategy for tool use; connects to ES via stdio transport.
  - Report: Confidence scoring adjusted by context presence.
- **Proxy Handling**: Explicitly disabled for clean API calls (e.g., to Ollama/ES).
- **Customization**: Extend LangGraph in `graph.py` (e.g., add threat intel nodes). Modify prompts in agent files.

## Contributing

Contributions welcome! Follow:

1. Fork the repository.
2. Create a feature branch (`git checkout -b feature/YourFeature`).
3. Commit changes (`git commit -m 'Add YourFeature'`).
4. Push (`git push origin feature/YourFeature`).
5. Open a Pull Request.

Adhere to:
- PEP8 style (use `black`, `autopep8`).
- Add tests.
- Update docs.

## License

MIT License. See [LICENSE](LICENSE).

## Acknowledgments

- [LangGraph](https://github.com/langchain-ai/langgraph) for workflows.
- [Ollama](https://ollama.ai) for LLM inference.
- [LangChain MCP Adapters](https://github.com/langchain-ai/langchain) for ES integration.
- Inspired by SIEM triage/response practices.

For issues, open a GitHub issue.

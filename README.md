# AI agent SOC - Quick Start Guide

AI application for processing Elasticsearch alerts.

## Prerequisites

* Python 3.11 or higher
* Access to Kafka cluster with SSL enabled
* SSL certificates from Kafka cluster

## Step 1: Prepare SSL Certificates

Create a `certs` directory in the project root and copy your SSL certificates:

```bash
mkdir -p src/certs
```

Required certificate files:

* `kafka-ca.crt` - CA certificate
* `kafka-client.crt` - Client certificate (optional, if using mutual TLS)
* `kafka-client.key` - Client private key (optional, if using mutual TLS)

## Step 2: Install UV Package Manager

UV is a fast Python package manager. Install it using:

**Linux/Mac:**

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

**Windows:**

```powershell
powershell -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Verify installation:

```bash
uv --version
```

## Step 3: Setup Project

Clone or navigate to the project directory:

```bash
cd ai-soc-agent/
```

Create environment file from example:

```bash
cp .env.example .env
```

Edit `.env` file with your Kafka configuration:

```bash
nano .env  # or use any text editor
```

Required configurations:

```env
KAFKA_BOOTSTRAP_SERVERS=localhost:9095
KAFKA_SECURITY_PROTOCOL=SSL
KAFKA_SSL_CA_LOCATION=./src/certs/kafka-client.crt
KAFKA_SSL_CERT_LOCATION=./src/certs/kafka-client.crt
KAFKA_SSL_KEY_LOCATION=./src/certs/kafka-client.key
KAFKA_GROUP_ID=alert-consumer-group
KAFKA_ALERTS_TOPIC=es_alerts_.internal.alerts-security.alerts-default-000001
```

## Step 4: Install Dependencies

Install project dependencies using UV:

```bash
uv sync
```

This will:

* Create a virtual environment in `.venv`
* Install all required packages
* Lock dependencies in `uv.lock`

For development dependencies (optional):

```bash
uv sync --all-extras
```

## Step 5: Verify Configuration

Check if configuration is valid:

```bash
uv run python -m src.main check-config
```

Test connection to Kafka:

```bash
uv run python -m src.main test-connection --topic es_alerts_.internal.alerts-security.alerts-default-000001
```

Expected output:

```
Successfully connected to Kafka
Topic 'es_alerts_.internal.alerts-security.alerts-default-000001' exists
  Partitions: 1
```

## Step 6: Run the Consumer

Start consuming alerts from Kafka:

```bash
uv run python -m src.main consume-alerts
```

The consumer will:

* Connect to Kafka using SSL
* Subscribe to the configured topic
* Process incoming alert messages
* Log all activities in JSON format
* Expose Prometheus metrics on port 9090

To stop the consumer, press `Ctrl+C`.

## Available Commands

### Check Configuration

```bash
uv run python -m src.main check-config
```

Validates configuration and displays current settings.

### Test Connection

```bash
uv run python -m src.main test-connection --topic <topic-name>
```

Tests connection to Kafka cluster and verifies topic exists.

### Consume Alerts

```bash
uv run python -m src.main consume-alerts
```

Starts the consumer to process alert messages.

## Customizing Alert Processing

To modify how alerts are processed, edit the `process()` method in:

```
src/processors/alert_processor.py
```

Example:

```python
def process(self, alert: AlertModel) -> None:
    # Your custom logic here
    if alert.get_severity() == "critical":
        # Send notification
        # Update database
        # Trigger automation
        pass
```

## Monitoring

### Prometheus Metrics

Metrics are available at: `http://localhost:9090/metrics`

Available metrics:

* `kafka_messages_consumed_total` - Total messages consumed
* `kafka_message_processing_seconds` - Processing time

### Logs

Logs are output in JSON format to stdout. View logs:

```bash
uv run python -m src.main consume-alerts | jq
```

## Troubleshooting

### SSL Connection Errors

* Verify certificate paths in `.env` are correct
* Check certificate file permissions (should be readable)
* Ensure passwords are correct for JKS files
* Try using PEM format instead of JKS for Python client

### Consumer Not Receiving Messages

* Verify topic name is correct
* Check consumer group ID
* Review `KAFKA_AUTO_OFFSET_RESET` setting (earliest vs latest)
* Check Kafka logs for connection issues

### Permission Denied Errors

```bash
chmod 644 certs/*.crt
chmod 600 certs/*.key
```

## Development

### Install Development Tools

```bash
uv sync --all-extras
```

### Run Tests

```bash
uv run pytest
```

### Code Formatting

```bash
uv run ruff format src/
```

### Type Checking

```bash
uv run mypy src/
```

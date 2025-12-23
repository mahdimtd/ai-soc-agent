# AI agent Application

Prerequisites

* Python 3.11+
* ELK
* [uv](https://github.com/astral-sh/uv) package manager
* Kafka cluster with SSL enabled
* SSL certificates

## Installation

### Using UV (Recommended)

```bash
# Install uv if not already installed
curl -LsSf https://astral.sh/uv/install.sh | sh

# Clone repository
git clone <repository-url>
cd kafka

# Install dependencies
uv sync

# Copy and configure environment variables
cp .env.example .env
# Edit .env with your configuration
```

### Using Docker

```bash
# Build image
docker build -t kafka-consumer .

# Run container
docker run --rm \
  -v $(pwd)/certs:/app/certs:ro \
  --env-file .env \
  kafka-consumer
```

## Configuration

Create a `.env` file with your Kafka configuration:

```bash
# Kafka Configuration
KAFKA_BOOTSTRAP_SERVERS=localhost:9091
KAFKA_SECURITY_PROTOCOL=SSL
KAFKA_SSL_TRUSTSTORE_LOCATION=./certs/kafka.client.truststore.jks
KAFKA_SSL_TRUSTSTORE_PASSWORD=changeit
KAFKA_SSL_KEYSTORE_LOCATION=./certs/kafka.client.keystore.jks
KAFKA_SSL_KEYSTORE_PASSWORD=changeit
KAFKA_SSL_KEY_PASSWORD=changeit

# Consumer Configuration
KAFKA_GROUP_ID=alert-consumer-group
KAFKA_ALERTS_TOPIC=es_alerts_.internal.alerts-security.alerts-default-000001

# Application
LOG_LEVEL=INFO
ENVIRONMENT=production
```

## Usage

### Check Configuration

```bash
uv run python -m src.main check-config
```

### Test Connection

```bash
uv run python -m src.main test-connection --topic your-topic-name
```

### Start Consumer

```bash
uv run python -m src.main consume-alerts
```

### Using Docker Compose

```bash
# Start consumer
docker-compose up -d

# View logs
docker-compose logs -f kafka-consumer

# Stop consumer
docker-compose down
```

## SSL Certificate Setup

Place your SSL certificates in the `certs/` directory:

```
certs/
├── kafka.client.keystore.jks
├── kafka.client.truststore.jks
├── kafka-ca.crt (optional)
├── kafka-client.crt (optional)
└── kafka-client.key (optional)
```

## Monitoring

### Prometheus Metrics

Metrics are exposed on port 9090 (configurable):

```bash
curl http://localhost:9090/metrics
```

Available metrics:

* `kafka_messages_consumed_total` - Total messages consumed
* `kafka_message_processing_seconds` - Processing time histogram

### Health Check

```bash
curl http://localhost:9090/
```

## Development

### Install Development Dependencies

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

### Linting

```bash
uv run ruff check src/
```

## Production Deployment

### Docker

```bash
# Build production image
docker build -t kafka-consumer:latest .

# Run with compose
docker-compose up -d
```

### Kubernetes

Deploy using Kubernetes manifests (create deployment.yaml, service.yaml, configmap.yaml).

## Troubleshooting

### SSL Connection Issues

1. Verify certificate paths in `.env`
2. Check certificate permissions (should be readable)
3. Ensure truststore/keystore passwords are correct
4. Test connection: `uv run python -m src.main test-connection --topic your-topic`

### Consumer Not Receiving Messages

1. Check topic exists: `kafka-topics --bootstrap-server ... --list`
2. Verify consumer group ID is unique or intended
3. Check offset reset policy (`earliest` vs `latest`)
4. Review logs for connection errors

### High Memory Usage

* Reduce `KAFKA_MAX_POLL_RECORDS`
* Adjust `KAFKA_SESSION_TIMEOUT_MS`
* Monitor with Prometheus metrics

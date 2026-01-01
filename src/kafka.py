#!/usr/bin/env python3
"""Main entry point for Kafka consumer application."""
import os

# Disable all proxy settings before any imports
os.environ.pop('http_proxy', None)
os.environ.pop('https_proxy', None)
os.environ.pop('all_proxy', None)
os.environ.pop('HTTP_PROXY', None)
os.environ.pop('HTTPS_PROXY', None)
os.environ.pop('ALL_PROXY', None)
os.environ.pop('no_proxy', None)
os.environ.pop('NO_PROXY', None)
import click

from src.config.settings import settings
from src.consumers.alerts_consumer import AlertsConsumer
from src.utils.exceptions import KafkaApplicationError
from src.utils.logger import get_logger, setup_logging


@click.group()
def cli() -> None:
    """Kafka consumer application CLI."""
    pass


@cli.command()
def consume_alerts() -> None:
    """Start consuming alerts from Kafka topic."""
    setup_logging()
    logger = get_logger(__name__)

    logger.info(
        "starting_alerts_consumer",
        topic=settings.kafka_alerts_topic,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id=settings.kafka_group_id,
        security_protocol=settings.kafka_security_protocol,
        environment=settings.environment,
    )

    try:
        consumer = AlertsConsumer(topic=settings.kafka_alerts_topic, enable_agent=False)
        consumer.start()
    except KafkaApplicationError as e:
        logger.error("consumer_failed", error=str(e), exc_info=True)
        raise click.ClickException(str(e))
    except Exception as e:
        logger.error("unexpected_error", error=str(e), exc_info=True)
        raise click.ClickException(f"Unexpected error: {e}")


@cli.command()
def check_config() -> None:
    """Validate configuration and display settings."""
    setup_logging()
    logger = get_logger(__name__)

    logger.info("checking_configuration")

    # Display configuration
    click.echo(f"Environment: {settings.environment}")
    click.echo(f"Log Level: {settings.log_level}")
    click.echo(f"Log Format: {settings.log_format}")
    click.echo(f"\nKafka Configuration:")
    click.echo(f"  Bootstrap Servers: {settings.kafka_bootstrap_servers}")
    click.echo(f"  Security Protocol: {settings.kafka_security_protocol}")
    click.echo(f"  Group ID: {settings.kafka_group_id}")
    click.echo(f"  Topics: {settings.kafka_alerts_topic}")

    if settings.kafka_security_protocol in ("SSL", "SASL_SSL"):
        click.echo(f"\nSSL Configuration:")
        click.echo(f"  Truststore: {settings.kafka_ssl_cert_location}")
        click.echo(f"  Keystore: {settings.kafka_ssl_key_location}")

    click.echo(f"\nMetrics:")
    click.echo(f"  Enabled: {settings.metrics_enabled}")
    click.echo(f"  Port: {settings.metrics_port}")

    logger.info("configuration_valid")
    click.echo("\n✓ Configuration is valid")


@cli.command()
@click.option("--topic", required=True, help="Topic name to test")
def test_connection(topic: str) -> None:
    """Test connection to Kafka cluster."""
    setup_logging()
    logger = get_logger(__name__)

    logger.info("testing_connection", topic=topic)

    try:
        from confluent_kafka import Consumer

        config = settings.get_kafka_config()
        consumer = Consumer(config)

        # Get cluster metadata
        metadata = consumer.list_topics(topic, timeout=10)

        if topic in metadata.topics:
            click.echo(f"✓ Successfully connected to Kafka")
            click.echo(f"✓ Topic '{topic}' exists")
            click.echo(f"  Partitions: {len(metadata.topics[topic].partitions)}")
        else:
            click.echo(f"✗ Topic '{topic}' not found")
            click.echo(f"Available topics: {list(metadata.topics.keys())}")

        consumer.close()

    except Exception as e:
        logger.error("connection_test_failed", error=str(e), exc_info=True)
        raise click.ClickException(f"Connection test failed: {e}")


if __name__ == "__main__":
    cli()

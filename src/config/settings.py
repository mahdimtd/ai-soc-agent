# Added by Codex per request.
from pathlib import Path
from datetime import datetime
from typing import Literal
import uuid
from dotenv import load_dotenv
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
load_dotenv()
import os
# print(os.getenv("KAFKA_BOOTSTRAP_SERVERS"))
class Settings(BaseSettings):
    """Application settings with environment variable support."""

    model_config = SettingsConfigDict(
        # env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Kafka Configuration
    kafka_bootstrap_servers: str = Field(
        default="localhost:9095",
        description="Kafka bootstrap servers"
    )
    kafka_security_protocol: Literal["PLAINTEXT", "SSL", "SASL_SSL"] = Field(
        default="SSL",
        description="Security protocol"
    )
    kafka_ssl_ca_location: Path | None = Field(
        default=None,
        description="Path to CA certificate"
    )
    kafka_ssl_cert_location: Path | None = Field(
        default=None,
        description="Path to client certificate"
    )
    kafka_ssl_key_location: Path | None = Field(
        default=None,
        description="Path to client key"
    )

    # Consumer Configuration
    kafka_group_id: str = Field(
        default_factory=lambda: f"soc-ai-realtime-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}",
        description="Dynamic consumer group for realtime alerts"
    )
    
    kafka_auto_offset_reset: str = Field(
        default="latest",
        description="Offset reset policy"
    )
    kafka_enable_auto_commit: bool = Field(
        default=True,
        description="Enable auto commit"
    )
    kafka_auto_commit_interval_ms: int = Field(
        default=5000,
        description="Auto commit interval in milliseconds"
    )
    kafka_session_timeout_ms: int = Field(
        default=30000,
        description="Session timeout in milliseconds"
    )
    kafka_max_poll_records: int = Field(
        default=500,
        description="Maximum records per poll"
    )

    # Topic Configuration
    kafka_alerts_topic: str = Field(
        default="es_alerts_.internal.alerts-security.alerts-default-000002",
        description="Alerts topic name"
    )

    # Application Configuration
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(
        default="INFO",
        description="Logging level"
    )
    log_format: Literal["json", "console"] = Field(
        default="json",
        description="Log format"
    )
    environment: Literal["development", "staging", "production"] = Field(
        default="development",
        description="Environment"
    )

    kafka_max_poll_interval_ms: int = Field(
        default=600000,
        description="Max time between polls"
    )
        # Metrics Configuration
    metrics_port: int = Field(
        default=9090,
        description="Prometheus metrics port"
    )
    metrics_enabled: bool = Field(
        default=True,
        description="Enable Prometheus metrics"
    )

    @field_validator("kafka_ssl_ca_location", "kafka_ssl_cert_location", "kafka_ssl_key_location")
    @classmethod
    def validate_ssl_files(cls, v: Path | None) -> Path | None:
        """Validate SSL file paths exist."""
        if v is not None and not v.exists():
            raise ValueError(f"SSL file not found: {v}")
        return v

    def get_kafka_config(self) -> dict[str, str | int | bool]:
        """Get Kafka configuration dictionary."""
        config = {
            "bootstrap.servers": self.kafka_bootstrap_servers,
            "security.protocol": self.kafka_security_protocol,
            "group.id": self.kafka_group_id,
            "auto.offset.reset": "latest",
            "enable.auto.commit": self.kafka_enable_auto_commit,
            "auto.commit.interval.ms": self.kafka_auto_commit_interval_ms,
            "session.timeout.ms": self.kafka_session_timeout_ms,
            "max.poll.interval.ms": self.kafka_max_poll_interval_ms,
            "enable.ssl.certificate.verification": False,
            #"max.poll.records": self.kafka_max_poll_records,
        }
          
        # Add SSL configuration if protocol is SSL
        if self.kafka_security_protocol in ("SSL", "SASL_SSL"):
            if self.kafka_ssl_ca_location:
                config["ssl.ca.location"] = str(self.kafka_ssl_ca_location)
            if self.kafka_ssl_cert_location:
                config["ssl.certificate.location"] = str(self.kafka_ssl_cert_location)
            if self.kafka_ssl_key_location:
                config["ssl.key.location"] = str(self.kafka_ssl_key_location)

        return config


# Global settings instance
settings = Settings()

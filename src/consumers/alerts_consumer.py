import json

from confluent_kafka import Message
from pydantic import ValidationError

from src.consumers.base import BaseConsumer
from src.models.alerts import AlertModel
from src.processors.alert_processor import AlertProcessor
from src.utils.exceptions import ProcessingError
from src.utils.logger import get_logger

logger = get_logger(__name__)


class AlertsConsumer(BaseConsumer):
    """Consumer for Elasticsearch alerts topic."""

    def __init__(self, topic: str) -> None:
        """Initialize alerts consumer."""
        super().__init__(topics=[topic])
        self.processor = AlertProcessor()

    def process_message(self, msg: Message) -> None:
        """Process an alert message."""
        try:
            # Decode message value
            raw_value = msg.value()
            if not raw_value:
                self.logger.warning("empty_message", offset=msg.offset())
                return

            # Parse JSON
            try:
                data = json.loads(raw_value.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError) as e:
                raise ProcessingError(f"Failed to decode message: {e}") from e
            logger.info("raw_alert_data", data=data, offset=msg.offset()) # adding logger just for a while to see the data
            # Validate with Pydantic model
            try:
                alert = AlertModel(**data)
            except ValidationError as e:
                self.logger.error(
                    "validation_error",
                    offset=msg.offset(),
                    errors=e.errors(),
                )
                raise ProcessingError(f"Message validation failed: {e}") from e

            # Process alert
            self.processor.process(alert)

            self.logger.info(
                "alert_processed",
                alert_id=alert.alert_id,
                alert_name=alert.get_alert_name(),
                severity=alert.get_severity(),
                status=alert.get_status(),
                offset=msg.offset(),
            )

        except ProcessingError:
            raise
        except Exception as e:
            raise ProcessingError(f"Unexpected error processing message: {e}") from e

    def handle_processing_error(self, msg: Message, error: Exception) -> None:
        """Handle processing errors for alerts."""
        self.logger.error(
            "alert_processing_error",
            topic=msg.topic(),
            partition=msg.partition(),
            offset=msg.offset(),
            error=str(error),
            error_type=type(error).__name__,
        )
        # Could implement dead letter queue here
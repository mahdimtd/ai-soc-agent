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
    """Consumer for Elasticsearch alerts topic with complete data preservation."""

    def __init__(self, topic: str) -> None:
        """Initialize alerts consumer."""
        super().__init__(topics=[topic])
        self.processor = AlertProcessor()

    def process_message(self, msg: Message) -> None:
        """Process an alert message - preserves complete data."""
        try:
            # Decode message value
            raw_value = msg.value()
            if not raw_value:
                self.logger.warning("empty_message", offset=msg.offset())
                return

            # Parse JSON - this is the COMPLETE alert data
            try:
                complete_alert_data = json.loads(raw_value.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError) as e:
                raise ProcessingError(f"Failed to decode message: {e}") from e
            
            # Log the complete raw data for verification
            logger.info("raw_alert_received", 
                       offset=msg.offset(),
                       alert_size_bytes=len(raw_value),
                       fields_count=len(complete_alert_data))
            
            # Create AlertModel with COMPLETE data - no filtering
            try:
                alert = AlertModel(raw_alert=complete_alert_data)
            except ValidationError as e:
                self.logger.error(
                    "model_creation_error",
                    offset=msg.offset(),
                    errors=e.errors(),
                )
                raise ProcessingError(f"Model creation failed: {e}") from e

            # Verify no data loss
            if len(alert.raw_alert) != len(complete_alert_data):
                self.logger.warning(
                    "potential_data_loss",
                    original_fields=len(complete_alert_data),
                    stored_fields=len(alert.raw_alert)
                )

            # Process alert (AI agent will receive complete data)
            self.processor.process(alert)

            self.logger.info(
                "alert_processed_successfully",
                alert_id=alert.get_alert_id(),
                alert_name=alert.get_alert_name(),
                severity=alert.get_severity(),
                status=alert.get_status(),
                risk_score=alert.get_risk_score(),
                offset=msg.offset(),
                complete_data_preserved=True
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
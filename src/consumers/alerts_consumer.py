from confluent_kafka import Message

from src.consumers.base import BaseConsumer
from src.utils.exceptions import ProcessingError
from src.utils.logger import get_logger

logger = get_logger(__name__)


class AlertsConsumer(BaseConsumer):
    """Consumer for Elasticsearch alerts topic (RAW mode)."""

    def __init__(self, topic: str) -> None:
        super().__init__(topics=[topic])

    def process_message(self, msg: Message) -> None:
        try:
            raw_value = msg.value()
            if not raw_value:
                self.logger.warning(
                    "empty_message",
                    topic=msg.topic(),
                    partition=msg.partition(),
                    offset=msg.offset(),
                )
                return

            payload_text = raw_value.decode("utf-8", errors="replace")

            logger.info(
                "raw_kafka_alert",
                topic=msg.topic(),
                partition=msg.partition(),
                offset=msg.offset(),
                payload=payload_text,
            )

        except Exception as e:
            raise ProcessingError(f"Unexpected error processing message: {e}") from e

    def handle_processing_error(self, msg: Message, error: Exception) -> None:
        self.logger.error(
            "alert_processing_error",
            topic=msg.topic(),
            partition=msg.partition(),
            offset=msg.offset(),
            error=str(error),
            error_type=type(error).__name__,
        )

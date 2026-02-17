import json
import re
import time
from typing import Any, Callable, Optional

from confluent_kafka import Message
from toon_format import decode, encode

from src.consumers.base import BaseConsumer
from src.utils.exceptions import ProcessingError
from src.utils.logger import get_logger

logger = get_logger(__name__)

UNKNOWN_ALERT_UUID = "Unknown"
SEPARATOR = "=" * 70


def extract_alert_uuid(payload_text: str) -> str:
    """
    Multi-method UUID extraction to handle JSON, TOON, and malformed text.
    """
    try:
        # Method 1: Check if the payload is standard JSON (common in Kafka).
        try:
            data = json.loads(payload_text)
            if isinstance(data, dict):
                uuid = data.get("kibanaalertuuid")
                if uuid:
                    return str(uuid)
        except json.JSONDecodeError as exc:
            logger.debug("uuid_json_parse_failed", error=str(exc))

        # Method 2: Line-by-line parsing.
        for line in payload_text.splitlines():
            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            if key.strip().lower() == "kibanaalertuuid":
                return value.strip()

        # Method 3: Regex search.
        pattern = r"kibanaalertuuid:\s*([a-f0-9\-]+)"
        match = re.search(pattern, payload_text, re.IGNORECASE)
        if match:
            return match.group(1)

        # Method 4: `toon_format.decode` fallback.
        try:
            alert_dict = decode(payload_text)
            if isinstance(alert_dict, dict):
                alert_uuid = alert_dict.get("kibanaalertuuid")
                if alert_uuid:
                    return str(alert_uuid)
        except Exception as exc:
            logger.warning("uuid_decode_fallback_failed", error=str(exc), exc_info=True)

        return UNKNOWN_ALERT_UUID

    except Exception as exc:
        logger.error("uuid_extraction_failed", error=str(exc), exc_info=True)
        return UNKNOWN_ALERT_UUID


class AlertsConsumer(BaseConsumer):
    """Consumer for Elasticsearch alerts topic (RAW mode)."""

    def __init__(self, topic: str, enable_agent: bool = True) -> None:
        super().__init__(topics=[topic])
        self.enable_agent = enable_agent
        self._analyze_alert: Optional[Callable[..., str]] = None

        if self.enable_agent:
            try:
                from src.soc_agents.wrapper import analyze_alert as analyze_alert_fn
                self._analyze_alert = analyze_alert_fn
            except Exception as exc:
                logger.error("analyze_alert_import_failed", error=str(exc), exc_info=True)
                raise

    @staticmethod
    def _message_context(msg: Message) -> dict[str, Any]:
        return {
            "topic": msg.topic(),
            "partition": msg.partition(),
            "offset": msg.offset(),
        }

    @staticmethod
    def _to_toon(payload_text: str) -> str:
        try:
            payload_obj = json.loads(payload_text)
        except json.JSONDecodeError as exc:
            logger.debug("toon_json_parse_failed", error=str(exc))
            payload_obj = payload_text
        return encode(payload_obj, {"indent": 2})

    def process_message(self, msg: Message) -> None:
        start_time = time.time()
        context = self._message_context(msg)
        alert_uuid = UNKNOWN_ALERT_UUID

        try:
            raw_value = msg.value()
            if not raw_value:
                logger.info("alerts_consumer_status", message="Empty message received; skipping", **context)
                return

            payload_text = raw_value.decode("utf-8", errors="replace")
            alert_uuid = extract_alert_uuid(payload_text)

            logger.info(
                "alerts_consumer_status",
                message="New alert received",
                alert_uuid=alert_uuid,
                **context,
            )

            if not self.enable_agent:
                toon_text = self._to_toon(payload_text)
                logger.info(
                    "alerts_consumer_status",
                    message="TOON payload generated",
                    alert_uuid=alert_uuid,
                    **context,
                )
                logger.info("toon_payload", alert_uuid=alert_uuid, payload=toon_text, **context)
                return

            logger.info(
                "alerts_consumer_status",
                message="Starting AI Agent analysis",
                alert_uuid=alert_uuid,
                **context,
            )

            if not self._analyze_alert:
                raise ProcessingError("Agent is not initialized")

            agent_result = self._analyze_alert(payload_text, alert_uuid=alert_uuid)
            elapsed = round(time.time() - start_time, 2)

            logger.info("alerts_consumer_status", message=SEPARATOR, alert_uuid=alert_uuid, **context)
            logger.info(
                "alerts_consumer_status",
                message="Processing completed",
                alert_uuid=alert_uuid,
                processing_time_seconds=elapsed,
                **context,
            )
            logger.info("alerts_consumer_status", message=SEPARATOR, alert_uuid=alert_uuid, **context)
            logger.info(
                "agent_analysis_completed",
                alert_uuid=alert_uuid,
                processing_time_seconds=elapsed,
                result=agent_result,
                **context,
            )
            logger.info(
                "alerts_consumer_status",
                message="Ready for next alert",
                alert_uuid=alert_uuid,
                **context,
            )

        except Exception as exc:
            elapsed = round(time.time() - start_time, 2)
            logger.error(
                "alerts_consumer_status",
                message="Error while processing alert",
                alert_uuid=alert_uuid,
                processing_time_seconds=elapsed,
                error=str(exc),
                **context,
                exc_info=True,
            )
            raise ProcessingError(f"Processing failed: {exc}") from exc

    def handle_processing_error(self, msg: Message, error: Exception) -> None:
        logger.error(
            "alerts_consumer_status",
            message="Processing error captured",
            topic=msg.topic(),
            partition=msg.partition(),
            offset=msg.offset(),
            error=str(error),
            error_type=type(error).__name__,
            exc_info=True,
        )

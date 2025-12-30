import json
import sys
import time
from datetime import datetime
from typing import Callable, Optional
from confluent_kafka import Message
from toon_format import encode
from src.consumers.base import BaseConsumer
from src.utils.exceptions import ProcessingError
from src.utils.logger import get_logger

logger = get_logger(__name__)


def clean_log(message: str):
    """Production-friendly logging"""
    timestamp = datetime.now().strftime("%H:%M:%S")
    print(f"[{timestamp}] {message}")
    sys.stdout.flush()


class AlertsConsumer(BaseConsumer):
    """Consumer for Elasticsearch alerts topic (RAW mode)."""

    def __init__(self, topic: str, enable_agent: bool = True) -> None:
        super().__init__(topics=[topic])
        self.enable_agent = enable_agent
        self._analyze_alert: Optional[Callable[[str], str]] = None

        if self.enable_agent:
            from src.soc_agent.soc_agent_langfuse import analyze_alert
            self._analyze_alert = analyze_alert

    def process_message(self, msg: Message) -> None:
        start_time = time.time()
        
        try:
            raw_value = msg.value()
            if not raw_value:
                return

            payload_text = raw_value.decode("utf-8", errors="replace")
            
            # Clean production logs
            clean_log("📨 New alert received")
            clean_log(f"   Offset: {msg.offset()}")
            clean_log(f"   Partition: {msg.partition()}")
            if not self.enable_agent:
                # Convert Kafka payload to TOON before printing (raw mode).
                try:
                    payload_obj = json.loads(payload_text)
                except json.JSONDecodeError:
                    payload_obj = payload_text
                toon_text = encode(payload_obj, {"indent": 2})
                clean_log("TOON payload:")
                print(toon_text)
                return

            clean_log("🤖 Starting AI Agent analysis...")

            if not self._analyze_alert:
                raise ProcessingError("Agent is not initialized")

            # Send to agent
            agent_result = self._analyze_alert(payload_text)
            
            elapsed = time.time() - start_time
            
            # Display results
            clean_log(f"✅ Analysis completed in {elapsed:.1f}s")
            clean_log("=" * 70)
            clean_log("🔍 Agent Response:")
            print()
            print(agent_result)
            print()
            clean_log("=" * 70)
            print()
            
            # Keep detailed logs for debugging (optional)
            logger.info(
                "soc_agent_result",
                topic=msg.topic(),
                partition=msg.partition(),
                offset=msg.offset(),
                result=agent_result,
                processing_time=round(elapsed, 2)
            )

        except Exception as e:
            elapsed = time.time() - start_time
            clean_log(f"❌ Error after {elapsed:.1f}s: {str(e)}")
            logger.error(
                "processing_error",
                offset=msg.offset(),
                error=str(e),
                processing_time=round(elapsed, 2)
            )
            raise ProcessingError(f"Processing failed: {e}") from e

    def handle_processing_error(self, msg: Message, error: Exception) -> None:
        clean_log(f"❌ Processing error: {str(error)}")
        logger.error(
            "alert_processing_error",
            topic=msg.topic(),
            partition=msg.partition(),
            offset=msg.offset(),
            error=str(error),
            error_type=type(error).__name__,
        )

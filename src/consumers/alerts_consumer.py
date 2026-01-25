import json
import sys
import time
import re
from datetime import datetime
from typing import Callable, Optional
from confluent_kafka import Message

from toon_format import encode, decode
from src.consumers.base import BaseConsumer
from src.utils.exceptions import ProcessingError
from src.utils.logger import get_logger
from src.soc_agents.wrapper import analyze_alert
    
logger = get_logger(__name__)

def clean_log(message: str):
    """Production-friendly logging"""
    timestamp = datetime.now().strftime("%H:%M:%S")
    print(f"[{timestamp}] {message}")
    sys.stdout.flush()

def extract_alert_uuid(payload_text: str) -> str:
    """
    Multi-method UUID extraction to handle JSON, TOON, and malformed text.
    """
    try:
        # Method 1: Check if the payload is standard JSON (Common in Kafka)
        try:
            data = json.loads(payload_text)
            if isinstance(data, dict):
                uuid = data.get("kibanaalertuuid")
                if uuid:
                    return str(uuid)
        except json.JSONDecodeError:
            pass  # Not JSON, continue to text processing

        # Method 2: Line-by-Line parsing (Robust for TOON text with weird spacing)
        # This is usually the most reliable for flat text formats
        for line in payload_text.splitlines():
            if ':' in line:
                key, value = line.split(':', 1)
                if key.strip().lower() == 'kibanaalertuuid':
                    return value.strip()

        # Method 3: Regex Search (Fallback for embedded text)
        # Pattern: Key, optional spaces, captures hex UUID
        pattern = r'kibanaalertuuid:\s*([a-f0-9\-]+)'
        match = re.search(pattern, payload_text, re.IGNORECASE)
        if match:
            return match.group(1)

        # Method 4: Library Decode (Last resort)
        try:
            alert_dict = decode(payload_text)
            if isinstance(alert_dict, dict):
                alert_uuid = alert_dict.get("kibanaalertuuid")
                if alert_uuid:
                    return alert_uuid
        except Exception:
            pass

        return "Unknown"

    except Exception:
        return "Unknown"

class AlertsConsumer(BaseConsumer):
    """Consumer for Elasticsearch alerts topic (RAW mode)."""

    def __init__(self, topic: str, enable_agent: bool = True) -> None:
        super().__init__(topics=[topic])
        self.enable_agent = enable_agent
        self._analyze_alert: Optional[Callable[[str], str]] = None

        if self.enable_agent:
            self._analyze_alert = analyze_alert

    def process_message(self, msg: Message) -> None:
        start_time = time.time()

        try:
            raw_value = msg.value()
            if not raw_value:
                return

            # Decode Kafka payload
            payload_text = raw_value.decode("utf-8", errors="replace")

            # Extract Alert UUID
            alert_uuid = extract_alert_uuid(payload_text)

            # Print basic info
            clean_log("📨 New alert received")
            clean_log(f"🚩 Alert UUID: {alert_uuid}")
            clean_log(f"   Offset: {msg.offset()}")
            clean_log(f"   Partition: {msg.partition()}")

            if not self.enable_agent:
                # Convert and print TOON payload (Debug mode)
                try:
                    payload_obj = json.loads(payload_text)
                except json.JSONDecodeError:
                    payload_obj = payload_text

                toon_text = encode(payload_obj, {"indent": 2})
                clean_log("TOON payload:")
                print(toon_text)
                return

            # Run AI Agent Analysis
            clean_log("🤖 Starting AI Agent analysis...")

            if not self._analyze_alert:
                raise ProcessingError("Agent is not initialized")

            # Send payload to agent
            agent_result = self._analyze_alert(payload_text, alert_uuid=alert_uuid)
            elapsed = time.time() - start_time

            # Display results
            clean_log("=" * 70)
            clean_log(f"⏱️  Processing time: {elapsed:.1f}s")
            clean_log("=" * 70)
            print()
            print(agent_result)
            print()
            clean_log("=" * 70)
            clean_log("✓ Ready for next alert")
            print()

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

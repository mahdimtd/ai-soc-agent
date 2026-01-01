# src/consumers/critical_alerts_consumer.py
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional
from confluent_kafka import Message
from toon_format import encode  # ← اضافه شد

from src.consumers.base import BaseConsumer
from src.utils.exceptions import ProcessingError
from src.utils.logger import get_logger

logger = get_logger(__name__)


def clean_log(message: str):
    """Production-friendly logging"""
    timestamp = datetime.now().strftime("%H:%M:%S")
    print(f"[{timestamp}] {message}")
    sys.stdout.flush()


class CriticalAlertsConsumer(BaseConsumer):
    """Consumer for extracting only critical fields from alerts."""

    CRITICAL_FIELDS = {
        "kibana.alert.rule.name": "rule_name",
        "kibana.alert.uuid": "alert_uuid",
        "kibana.alert.rule.uuid": "rule_uuid",
        "kibana.alert.rule.description": "rule_description",
        "event.module": "event_module",
        "event.dataset": "event_dataset",
        "kibana.alert.rule.severity": "severity",
        "kibana.alert.risk_score": "risk_score",
        "kibana.alert.reason": "reason",
        "event.action": "event_action",
        "event.category": "event_category",
        "event.type": "event_type",
        "event.kind": "event_kind",
        "event.outcome": "event_outcome",
        "host.hostname": "host_hostname",
        "host.name": "host_name",
        "host.ip": "host_ip",
        "host.id": "host_id",
        "user.name": "user_name",
        "@timestamp": "timestamp",
        "kibana.alert.original.time": "original_time",
    }

    def __init__(
        self, 
        topic: str,
        output_format: str = "json",
        save_to_file: bool = False,
        output_dir: str = "output/critical_alerts",
    ) -> None:
        """Initialize critical alerts consumer.
        
        Args:
            topic: Kafka topic to consume from
            output_format: Output format (json, table, yaml, toon)
            save_to_file: Whether to save output to files
            output_dir: Directory to save output files
        """
        super().__init__(topics=[topic])
        self.output_format = output_format.lower()
        self.save_to_file = save_to_file
        self.output_dir = Path(output_dir)
        
        # Validate output format
        valid_formats = ["json", "table", "yaml", "toon"]
        if self.output_format not in valid_formats:
            logger.warning(
                "invalid_output_format",
                format=self.output_format,
                valid_formats=valid_formats,
                fallback="json"
            )
            self.output_format = "json"
        
        if self.save_to_file:
            self.output_dir.mkdir(parents=True, exist_ok=True)
            logger.info(
                "output_directory_created",
                directory=str(self.output_dir)
            )

    def extract_critical_fields(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Extract only critical fields from the alert payload."""
        critical_data = {}
        
        for original_field, friendly_name in self.CRITICAL_FIELDS.items():
            value = self._get_nested_field(payload, original_field)
            if value is not None:
                critical_data[friendly_name] = value
        
        # Handle fallbacks
        if "host_hostname" not in critical_data and "host_name" in critical_data:
            critical_data["host_hostname"] = critical_data["host_name"]
        
        if "timestamp" not in critical_data and "original_time" in critical_data:
            critical_data["timestamp"] = critical_data["original_time"]
        
        if "event_module" not in critical_data and "event_dataset" in critical_data:
            critical_data["event_module"] = critical_data["event_dataset"]
        
        return critical_data

    def _get_nested_field(self, data: Dict[str, Any], field_path: str) -> Any:
        """Get value from nested dictionary using dot notation."""
        keys = field_path.split(".")
        value = data
        
        for key in keys:
            if isinstance(value, dict):
                value = value.get(key)
                if value is None:
                    return None
            else:
                return None
        
        return value

    def format_output(self, critical_data: Dict[str, Any]) -> str:
        """Format critical data based on output format."""
        if self.output_format == "json":
            return json.dumps(critical_data, indent=2, ensure_ascii=False)
        
        elif self.output_format == "yaml":
            try:
                import yaml
                return yaml.dump(critical_data, allow_unicode=True, default_flow_style=False)
            except ImportError:
                logger.warning("yaml_module_not_found", fallback="json")
                return json.dumps(critical_data, indent=2, ensure_ascii=False)
        
        elif self.output_format == "toon":
            # استفاده از TOON format
            try:
                return encode(critical_data, {"indent": 2})
            except Exception as e:
                logger.warning("toon_encoding_failed", error=str(e), fallback="json")
                return json.dumps(critical_data, indent=2, ensure_ascii=False)
        
        elif self.output_format == "table":
            return self._format_as_table(critical_data)
        
        else:
            return json.dumps(critical_data, indent=2, ensure_ascii=False)

    def _format_as_table(self, data: Dict[str, Any]) -> str:
        """Format data as a simple table."""
        lines = []
        lines.append("+" + "-" * 68 + "+")
        lines.append(f"| {'Field':<30} | {'Value':<35} |")
        lines.append("+" + "-" * 68 + "+")
        
        for key, value in data.items():
            # Handle lists
            if isinstance(value, list):
                value_str = ", ".join(str(v) for v in value)
            else:
                value_str = str(value)
            
            # Truncate long values
            if len(value_str) > 33:
                value_str = value_str[:30] + "..."
            
            lines.append(f"| {key:<30} | {value_str:<35} |")
        
        lines.append("+" + "-" * 68 + "+")
        return "\n".join(lines)

    def save_to_file_if_enabled(
        self, 
        critical_data: Dict[str, Any], 
        offset: int
    ) -> Optional[str]:
        """Save critical data to file if enabled."""
        if not self.save_to_file:
            return None
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Determine file extension
        ext_map = {
            "json": "json",
            "yaml": "yaml",
            "toon": "toon",
            "table": "txt"
        }
        ext = ext_map.get(self.output_format, "json")
        
        filename = self.output_dir / f"alert_{timestamp}_{offset}.{ext}"
        
        try:
            output_text = self.format_output(critical_data)
            
            with open(filename, "w", encoding="utf-8") as f:
                f.write(output_text)
            
            logger.info(
                "alert_saved_to_file",
                filename=str(filename),
                offset=offset,
                format=self.output_format
            )
            
            return str(filename)
        
        except Exception as e:
            logger.error(
                "file_save_error",
                filename=str(filename),
                error=str(e)
            )
            return None

    def process_message(self, msg: Message) -> None:
        start_time = time.time()
        
        try:
            raw_value = msg.value()
            if not raw_value:
                return

            payload_text = raw_value.decode("utf-8", errors="replace")
            
            # Parse JSON payload
            try:
                payload = json.loads(payload_text)
            except json.JSONDecodeError as e:
                raise ProcessingError(f"Invalid JSON payload: {e}")
            
            # Extract critical fields
            critical_data = self.extract_critical_fields(payload)
            
            elapsed = time.time() - start_time
            
            # Format output
            formatted_output = self.format_output(critical_data)
            
            # Save to file if enabled
            saved_file = self.save_to_file_if_enabled(critical_data, msg.offset())
            
            # Display results
            clean_log("📨 New alert received")
            clean_log(f"   Topic: {msg.topic()}")
            clean_log(f"   Partition: {msg.partition()}")
            clean_log(f"   Offset: {msg.offset()}")
            clean_log(f"⚡ Extracted in {elapsed:.3f}s")
            
            if saved_file:
                clean_log(f"💾 Saved to: {saved_file}")
            
            clean_log("=" * 70)
            clean_log(f"🔍 Critical Fields ({self.output_format.upper()}):")
            print()
            print(formatted_output)
            print()
            clean_log("=" * 70)
            print()
            
            # Log for debugging
            logger.info(
                "critical_fields_extracted",
                topic=msg.topic(),
                partition=msg.partition(),
                offset=msg.offset(),
                fields_count=len(critical_data),
                output_format=self.output_format,
                saved_to_file=saved_file is not None,
                processing_time=round(elapsed, 3)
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
            "critical_alert_processing_error",
            topic=msg.topic(),
            partition=msg.partition(),
            offset=msg.offset(),
            error=str(error),
            error_type=type(error).__name__,
        )
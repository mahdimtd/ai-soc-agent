from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class AlertModel(BaseModel):
    """Pydantic model that preserves complete alert data for AI analysis."""

    # Store the complete raw alert without any filtering
    raw_alert: dict[str, Any] = Field(
        default_factory=dict,
        description="Complete raw alert data from Kafka"
    )

    class Config:
        extra = "allow"  # Allow any additional fields
        populate_by_name = True
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }

    def get_alert_id(self) -> str | None:
        """Extract alert ID from raw alert."""
        return self.raw_alert.get("kibanaalertuuid") or self.raw_alert.get("_id")

    def get_alert_name(self) -> str | None:
        """Extract alert name from raw alert."""
        # Handle both flat and nested structures
        if "kibanaalertrulename" in self.raw_alert:
            return self.raw_alert.get("kibanaalertrulename")
        return self.raw_alert.get("_source", {}).get("kibana.alert.rule.name")

    def get_severity(self) -> str | None:
        """Extract severity from raw alert."""
        # Handle both flat and nested structures
        if "kibanaalertruleseverity" in self.raw_alert:
            return self.raw_alert.get("kibanaalertruleseverity")
        return self.raw_alert.get("_source", {}).get("kibana.alert.severity")

    def get_status(self) -> str | None:
        """Extract status from raw alert."""
        # Handle both flat and nested structures
        if "kibanaalertstatus" in self.raw_alert:
            return self.raw_alert.get("kibanaalertstatus")
        return self.raw_alert.get("_source", {}).get("kibana.alert.status")

    def get_rule_id(self) -> str | None:
        """Extract rule ID from raw alert."""
        # Handle both flat and nested structures
        if "kibanaalertruleuuid" in self.raw_alert:
            return self.raw_alert.get("kibanaalertruleuuid")
        return self.raw_alert.get("_source", {}).get("kibana.alert.rule.uuid")
    
    def get_risk_score(self) -> int | None:
        """Extract risk score from raw alert."""
        return self.raw_alert.get("kibanaalertriskscore")
    
    def get_process_info(self) -> dict[str, Any] | None:
        """Extract process information from raw alert."""
        return self.raw_alert.get("process")
    
    def get_host_info(self) -> dict[str, Any] | None:
        """Extract host information from raw alert."""
        return self.raw_alert.get("host")
    
    def get_user_info(self) -> dict[str, Any] | None:
        """Extract user information from raw alert."""
        return self.raw_alert.get("user")

    def get_complete_data_for_ai(self) -> dict[str, Any]:
        """Get complete raw alert data for AI agent analysis.
        
        This returns the EXACT data received from Kafka without any filtering.
        """
        return self.raw_alert
    
    def to_json_string(self) -> str:
        """Convert complete alert to JSON string for AI processing."""
        import json
        return json.dumps(self.raw_alert, indent=2, default=str)


class RawMessage(BaseModel):
    """Raw Kafka message wrapper."""

    topic: str
    partition: int
    offset: int
    key: bytes | None = None
    value: bytes | None = None
    timestamp: tuple[int, int] | None = None
    headers: list[tuple[str, bytes]] | None = None

    class Config:
        arbitrary_types_allowed = True
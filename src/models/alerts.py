from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class AlertModel(BaseModel):
    """Pydantic model for Elasticsearch alert messages."""

    alert_id: str | None = Field(default=None, alias="_id")
    timestamp: datetime = Field(default_factory=datetime.now)
    source: dict[str, Any] = Field(default_factory=dict, alias="_source")
    index: str | None = Field(default=None, alias="_index")
    score: float | None = Field(default=None, alias="_score")

    class Config:
        populate_by_name = True
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }

    def get_alert_name(self) -> str | None:
        """Extract alert name from source."""
        return self.source.get("kibana.alert.rule.name")

    def get_severity(self) -> str | None:
        """Extract severity from source."""
        return self.source.get("kibana.alert.severity")

    def get_status(self) -> str | None:
        """Extract status from source."""
        return self.source.get("kibana.alert.status")

    def get_rule_id(self) -> str | None:
        """Extract rule ID from source."""
        return self.source.get("kibana.alert.rule.uuid")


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
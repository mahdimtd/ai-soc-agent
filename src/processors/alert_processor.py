from src.models.alerts import AlertModel
from src.utils.logger import get_logger

logger = get_logger(__name__)


class AlertProcessor:
    """Process alert messages with business logic."""

    def __init__(self) -> None:
        """Initialize alert processor."""
        self.logger = get_logger(self.__class__.__name__)

    def process(self, alert: AlertModel) -> None:
        """Process an alert message."""
        self.logger.info(
            "processing_alert",
            alert_id=alert.alert_id,
            alert_name=alert.get_alert_name(),
            severity=alert.get_severity(),
            status=alert.get_status(),
            rule_id=alert.get_rule_id(),
        )

        # Business logic here
        severity = alert.get_severity()
        if severity:
            self._handle_by_severity(alert, severity)

        # Additional processing
        self._extract_metadata(alert)
        self._enrich_alert(alert)

    def _handle_by_severity(self, alert: AlertModel, severity: str) -> None:
        """Handle alert based on severity level."""
        if severity.lower() in ("critical", "high"):
            self.logger.warning(
                "high_severity_alert",
                alert_id=alert.alert_id,
                severity=severity,
                alert_name=alert.get_alert_name(),
            )
            # Send notification, escalate, etc.
            self._send_notification(alert)
        elif severity.lower() == "medium":
            self.logger.info("medium_severity_alert", alert_id=alert.alert_id)
        else:
            self.logger.debug("low_severity_alert", alert_id=alert.alert_id)

    def _extract_metadata(self, alert: AlertModel) -> None:
        """Extract and log metadata from alert."""
        metadata = {
            "alert_name": alert.get_alert_name(),
            "rule_id": alert.get_rule_id(),
            "status": alert.get_status(),
            "index": alert.index,
        }

        self.logger.debug("alert_metadata", **metadata)

    def _enrich_alert(self, alert: AlertModel) -> None:
        """Enrich alert with additional context."""
        # Add threat intelligence, CMDB data, etc.
        pass

    def _send_notification(self, alert: AlertModel) -> None:
        """Send notification for high-severity alerts."""
        # Implement notification logic (email, Slack, PagerDuty, etc.)
        self.logger.info(
            "notification_sent",
            alert_id=alert.alert_id,
            alert_name=alert.get_alert_name(),
        )

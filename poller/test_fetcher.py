import sys
import os
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'poller'))

from config import Config
from alert_fetcher import AlertFetcher

# Get client from config
es_client = Config.get_es_client()

# Create fetcher
fetcher = AlertFetcher(
    es_client=es_client,
    index_pattern=Config.ALERT_INDEX
)

# Fetch some recent alerts (last hour)
from datetime import datetime, timezone, timedelta
since = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()

alerts = fetcher.fetch_alerts(
    since=since,
    severities=Config.ALERT_SEVERITIES,
    max_size=10
)

print(f"Found {len(alerts)} alerts")
for alert in alerts:
    print(alert.get("kibana.alert.uuid", "no-uuid"), "-", alert.get("@timestamp"))
from elasticsearch import Elasticsearch
from typing import List, Dict, Optional
import logging
from .config import Config
# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class AlertFetcher:
    """
    Responsible for fetching security alerts from Elasticsearch.
    Uses an existing Elasticsearch client (recommended) or creates one if needed.
    """

    def __init__(self, es_client: Elasticsearch, index_pattern: str):
        """
        Initialize with an existing Elasticsearch client.
        
        Args:
            es_client: Pre-configured Elasticsearch client (from Config.get_es_client())
            index_pattern: Index pattern for alerts (e.g., ".internal.alerts-security.alerts-default-*")
        """
        self.es = es_client
        self.index_pattern = index_pattern

        # Test connection on initialization
        try:
            info = self.es.info()
            logger.info(f"Connected to Elasticsearch cluster: {info['cluster_name']} (v{info['version']['number']})")
        except Exception as e:
            logger.error(f"Failed to connect to Elasticsearch: {e}")
            raise

    def fetch_alerts(
        self,
        since: str,
        severities: Optional[List[str]] = None,
        statuses: Optional[List[str]] = None,
        max_size: int = 100
    ) -> List[Dict]:
        """
        Fetch new alerts since a given timestamp.

        Args:
            since: ISO format timestamp (UTC) to query from (@timestamp >= since)
            severities: List of severity levels to filter (e.g., ["high", "critical"])
            statuses: List of workflow statuses to filter (e.g., ["open"])
            max_size: Maximum number of alerts to return

        Returns:
            List of raw alert documents (_source)
        """
        # Build base query conditions
        must_conditions = [
            {
                "range": {
                    "@timestamp": {
                        "gte": since,
                        "format": "strict_date_optional_time"
                    }
                }
            }
        ]

        # Optional filters
        if severities:
            must_conditions.append({
                "terms": {"kibana.alert.severity": severities}
            })

        if statuses:
            must_conditions.append({
                "terms": {"kibana.alert.workflow_status": statuses}
            })

        # Full search query
        query = {
            "query": {
                "bool": {"must": must_conditions}
            },
            "sort": [{"@timestamp": {"order": "asc"}}],
            "size": max_size
        }

        try:
            logger.info(f"Fetching alerts since: {since} (max: {max_size})")
            response = self.es.search(
                index=self.index_pattern,
                body=query,
                request_timeout=30
            )

            hits = response["hits"]["hits"]
            alerts = [hit["_source"] for hit in hits]

            logger.info(f"Retrieved {len(alerts)} new alert(s)")
            return alerts

        except Exception as e:
            logger.error(f"Error during alert search: {e}")
            raise

    def parse_alert(self, alert: Dict) -> Dict:
        """
        Currently returns the raw alert without modification.
        Can be extended later for cleaning or enrichment.
        """
        return alert
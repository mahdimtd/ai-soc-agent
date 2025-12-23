import os
from dotenv import load_dotenv
from elasticsearch import Elasticsearch
import urllib3

# Disable SSL warnings for remote Elasticsearch
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


load_dotenv()

class Config:
    # Elasticsearch connection - loaded from .env 
    ES_HOST = os.getenv("ES_HOST2")         
    ES_USERNAME = os.getenv("ES_USERNAME2")  
    ES_PASSWORD = os.getenv("ES_PASSWORD2")  

    # Alert settings
    ALERT_INDEX = ".internal.alerts-security.alerts-default-*"
    POLLING_INTERVAL_SECONDS = 60

    # Query settings
    LOOKBACK_MINUTES = 1440
    MAX_ALERTS_PER_FETCH = 100

    # State file
    STATE_FILE = "alert_state.json"

    # Filters
    ALERT_SEVERITIES = ["low", "medium", "high", "critical"]
    ALERT_STATUSES = None  # Remove status filter for now

    # Agent settings
    AGENT_ENDPOINT = "http://localhost:8000/receive_alert"

    # Create and return Elasticsearch client
    @staticmethod
    def get_es_client():
        if not all([Config.ES_HOST, Config.ES_USERNAME, Config.ES_PASSWORD]):
            raise ValueError("Elasticsearch connection details are missing in .env file")

        return Elasticsearch(
            [Config.ES_HOST],
            basic_auth=(Config.ES_USERNAME, Config.ES_PASSWORD),  # Reliable for ES 8.x
            request_timeout=30,
            verify_certs=False,  # Critical for remote HTTPS without valid cert
            ssl_show_warn=False,  # Hide SSL warnings

        )

# Self-test when config.py is run directly (python config.py)
if __name__ == "__main__":
    try:
        es = Config.get_es_client()
        info = es.info()
        print("Connection successful!")
        print(f"Cluster name: {info['cluster_name']}")
        print(f"Version: {info['version']['number']}")
    except Exception as e:
        print("Connection failed!")
        print(f"Error: {e}")
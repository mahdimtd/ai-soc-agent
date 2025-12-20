from apscheduler.schedulers.background import BackgroundScheduler
import logging
import time
import pytz
import json
from typing import Dict
import sys
from pathlib import Path

# Add agent folder to Python path (NOT the .py file!)
agent_folder = Path(__file__).parent.parent / 'agent'
sys.path.insert(0, str(agent_folder))

from soc_agent import analyze_alert

# Relative imports - important!
from .config import Config
from .state_manager import StateManager
from .alert_fetcher import AlertFetcher

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Tehran timezone
TEHRAN_TZ = pytz.timezone('Asia/Tehran')

class AlertPoller:
    """Main class that periodically polls Elasticsearch for new security alerts"""

    def __init__(self):
        self.config = Config()
        self.state_manager = StateManager(self.config.STATE_FILE)

        # Use shared Elasticsearch client from config
        es_client = Config.get_es_client()

        self.alert_fetcher = AlertFetcher(
            es_client=es_client,
            index_pattern=self.config.ALERT_INDEX
        )

        self.scheduler = BackgroundScheduler()

    def poll_alerts(self):
        """Fetch new alerts and process them if not already handled"""
        try:
            logger.info("Starting alert polling cycle")

            last_poll_utc = self.state_manager.get_last_poll_time()
            last_poll_tehran = last_poll_utc.astimezone(TEHRAN_TZ)
            logger.info(f"Last successful poll (Tehran time): {last_poll_tehran}")
            logger.info(f"Querying alerts since (UTC): {last_poll_utc.isoformat()}")

            alerts = self.alert_fetcher.fetch_alerts(
                since=last_poll_utc.isoformat(),
                severities=self.config.ALERT_SEVERITIES,
                statuses=self.config.ALERT_STATUSES,
                max_size=self.config.MAX_ALERTS_PER_FETCH
            )

            new_processed_count = 0
            for alert in alerts:
                alert_id = alert.get('kibana.alert.uuid', 'unknown-id')

                if self.state_manager.is_processed(alert_id):
                    continue  # Skip already processed

                logger.info(f"New alert detected - ID: {alert_id}")
                self.process_alert_with_agent(alert, alert_id)
                self.state_manager.mark_processed(alert_id)
                new_processed_count += 1

            # Update last poll time and stats
            self.state_manager.update_last_poll_time()
            self.state_manager.update_stats()  # Success

            logger.info(f"Polling cycle complete. Processed {new_processed_count} new alert(s)")

        except Exception as e:
            logger.error(f"Error during polling cycle: {e}", exc_info=True)
            self.state_manager.update_stats(error=str(e))

    def prepare_alert_for_agent(self, raw_alert: Dict) -> str:
        """Convert raw Elasticsearch alert to clean, pretty-printed JSON string for LLM"""
        # Sort keys for consistent order (helps LLM understand structure better)
        return json.dumps(raw_alert, indent=2, ensure_ascii=False, sort_keys=True)

    # def process_alert_with_agent(self, alert_data: Dict, alert_id: str):
    #     """Send alert to AI agent for analysis"""
    #     try:
    #         logger.info(f"Sending alert {alert_id} to agent...")
            
    #         # Prepare clean JSON string
    #         clean_json = self.prepare_alert_for_agent(alert_data)
            
    #         # Log the formatted alert for debugging
    #         logger.info("=== RAW ALERT CONTENT START ===")
    #         logger.info(clean_json)
    #         logger.info("=== RAW ALERT CONTENT END ===")
            
    #         # TODO: Implement HTTP POST to agent API endpoint here
    #         # Example:
    #         # import requests
    #         # response = requests.post(
    #         #     self.config.AGENT_ENDPOINT,
    #         #     json={
    #         #         "alert_id": alert_id,
    #         #         "alert_json": clean_json,
    #         #         "timestamp": datetime.utcnow().isoformat()
    #         #     },
    #         #     timeout=30
    #         # )
            
    #         pass
            
    #     except Exception as e:
    #         logger.error(f"Failed to process alert {alert_id} with agent: {e}")
    def process_alert_with_agent(self, alert_data: Dict, alert_id: str):
        """Send alert to AI agent for analysis"""
        try:
            logger.info(f"Sending alert {alert_id} to agent...")
            
            clean_json = self.prepare_alert_for_agent(alert_data)
            
            # Call agent directly
            result = analyze_alert(clean_json)
            
            logger.info(f"Agent response: {result}")
            
        except Exception as e:
            logger.error(f"Failed to process alert {alert_id} with agent: {e}")
            

    def start(self):
        """Start the background scheduler and run initial poll"""
        logger.info("Starting Alert Poller")
        logger.info(f"Polling interval: {self.config.POLLING_INTERVAL_SECONDS} seconds")

        self.scheduler.add_job(
            func=self.poll_alerts,
            trigger='interval',
            seconds=self.config.POLLING_INTERVAL_SECONDS,
            id='alert_polling_job',
            max_instances=1,
            replace_existing=True
        )

        logger.info("Running initial poll")
        self.poll_alerts()

        self.scheduler.start()
        logger.info("Scheduler started and running in background")


if __name__ == "__main__":
    poller = AlertPoller()
    poller.start()

    print("Alert Poller is running. Press Ctrl+C to stop.")
    try:
        while True:
            time.sleep(1)
    except (KeyboardInterrupt, SystemExit):
        logger.info("Shutting down scheduler...")
        poller.scheduler.shutdown()
        print("Poller stopped.")

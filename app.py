from apscheduler.schedulers.background import BackgroundScheduler
import logging
import time
import pytz
import json
import os
from typing import Dict
from datetime import datetime, timezone
import sys
from pathlib import Path

# Setup paths
project_root = Path(__file__).parent
agent_folder = project_root / 'agent'
poller_folder = project_root / 'poller'

sys.path.insert(0, str(agent_folder))
sys.path.insert(0, str(poller_folder))

from soc_agent_langfuse import analyze_alert
from config import Config
from state_manager import StateManager
from alert_fetcher import AlertFetcher
from alert_cleaner import prepare_alert_for_agent

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

TEHRAN_TZ = pytz.timezone('Asia/Tehran')


def check_and_reset_old_state(state_file='alert_state.json', max_age_minutes=60):
    """Reset state file if too old"""
    if not os.path.exists(state_file):
        logger.info("No previous state found - starting fresh")
        return
    
    try:
        with open(state_file, 'r') as f:
            state = json.load(f)
        
        last_time = datetime.fromisoformat(state['last_poll_time'])
        now = datetime.now(timezone.utc)
        age_minutes = (now - last_time).total_seconds() / 60
        
        if age_minutes > max_age_minutes:
            os.remove(state_file)
            logger.info(f"Old state cleared (was {int(age_minutes)} minutes old)")
        else:
            logger.info(f"Continuing from last poll ({int(age_minutes)} minutes ago)")
    
    except Exception as e:
        logger.warning(f"State file error ({e}) - removing and starting fresh")
        os.remove(state_file)


class AlertPoller:

    def __init__(self):
        self.config = Config()
        self.state_manager = StateManager(self.config.STATE_FILE)
        es_client = Config.get_es_client()
        self.alert_fetcher = AlertFetcher(
            es_client=es_client,
            index_pattern=self.config.ALERT_INDEX
        )
        self.scheduler = BackgroundScheduler()

    def poll_alerts(self):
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
                    continue

                logger.info(f"New alert detected - ID: {alert_id}")
                self.process_alert_with_agent(alert, alert_id)
                self.state_manager.mark_processed(alert_id)
                new_processed_count += 1

            self.state_manager.update_last_poll_time()
            self.state_manager.update_stats()
            logger.info(f"Polling cycle complete. Processed {new_processed_count} new alert(s)")

        except Exception as e:
            logger.error(f"Error during polling cycle: {e}", exc_info=True)
            self.state_manager.update_stats(error=str(e))

    def process_alert_with_agent(self, alert_data: Dict, alert_id: str):
        try:
            logger.info(f"Processing alert {alert_id}...")
            clean_json = prepare_alert_for_agent(alert_data)
            logger.info("=== SENDING TO AGENT ===")
            logger.info(f"Alert size: {len(clean_json)} characters")
            
            logger.info("Analyzing alert with SOC agent...")
            agent_response = analyze_alert(clean_json)
            
            logger.info("=== AGENT ANALYSIS ===")
            print(agent_response)
            logger.info("=== ANALYSIS COMPLETE ===")

        except Exception as e:
            logger.error(f"Failed to process alert {alert_id}: {e}", exc_info=True)

    def start(self):
        logger.info("Starting Alert Poller with SOC Agent")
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
    check_and_reset_old_state(max_age_minutes=5)
    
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
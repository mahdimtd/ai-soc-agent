# poller/state_manager.py

import json
import os
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict

# Tehran timezone offset (IRST)
TEHRAN_OFFSET = timedelta(hours=3, minutes=30)

class StateManager:
    """
    Manages persistent state to avoid duplicate alert processing.
    Supports both UTC and Tehran (IRST) timezone operations.
    """

    def __init__(self, state_file: str = "alert_state.json"):
        self.state_file = state_file
        self.state = self._load_state()

    def _load_state(self) -> Dict:
        """Load state from JSON file or create default if missing/corrupted"""
        if os.path.exists(self.state_file):
            try:
                with open(self.state_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"Warning: Could not load state file '{self.state_file}': {e}")
                return self._create_default_state()
        else:
            return self._create_default_state()

    def _create_default_state(self) -> Dict:
        """Create initial state structure"""
        now_utc = datetime.now(timezone.utc).isoformat()
        return {
            "last_poll_time": now_utc,
            "processed_alert_ids": [],
            "stats": {
                "total_processed": 0,
                "last_error": None,
                "last_successful_poll": None
            }
        }

    def save_state(self) -> None:
        """Save current state to JSON file"""
        try:
            with open(self.state_file, 'w', encoding='utf-8') as f:
                json.dump(self.state, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"Error saving state to '{self.state_file}': {e}")

    # --- UTC methods ---
    def get_last_poll_time(self) -> datetime:
        """Get last poll time as UTC datetime object"""
        last = self.state.get("last_poll_time")
        if last:
            return datetime.fromisoformat(last)
        return datetime.now(timezone.utc)

    def update_last_poll_time(self, dt: Optional[datetime] = None) -> None:
        """Update last poll time using UTC"""
        if dt is None:
            dt = datetime.now(timezone.utc)
        self.state["last_poll_time"] = dt.astimezone(timezone.utc).isoformat()
        self.save_state()

    # --- Tehran timezone methods ---
    def get_last_poll_time_tehran(self) -> datetime:
        """Get last poll time converted to Tehran timezone"""
        last_utc = self.get_last_poll_time()
        return last_utc.astimezone(timezone(TEHRAN_OFFSET))

    def update_last_poll_time_tehran(self, dt: Optional[datetime] = None) -> None:
        """Update last poll time from a Tehran-local datetime"""
        if dt is None:
            dt = datetime.now(timezone(TEHRAN_OFFSET))
        dt_utc = dt.astimezone(timezone.utc)
        self.state["last_poll_time"] = dt_utc.isoformat()
        self.save_state()

    # --- Alert tracking ---
    def is_processed(self, alert_id: str) -> bool:
        """Check if an alert has already been processed"""
        return alert_id in self.state.get("processed_alert_ids", [])

    def mark_processed(self, alert_id: str) -> None:
        """Mark an alert as processed and update stats"""
        processed_ids = self.state.setdefault("processed_alert_ids", [])
        if alert_id not in processed_ids:
            processed_ids.append(alert_id)
            # Limit memory usage: keep only last 10,000 IDs
            if len(processed_ids) > 10000:
                self.state["processed_alert_ids"] = processed_ids[-5000:]
            self.state["stats"]["total_processed"] += 1
            self.save_state()

    # --- Statistics ---
    def update_stats(self, error: Optional[str] = None) -> None:
        """Update success or error timestamp"""
        if error:
            self.state["stats"]["last_error"] = error
        else:
            self.state["stats"]["last_successful_poll"] = datetime.now(timezone.utc).isoformat()
        self.save_state()

    def get_stats(self) -> Dict:
        """Return current statistics"""
        return self.state.get("stats", {})
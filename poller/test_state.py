# test_state.py

import sys
import os

# Add the 'poller' directory to Python path
current_dir = os.path.dirname(os.path.abspath(__file__))
poller_dir = os.path.join(current_dir, 'poller')
sys.path.append(poller_dir)

from state_manager import StateManager

# Test
state = StateManager("test_state.json")

print("Last poll (Tehran):", state.get_last_poll_time_tehran())
state.mark_processed("test-alert-123")
print("Stats:", state.get_stats())
print("Processed IDs:", state.state.get("processed_alert_ids", []))
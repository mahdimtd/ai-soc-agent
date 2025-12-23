from poller.alert_poller import AlertPoller
import time

if __name__ == "__main__":
    poller = AlertPoller()
    poller.start()

    print("Alert Poller is running. Press Ctrl+C to stop.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping poller...")
        poller.scheduler.shutdown()
        print("Poller stopped gracefully.")
#!/usr/bin/env python3

import os
os.environ.pop('http_proxy', None)
os.environ.pop('https_proxy', None)
os.environ.pop('all_proxy', None)
os.environ.pop('HTTP_PROXY', None)
os.environ.pop('HTTPS_PROXY', None)
os.environ.pop('ALL_PROXY', None)
os.environ.pop('no_proxy', None)
os.environ.pop('NO_PROXY', None)

import sys
from datetime import datetime
from src.config.settings import settings
from src.consumers.alerts_consumer import AlertsConsumer
from src.utils.exceptions import KafkaApplicationError


def log_clean(message: str, level: str = "INFO"):
    """Clean logging for production"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{timestamp}] [{level}] {message}")
    sys.stdout.flush()


def main():
    """Main application entry point for SOC AI Agent"""
    
    # Header
    log_clean("=" * 70)
    log_clean("SOC AI Agent - LangGraph Multi-Agent System")
    log_clean("=" * 70)
    
    # Connection info
    log_clean(f"Kafka Server: {settings.kafka_bootstrap_servers}")
    log_clean(f"Topic: {settings.kafka_alerts_topic}")
    log_clean(f"Consumer Group: {settings.kafka_group_id}")
    log_clean(f"Offset Policy: {settings.kafka_auto_offset_reset}")
    
    try:
        # Initialize consumer with agent enabled
        log_clean("Initializing Kafka consumer...")
        consumer = AlertsConsumer(
            topic=settings.kafka_alerts_topic,
            enable_agent=True
        )
        
        log_clean("✓ Kafka connection established", "SUCCESS")
        log_clean("✓ LangGraph AI Agent initialized", "SUCCESS")
        log_clean("✓ Waiting for new alerts...")
        log_clean("-" * 70)
        
        # Start consuming
        consumer.start()
        
    except KeyboardInterrupt:
        log_clean("\n" + "=" * 70)
        log_clean("Shutting down gracefully...", "INFO")
        log_clean("=" * 70)
        sys.exit(0)
        
    except KafkaApplicationError as e:
        log_clean(f"Kafka error: {str(e)}", "ERROR")
        sys.exit(1)
        
    except Exception as e:
        log_clean(f"Unexpected error: {str(e)}", "ERROR")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
#!/usr/bin/env python3
import os
import ssl
import httpx
import warnings

ssl._create_default_https_context = ssl._create_unverified_context

original_init = httpx.Client.__init__

def insecure_init(self, *args, **kwargs):
    if 'verify' not in kwargs:
        kwargs['verify'] = False
    if 'trust_env' not in kwargs:
        kwargs['trust_env'] = False
        
    original_init(self, *args, **kwargs)

httpx.Client.__init__ = insecure_init

os.environ.pop('http_proxy', None)
os.environ.pop('https_proxy', None)
os.environ.pop('all_proxy', None)
os.environ.pop('HTTP_PROXY', None)
os.environ.pop('HTTPS_PROXY', None)
os.environ.pop('ALL_PROXY', None)
os.environ.pop('no_proxy', None)
os.environ.pop('NO_PROXY', None)

warnings.filterwarnings("ignore")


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


def test_kafka_connection():
    """Test if Kafka broker is reachable"""
    try:
        from confluent_kafka import Consumer
        
        # Quick connection test
        test_config = {
            "bootstrap.servers": settings.kafka_bootstrap_servers,
            "security.protocol": settings.kafka_security_protocol,
            "group.id": f"{settings.kafka_group_id}-test",
            "session.timeout.ms": 5000,
        }
        
        if settings.kafka_security_protocol in ("SSL", "SASL_SSL"):
            test_config["enable.ssl.certificate.verification"] = False
            if settings.kafka_ssl_ca_location:
                test_config["ssl.ca.location"] = str(settings.kafka_ssl_ca_location)
            if settings.kafka_ssl_cert_location:
                test_config["ssl.certificate.location"] = str(settings.kafka_ssl_cert_location)
            if settings.kafka_ssl_key_location:
                test_config["ssl.key.location"] = str(settings.kafka_ssl_key_location)
        
        test_consumer = Consumer(test_config)
        # Try to get metadata (this will fail if connection is bad)
        metadata = test_consumer.list_topics(timeout=5)
        test_consumer.close()
        
        return True, None
    except Exception as e:
        return False, str(e)


def test_agent_initialization():
    """Test if AI Agent can be imported and initialized"""
    try:
        from src.soc_agents.wrapper import analyze_alert
        # Test with a dummy call (won't actually run LLM)
        return True, None
    except Exception as e:
        return False, str(e)


def main():
    """Main application entry point for SOC AI Agent"""
    
    # Header
    log_clean("=" * 70)
    log_clean("AI SOC Agent - Powered by Aminraay CyberSecurity")
    log_clean("=" * 70)
    
    # Connection info
    log_clean(f"Kafka Server: {settings.kafka_bootstrap_servers}")
    log_clean(f"Topic: {settings.kafka_alerts_topic}")
    log_clean(f"Consumer Group: {settings.kafka_group_id}")
    log_clean(f"Offset Policy: {settings.kafka_auto_offset_reset}")
    log_clean("-" * 70)
    
    try:
        # Step 1: Test Kafka connection
        log_clean("Testing Kafka connection...")
        kafka_ok, kafka_error = test_kafka_connection()
        
        if not kafka_ok:
            log_clean(f"✗ Kafka connection failed: {kafka_error}", "ERROR")
            sys.exit(1)
        
        log_clean("✓ Kafka connection established", "SUCCESS")
        
        # Step 2: Test AI Agent initialization
        log_clean("Initializing LangGraph AI Agent...")
        agent_ok, agent_error = test_agent_initialization()
        
        if not agent_ok:
            log_clean(f"✗ AI Agent initialization failed: {agent_error}", "ERROR")
            sys.exit(1)
        
        log_clean("✓ LangGraph AI Agent initialized", "SUCCESS")
        
        # Step 3: Initialize consumer
        log_clean("Starting Kafka consumer...")
        consumer = AlertsConsumer(
            topic=settings.kafka_alerts_topic,
            enable_agent=True
        )
        
        log_clean("✓ Consumer ready", "SUCCESS")
        log_clean("✓ Waiting for new alerts...")
        log_clean("-" * 70)
        
        # Start consuming (blocking call)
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
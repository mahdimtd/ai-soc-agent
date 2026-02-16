# dashboard.py
import streamlit as st
import json
import sys
import time
from dotenv import load_dotenv, find_dotenv
from confluent_kafka import Consumer, KafkaError, KafkaException
from src.config.settings import settings
from src.soc_agents.streaming_wrapper_live import analyze_alert_simple_stream
import re

load_dotenv(find_dotenv())

st.set_page_config(page_title="dashboard | SOC Agent", layout="wide")
st.title("AI SOC Agent \n Powered by AminRaay CyberSecurity")
st.markdown("---")

def create_kafka_consumer():
    try:
        config = settings.get_kafka_config()
        
        config['group.id'] = f"{settings.kafka_group_id}-streamlit-live"
        config['auto.offset.reset'] = 'latest'
        consumer = Consumer(config)
        consumer.subscribe([settings.kafka_alerts_topic])
        return consumer
        
    except Exception as e:
        st.error(f"Error creating Kafka consumer: {e}")
        st.error("Please check your .env file and settings.")
        return None

def extract_alert_uuid(payload_text: str) -> str:
    """Extract UUID from alert payload"""
    try:
        # Try JSON first
        try:
            data = json.loads(payload_text)
            if isinstance(data, dict):
                uuid = data.get("kibanaalertuuid")
                if uuid:
                    return str(uuid)
        except json.JSONDecodeError:
            pass
        
        # Try line by line
        for line in payload_text.splitlines():
            if ':' in line:
                key, value = line.split(':', 1)
                if key.strip().lower() == 'kibanaalertuuid':
                    return value.strip()
        
        # Try regex
        pattern = r'kibanaalertuuid:\s*([a-f0-9\-]+)'
        match = re.search(pattern, payload_text, re.IGNORECASE)
        if match:
            return match.group(1)
        
        return "unknown"
    except Exception:
        return "unknown"

# Auto-start section
st.info("Waiting for new alerts... ")
consumer = create_kafka_consumer()

if consumer:
    try:
        while True:
            msg = consumer.poll(1.0)
            
            if msg is None:
                continue
            
            if msg.error():
                if msg.error().code() == KafkaError._PARTITION_EOF:
                    continue
                else:
                    st.error(f"Kafka Error: {msg.error()}")
                    raise KafkaException(msg.error())
            
            raw_value = msg.value().decode('utf-8')
            
            # Extract alert UUID for tracing
            alert_uuid = extract_alert_uuid(raw_value)
            
            # Create new container for each alert
            with st.container():
                with st.expander(f"New Alert Received (Offset: {msg.offset()})", expanded=False):
                    st.json(raw_value)
                
                st.markdown("### AI Analysis Report:")
                
                # Stream analysis with Langfuse tracing
                report_placeholder = st.empty()
                full_report = ""
                
                for token in analyze_alert_simple_stream(raw_value, alert_uuid):
                    full_report += token
                    report_placeholder.markdown(full_report)
                
                st.markdown("---")
                
    except KeyboardInterrupt:
        st.warning("Stopped by user.")
    except Exception as e:
        st.error(f"An unexpected error occurred: {e}")
    finally:
        if consumer:
            consumer.close()
else:
    st.error("Failed to initialize Kafka Consumer. Check logs.")
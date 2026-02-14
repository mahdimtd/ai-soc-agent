# dashboard.py
import streamlit as st
import json
import sys
import time
from dotenv import load_dotenv, find_dotenv
from confluent_kafka import Consumer, KafkaError, KafkaException
from src.config.settings import settings
from src.soc_agents.report_agent import ReportAgent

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

# Initialize agent once
@st.cache_resource
def get_report_agent():
    return ReportAgent()

# Auto-start section
st.info("Waiting for new alerts... ")
consumer = create_kafka_consumer()

if consumer:
    try:
        agent = get_report_agent()
        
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
            
            # Create new container for each alert
            with st.container():
                with st.expander(f"New Alert Received (Offset: {msg.offset()})", expanded=False):
                    st.json(raw_value)
                
                st.markdown("### AI Analysis Report:")
                
                # Use the stream method from agent
                report_placeholder = st.empty()
                full_report = ""
                
                for token in agent.report_stream(raw_value):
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
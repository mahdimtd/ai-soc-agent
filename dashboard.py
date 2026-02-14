# dashboard.py
import streamlit as st
import json
import sys
import time
from dotenv import load_dotenv, find_dotenv
from confluent_kafka import Consumer, KafkaError, KafkaException

from src.config.settings import settings
from src.soc_agents.report_agent import ReportAgent
from langchain_core.messages import HumanMessage, SystemMessage

load_dotenv(find_dotenv())

st.set_page_config(page_title="dashboard | SOC Agent", layout="wide")

st.title("AI SOC Agent \n Powered by AminRaay CyberSecurity",)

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


def process_live_alert_stream(alert_json_str):
    try:
        agent = ReportAgent()
        
        messages = [
            SystemMessage(content=agent.system_prompt),
            HumanMessage(content=alert_json_str)
        ]
        
        full_text = ""
        for chunk in agent.llm.stream(messages):
            if chunk.content:
                token = chunk.content
                full_text += token
                yield token 
                
    except Exception as e:
        yield f"\n\n[Error during AI analysis: {str(e)}]"


# Auto-start section
st.info("Waiting for new alerts... ")

consumer = create_kafka_consumer()

if consumer:
    try:
        output_container = st.container()
        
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
            
            with output_container:
                with st.expander(f"New Alert Received (Offset: {msg.offset()})", expanded=False):
                    st.json(raw_value)
                
                st.markdown("### AI Analysis Report:")
                st.write_stream(process_live_alert_stream(raw_value))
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
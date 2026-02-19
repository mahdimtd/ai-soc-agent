import asyncio
import json
import logging
import os
import uuid
from datetime import datetime, timezone
from typing import Any, AsyncGenerator

from confluent_kafka import Consumer, KafkaError
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_ollama import ChatOllama
from pydantic import BaseModel, Field

from src.config.settings import settings
from src.consumers.alerts_consumer import extract_alert_uuid
from src.soc_agents.streaming_wrapper_live import analyze_alert_simple_stream

app = FastAPI(title="AI SOC Agent Web UI")
app.mount("/ui", StaticFiles(directory="ui"), name="ui")
logger = logging.getLogger(__name__)
question_llm: ChatOllama | None = None


class AlertQuestionRequest(BaseModel):
    alert_id: str | None = Field(default=None, max_length=256)
    alert_uuid: str | None = Field(default=None, max_length=128)
    raw_alert: str = Field(min_length=1, max_length=200000)
    report_text: str = Field(default="", max_length=200000)
    question: str = Field(min_length=1, max_length=4000)


def _get_question_llm() -> ChatOllama:
    global question_llm
    if question_llm is not None:
        return question_llm

    base_url = (os.getenv("Amin_RAAY_API_BASE") or "").strip()
    if not base_url:
        raise RuntimeError("Amin_RAAY_API_BASE is not configured.")

    question_llm = ChatOllama(
        model="qwen2.5:32b-instruct",
        temperature=0.0,
        base_url=base_url,
        keep_alive="1h",
    )
    return question_llm


def _llm_content_to_text(response: Any) -> str:
    if isinstance(response, str):
        return response

    content = getattr(response, "content", response)
    if isinstance(content, str):
        return content

    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                text_part = item.get("text")
                if isinstance(text_part, str):
                    parts.append(text_part)
        return "".join(parts).strip()

    return str(content)


def _build_question_messages(payload: AlertQuestionRequest) -> list[SystemMessage | HumanMessage]:
    report_text = payload.report_text.strip() or "No report generated yet."
    return [
        SystemMessage(
            content=(
                "You are a SOC analyst assistant. "
                "Answer only using the provided alert and report context. "
                "If evidence is insufficient, clearly say so. "
                "Respond in Persian. Keep it practical and concise."
            )
        ),
        HumanMessage(
            content=(
                "Raw Alert:\n"
                f"{payload.raw_alert.strip()}\n\n"
                "Generated SOC Report:\n"
                f"{report_text}\n\n"
                "User Question:\n"
                f"{payload.question.strip()}\n\n"
                "Provide a direct answer grounded in this context."
            )
        ),
    ]


def _sse_event(event: str, data: dict) -> str:
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"


def _create_kafka_consumer(connection_id: str) -> Consumer:
    config = settings.get_kafka_config()
    # Keep dashboard-compatible offsets, but isolate this UI stream
    # so it does not compete with any running dashboard instance.
    config["group.id"] = f"{settings.kafka_group_id}-web-ui-{connection_id}"
    config["auto.offset.reset"] = "latest"
    consumer = Consumer(config)
    consumer.subscribe([settings.kafka_alerts_topic])
    return consumer


async def _stream_analysis_tokens(alert_json: str, alert_uuid: str) -> AsyncGenerator[str, None]:
    iterator = iter(analyze_alert_simple_stream(alert_json, alert_uuid))
    sentinel = object()
    while True:
        token = await asyncio.to_thread(lambda: next(iterator, sentinel))
        if token is sentinel:
            break
        yield token


@app.get("/")
def root() -> FileResponse:
    return FileResponse(
        "ui/index.html",
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.get("/api/health")
def health() -> JSONResponse:
    return JSONResponse(
        {
            "status": "ok",
            "time": datetime.now(timezone.utc).isoformat(),
            "topic": settings.kafka_alerts_topic,
        }
    )


@app.post("/api/alert-question")
async def ask_alert_question(payload: AlertQuestionRequest) -> JSONResponse:
    question = payload.question.strip()
    raw_alert = payload.raw_alert.strip()

    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")
    if not raw_alert:
        raise HTTPException(status_code=400, detail="raw_alert cannot be empty.")

    try:
        llm = _get_question_llm()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    messages = _build_question_messages(payload)

    try:
        response = await asyncio.to_thread(llm.invoke, messages)
        answer_text = _llm_content_to_text(response).strip() or "پاسخی تولید نشد."
        return JSONResponse(
            {
                "answer": answer_text,
                "time": datetime.now(timezone.utc).isoformat(),
                "alert_id": payload.alert_id,
                "alert_uuid": payload.alert_uuid,
            }
        )
    except Exception as exc:
        logger.exception(
            "alert_question_failed alert_id=%s alert_uuid=%s",
            payload.alert_id,
            payload.alert_uuid,
        )
        raise HTTPException(status_code=500, detail=f"Question answering failed: {exc}") from exc


@app.get("/api/stream")
async def stream_alerts(request: Request) -> StreamingResponse:
    async def event_generator() -> AsyncGenerator[str, None]:
        connection_id = uuid.uuid4().hex[:10]
        try:
            consumer = _create_kafka_consumer(connection_id)
        except Exception as exc:
            yield _sse_event(
                "app_error",
                {
                    "message": f"Kafka consumer initialization failed: {exc}",
                    "time": datetime.now(timezone.utc).isoformat(),
                },
            )
            return

        yield _sse_event(
            "status",
            {
                "message": "Connected. Waiting for incoming alerts...",
                "topic": settings.kafka_alerts_topic,
                "connection_id": connection_id,
                "time": datetime.now(timezone.utc).isoformat(),
            },
        )
        logger.info("sse_stream_connected connection_id=%s topic=%s", connection_id, settings.kafka_alerts_topic)

        idle_ticks = 0

        try:
            while True:
                if await request.is_disconnected():
                    break

                msg = await asyncio.to_thread(consumer.poll, 1.0)
                if msg is None:
                    idle_ticks += 1
                    # Keep-alive ping for browsers/proxies during idle periods.
                    if idle_ticks >= 15:
                        idle_ticks = 0
                        yield _sse_event(
                            "ping",
                            {"time": datetime.now(timezone.utc).isoformat()},
                        )
                    continue
                idle_ticks = 0

                if msg.error():
                    if msg.error().code() == KafkaError._PARTITION_EOF:
                        continue
                    yield _sse_event(
                        "app_error",
                        {
                            "message": str(msg.error()),
                            "time": datetime.now(timezone.utc).isoformat(),
                        },
                    )
                    continue

                raw_value = msg.value().decode("utf-8", errors="replace")
                alert_uuid = extract_alert_uuid(raw_value)
                alert_id = f"{alert_uuid}-{msg.partition()}-{msg.offset()}"
                logger.info(
                    "alert_received connection_id=%s topic=%s partition=%s offset=%s alert_uuid=%s",
                    connection_id,
                    msg.topic(),
                    msg.partition(),
                    msg.offset(),
                    alert_uuid,
                )

                yield _sse_event(
                    "alert",
                    {
                        "id": alert_id,
                        "uuid": alert_uuid,
                        "topic": msg.topic(),
                        "partition": msg.partition(),
                        "offset": msg.offset(),
                        "received_at": datetime.now(timezone.utc).isoformat(),
                        "raw_alert": raw_value,
                    },
                )

                yield _sse_event(
                    "status",
                    {
                        "id": alert_id,
                        "message": "Generating SOC report...",
                        "time": datetime.now(timezone.utc).isoformat(),
                    },
                )

                try:
                    async for token in _stream_analysis_tokens(raw_value, alert_uuid):
                        if await request.is_disconnected():
                            return
                        yield _sse_event("token", {"id": alert_id, "token": token})
                except Exception as exc:
                    yield _sse_event(
                        "app_error",
                        {
                            "id": alert_id,
                            "message": f"Analysis failed: {exc}",
                            "time": datetime.now(timezone.utc).isoformat(),
                        },
                    )
                    continue

                yield _sse_event(
                    "done",
                    {
                        "id": alert_id,
                        "message": "Analysis complete",
                        "time": datetime.now(timezone.utc).isoformat(),
                    },
                )
                logger.info("alert_processed connection_id=%s alert_id=%s", connection_id, alert_id)

        finally:
            consumer.close()
            logger.info("sse_stream_closed connection_id=%s", connection_id)

    return StreamingResponse(event_generator(), media_type="text/event-stream")

import asyncio
import json
import uuid
from datetime import datetime, timezone
from typing import AsyncGenerator

from confluent_kafka import Consumer, KafkaError
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from src.config.settings import settings
from src.consumers.alerts_consumer import extract_alert_uuid
from src.soc_agents.streaming_wrapper_live import analyze_alert_simple_stream

app = FastAPI(title="AI SOC Agent Web UI")
app.mount("/ui", StaticFiles(directory="ui"), name="ui")


def _sse_event(event: str, data: dict) -> str:
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"


def _create_kafka_consumer(connection_id: str) -> Consumer:
    config = settings.get_kafka_config()
    # Use a unique group per browser stream to avoid partition stealing
    # when the browser reconnects or multiple tabs are open.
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
    return FileResponse("ui/index.html")


@app.get("/api/health")
def health() -> JSONResponse:
    return JSONResponse(
        {
            "status": "ok",
            "time": datetime.now(timezone.utc).isoformat(),
            "topic": settings.kafka_alerts_topic,
        }
    )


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

        finally:
            consumer.close()

    return StreamingResponse(event_generator(), media_type="text/event-stream")

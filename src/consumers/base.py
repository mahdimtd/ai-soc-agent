import signal
import sys
from abc import ABC, abstractmethod
from typing import Any

from confluent_kafka import Consumer, KafkaError, KafkaException, Message, OFFSET_END
from prometheus_client import Counter, Histogram, start_http_server

from src.config.settings import settings
from src.utils.exceptions import ConfigurationError, ConsumerError
from src.utils.logger import get_logger

logger = get_logger(__name__)


# Prometheus metrics
messages_consumed = Counter(
    "kafka_messages_consumed_total",
    "Total number of messages consumed",
    ["topic", "status"]
)
message_processing_time = Histogram(
    "kafka_message_processing_seconds",
    "Time spent processing messages",
    ["topic"]
)


class BaseConsumer(ABC):
    """Base Kafka consumer with SSL support and graceful shutdown."""

    def __init__(self, topics: list[str]) -> None:
        """Initialize consumer."""
        self.topics = topics
        self.running = False
        self.consumer: Consumer | None = None
        self.logger = get_logger(self.__class__.__name__)
        self._initial_assign_done = False

        # Setup signal handlers
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

    def _signal_handler(self, signum: int, frame: Any) -> None:
        """Handle shutdown signals."""
        self.logger.info("shutdown_signal_received", signal=signum)
        self.stop()

    def _create_consumer(self) -> Consumer:
        """Create and configure Kafka consumer."""
        try:
            config = settings.get_kafka_config()
            # self.logger.info(
            #     "creating_consumer",
            #     bootstrap_servers=config["bootstrap.servers"],
            #     security_protocol=config["security.protocol"],
            #     group_id=config["group.id"],
            # )
            return Consumer(config)
        except Exception as e:
            raise ConfigurationError(f"Failed to create consumer: {e}") from e

    def start(self) -> None:
        """Start consuming messages."""
        try:
            self.consumer = self._create_consumer()
            self.consumer.subscribe(self.topics, on_assign=self._on_assign)
            self.running = True

            # Start Prometheus metrics server
            if settings.metrics_enabled:
                start_http_server(settings.metrics_port)
                # self.logger.info("metrics_server_started", port=settings.metrics_port)

            # self.logger.info("consumer_started", topics=self.topics)
            self._consume_loop()

        except Exception as e:
            self.logger.error("consumer_start_failed", error=str(e))
            raise ConsumerError(f"Failed to start consumer: {e}") from e
        finally:
            self._cleanup()

    def _on_assign(self, consumer: Consumer, partitions: list) -> None:
        """Assign partitions; start from end on first assignment to skip backlog."""
        if not self._initial_assign_done:
            for partition in partitions:
                partition.offset = OFFSET_END
            self._initial_assign_done = True
        #     self.logger.info(
        #         "partition_assignment_seek_end",
        #         partitions=[f"{p.topic}:{p.partition}" for p in partitions],
        #     )
        # else:
        #     self.logger.info(
        #         "partition_assignment",
        #         partitions=[f"{p.topic}:{p.partition}" for p in partitions],
        #     )
        consumer.assign(partitions)

    def _consume_loop(self) -> None:
        """Main consumption loop."""
        while self.running:
            try:
                msg = self.consumer.poll(timeout=1.0)

                if msg is None:
                    continue

                if msg.error():
                    self._handle_error(msg)
                    continue

                self._process_message(msg)

            except KeyboardInterrupt:
                self.logger.info("keyboard_interrupt_received")
                break
            except Exception as e:
                self.logger.error("consume_loop_error", error=str(e), exc_info=True)
                continue

    def _handle_error(self, msg: Message) -> None:
        """Handle Kafka errors."""
        error = msg.error()
        if error.code() == KafkaError._PARTITION_EOF:
            self.logger.debug(
                "partition_eof",
                topic=msg.topic(),
                partition=msg.partition(),
                offset=msg.offset(),
            )
        else:
            self.logger.error("kafka_error", error=str(error))
            messages_consumed.labels(topic=msg.topic(), status="error").inc()
            raise KafkaException(error)

    def _process_message(self, msg: Message) -> None:
        """Process a single message."""
        try:
            with message_processing_time.labels(topic=msg.topic()).time():
                # self.logger.debug(
                #     "message_received",
                #     topic=msg.topic(),
                #     partition=msg.partition(),
                #     offset=msg.offset(),
                # )

                self.process_message(msg)
                messages_consumed.labels(topic=msg.topic(), status="success").inc()

        except Exception as e:
            self.logger.error(
                "message_processing_failed",
                topic=msg.topic(),
                partition=msg.partition(),
                offset=msg.offset(),
                error=str(e),
                exc_info=True,
            )
            messages_consumed.labels(topic=msg.topic(), status="failed").inc()
            self.handle_processing_error(msg, e)

    @abstractmethod
    def process_message(self, msg: Message) -> None:
        """Process a message. Must be implemented by subclasses."""
        pass

    def handle_processing_error(self, msg: Message, error: Exception) -> None:
        """Handle processing errors. Can be overridden by subclasses."""
        pass

    def stop(self) -> None:
        """Stop the consumer gracefully."""
        self.logger.info("stopping_consumer")
        self.running = False

    def _cleanup(self) -> None:
        """Clean up resources."""
        if self.consumer:
            self.logger.info("closing_consumer")
            self.consumer.close()
            self.consumer = None
        self.logger.info("consumer_stopped")

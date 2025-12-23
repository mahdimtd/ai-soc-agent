"""Custom exceptions for Kafka application."""


class KafkaApplicationError(Exception):
    """Base exception for Kafka application errors."""
    pass


class ConsumerError(KafkaApplicationError):
    """Exception raised for consumer-related errors."""
    pass


class ProducerError(KafkaApplicationError):
    """Exception raised for producer-related errors."""
    pass


class ProcessingError(KafkaApplicationError):
    """Exception raised for message processing errors."""
    pass


class ConfigurationError(KafkaApplicationError):
    """Exception raised for configuration errors."""
    pass


class SSLError(KafkaApplicationError):
    """Exception raised for SSL-related errors."""
    pass
# Wait for Kafka Connect to be ready

Create connectors:

curl -X POST http://localhost:8083/connectors

  -H "Content-Type: application/json"
  -d '{
  "name": "elasticsearch-security-alerts-source",
  "config": {
    "connector.class": "com.github.dariobalinzo.ElasticSourceConnector",
    "tasks.max": "1",

    "es.host": "elasticsearch",
    "es.port": "9200",
    "es.scheme": "https",

    "es.user": "elastic",
    "es.password": "12345678",

    "es.tls.truststore.location": "/etc/kafka/secrets/truststore.jks",
    "es.tls.truststore.password": "12345678",

    "index.prefix": ".internal.alerts-security.alerts-default-000001",
    "topic.prefix": "es_alerts_",

    "incrementing.field.name": "@timestamp",
    "incrementing.secondary.field.name": "kibana.alert.uuid",

    "poll.interval.ms": "60000",
    "batch.max.rows": "500"
  }
}'


check connector:

curl http://localhost:8083/connector-plugins | jq

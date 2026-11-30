import json
import logging
import os
import time
from datetime import datetime, timezone

import pika


EXCHANGE = "repair"
DLX = "repair.dlx"
REQUEST_QUEUE = "repair.requests"
PARTS_QUEUE = "estimates.parts"
FINAL_QUEUE = "estimates.final"
DEAD_QUEUE = "dead.letters"
WORK_TYPES = ("drilling", "electrical", "logistics")
SCHEMA_VERSION = "1.0"
MESSAGE_TTL_MS = 300_000


logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def connection():
    host = os.getenv("RABBITMQ_HOST", "localhost")
    credentials = pika.PlainCredentials(
        os.getenv("RABBITMQ_USER", "guest"),
        os.getenv("RABBITMQ_PASSWORD", "guest"),
    )
    params = pika.ConnectionParameters(
        host=host,
        port=int(os.getenv("RABBITMQ_PORT", "5672")),
        credentials=credentials,
        heartbeat=30,
        blocked_connection_timeout=30,
    )
    return pika.BlockingConnection(params)


def connect_with_retry(logger):
    while True:
        try:
            return connection()
        except pika.exceptions.AMQPConnectionError as error:
            logger.warning("RabbitMQ пока недоступен: %s", error)
            time.sleep(3)


def declare_topology(channel):
    channel.exchange_declare(exchange=EXCHANGE, exchange_type="direct", durable=True)
    channel.exchange_declare(exchange=DLX, exchange_type="fanout", durable=True)

    queue_args = {"x-dead-letter-exchange": DLX}
    ttl_queue_args = {
        "x-dead-letter-exchange": DLX,
        "x-message-ttl": MESSAGE_TTL_MS,
    }

    channel.queue_declare(queue=REQUEST_QUEUE, durable=True, arguments=queue_args)
    channel.queue_bind(queue=REQUEST_QUEUE, exchange=EXCHANGE, routing_key="repair.request")

    for work_type in WORK_TYPES:
        queue = f"work.{work_type}"
        channel.queue_declare(queue=queue, durable=True, arguments=ttl_queue_args)
        channel.queue_bind(queue=queue, exchange=EXCHANGE, routing_key=f"work.{work_type}")

    channel.queue_declare(queue=PARTS_QUEUE, durable=True, arguments=queue_args)
    channel.queue_bind(queue=PARTS_QUEUE, exchange=EXCHANGE, routing_key="estimate.part")

    channel.queue_declare(queue=FINAL_QUEUE, durable=True, arguments=queue_args)
    channel.queue_bind(queue=FINAL_QUEUE, exchange=EXCHANGE, routing_key="estimate.final")

    channel.queue_declare(queue=DEAD_QUEUE, durable=True)
    channel.queue_bind(queue=DEAD_QUEUE, exchange=DLX)


def publish(channel, routing_key, body, correlation_id, message_id=None, expiration=None):
    properties = pika.BasicProperties(
        content_type="application/json",
        delivery_mode=2,
        correlation_id=correlation_id,
        message_id=message_id,
        timestamp=int(time.time()),
        expiration=str(expiration) if expiration else None,
        headers={"schema_version": SCHEMA_VERSION},
    )
    channel.basic_publish(
        exchange=EXCHANGE,
        routing_key=routing_key,
        body=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        properties=properties,
    )


def read_json(body):
    message = json.loads(body.decode("utf-8"))
    if message.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Неподдерживаемая версия сообщения")
    return message


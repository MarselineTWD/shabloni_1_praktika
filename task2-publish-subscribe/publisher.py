import json
import os
import time
import uuid
from datetime import datetime, timezone

import pika


EXCHANGE_NAME = "oil.price.changed"


def connect_to_rabbitmq():
    host = os.getenv("RABBITMQ_HOST", "localhost")

    for attempt in range(1, 31):
        try:
            return pika.BlockingConnection(pika.ConnectionParameters(host=host))
        except pika.exceptions.AMQPConnectionError:
            print(f"RabbitMQ ещё не готов. Попытка {attempt}/30", flush=True)
            time.sleep(2)

    raise RuntimeError("Не удалось подключиться к RabbitMQ")


def main():
    interval = float(os.getenv("SEND_INTERVAL_SECONDS", "5"))
    connection = connect_to_rabbitmq()
    channel = connection.channel()
    channel.exchange_declare(
        exchange=EXCHANGE_NAME,
        exchange_type="fanout",
        durable=True,
    )
    channel.confirm_delivery()

    prices = [72.40, 73.10, 72.85]

    # После последней цены список начинается заново.
    while True:
        for price in prices:
            event = {
                "event_id": str(uuid.uuid4()),
                "event_type": "oil_price_changed",
                "price_usd": price,
                "unit": "barrel",
                "occurred_at": datetime.now(timezone.utc).isoformat(),
            }

            # При включённом confirm_delivery библиотека сама выбросит исключение,
            # если RabbitMQ отклонит сообщение.
            channel.basic_publish(
                exchange=EXCHANGE_NAME,
                routing_key="",
                body=json.dumps(event, ensure_ascii=False).encode("utf-8"),
                properties=pika.BasicProperties(
                    content_type="application/json",
                    delivery_mode=pika.DeliveryMode.Persistent,
                    message_id=event["event_id"],
                    type="oil_price_changed",
                ),
            )

            print(f"[Трейдинг] Опубликована цена: ${price:.2f}", flush=True)
            time.sleep(interval)


if __name__ == "__main__":
    try:
        main()
    except (pika.exceptions.AMQPError, RuntimeError) as error:
        print(f"[Трейдинг] Ошибка: {error}", flush=True)
        raise SystemExit(1)


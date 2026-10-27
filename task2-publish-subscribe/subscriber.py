import json
import os
import time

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
    subscriber_name = os.environ["SUBSCRIBER_NAME"]
    queue_name = os.environ["QUEUE_NAME"]

    connection = connect_to_rabbitmq()
    channel = connection.channel()
    channel.exchange_declare(
        exchange=EXCHANGE_NAME,
        exchange_type="fanout",
        durable=True,
    )
    channel.queue_declare(queue=queue_name, durable=True)
    channel.queue_bind(queue=queue_name, exchange=EXCHANGE_NAME)
    channel.basic_qos(prefetch_count=1)

    def process_event(ch, method, properties, body):
        event = json.loads(body.decode("utf-8"))
        print(
            f"[{subscriber_name}] Цена: ${event['price_usd']:.2f} за баррель",
            flush=True,
        )

        ch.basic_ack(delivery_tag=method.delivery_tag)

    channel.basic_consume(
        queue=queue_name,
        on_message_callback=process_event,
        auto_ack=False,
    )

    channel.start_consuming()


if __name__ == "__main__":
    try:
        main()
    except (pika.exceptions.AMQPError, RuntimeError) as error:
        print(f"[Подписчик] Ошибка: {error}", flush=True)
        raise SystemExit(1)


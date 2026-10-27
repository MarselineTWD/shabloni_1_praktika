import os
import time

import pika


EXCHANGE_NAME = "oil.price.changed"
SUBSCRIBER_QUEUES = (
    "oil.price.accounting",
    "oil.price.depot",
    "oil.price.analytics",
)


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
    connection = connect_to_rabbitmq()
    channel = connection.channel()
    channel.exchange_declare(
        exchange=EXCHANGE_NAME,
        exchange_type="fanout",
        durable=True,
    )

    # Очереди создаются до публикации, поэтому каждая сохранит свою копию события.
    for queue_name in SUBSCRIBER_QUEUES:
        channel.queue_declare(queue=queue_name, durable=True)
        channel.queue_bind(queue=queue_name, exchange=EXCHANGE_NAME)

    connection.close()
    print("Обменник и очереди подписчиков подготовлены", flush=True)


if __name__ == "__main__":
    main()


import json
import os
import time

import pika


QUEUE_NAME = "repair.requests"


def connect_to_rabbitmq():
    """Подключается к RabbitMQ. Повтор нужен на случай медленного запуска брокера."""
    host = os.getenv("RABBITMQ_HOST", "localhost")

    for attempt in range(1, 31):
        try:
            return pika.BlockingConnection(pika.ConnectionParameters(host=host))
        except pika.exceptions.AMQPConnectionError:
            print(f"RabbitMQ ещё не готов. Попытка {attempt}/30", flush=True)
            time.sleep(2)

    raise RuntimeError("Не удалось подключиться к RabbitMQ")


def main():
    crew_name = os.getenv("CREW_NAME", "Ремонтная бригада")
    connection = connect_to_rabbitmq()
    channel = connection.channel()
    channel.queue_declare(queue=QUEUE_NAME, durable=True)

    # Бригада получает только одну новую заявку, пока не подтвердила текущую.
    channel.basic_qos(prefetch_count=1)

    def process_request(ch, method, properties, body):
        request = json.loads(body.decode("utf-8"))

        # Небольшая пауза изображает выполнение работы.
        time.sleep(1)
        ch.basic_ack(delivery_tag=method.delivery_tag)
        print(
            f"[{crew_name}] {request['well_id']}: {request['work_type']}",
            flush=True,
        )

    channel.basic_consume(
        queue=QUEUE_NAME,
        on_message_callback=process_request,
        auto_ack=False,
    )

    channel.start_consuming()


if __name__ == "__main__":
    try:
        main()
    except (pika.exceptions.AMQPError, RuntimeError) as error:
        print(f"[Бригада] Ошибка: {error}", flush=True)
        raise SystemExit(1)


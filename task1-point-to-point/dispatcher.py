import json
import os
import time
import uuid
from datetime import datetime, timezone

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
    interval = float(os.getenv("SEND_INTERVAL_SECONDS", "5"))
    connection = connect_to_rabbitmq()
    channel = connection.channel()

    # durable=True сохраняет очередь после перезапуска RabbitMQ.
    channel.queue_declare(queue=QUEUE_NAME, durable=True)
    channel.confirm_delivery()

    jobs = [
        ("Скважина-101", "Проверка насоса"),
        ("Скважина-102", "Замена клапана"),
        ("Скважина-103", "Диагностика давления"),
        ("Скважина-104", "Ремонт трубопровода"),
        ("Скважина-105", "Проверка автоматики"),
        ("Скважина-106", "Техническое обслуживание"),
    ]

    # После последней заявки список начинается заново.
    while True:
        for well_id, work_type in jobs:
            request = {
                "request_id": str(uuid.uuid4()),
                "well_id": well_id,
                "command": "repair_well",
                "work_type": work_type,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }

            # При включённом confirm_delivery библиотека сама выбросит исключение,
            # если RabbitMQ отклонит сообщение.
            channel.basic_publish(
                exchange="",
                routing_key=QUEUE_NAME,
                body=json.dumps(request, ensure_ascii=False).encode("utf-8"),
                properties=pika.BasicProperties(
                    content_type="application/json",
                    delivery_mode=pika.DeliveryMode.Persistent,
                    message_id=request["request_id"],
                    type="repair_well",
                ),
                mandatory=True,
            )

            print(
                f"[Диспетчер] Отправлена заявка: {well_id}, {work_type}",
                flush=True,
            )
            time.sleep(interval)


if __name__ == "__main__":
    try:
        main()
    except (pika.exceptions.AMQPError, RuntimeError) as error:
        print(f"[Диспетчер] Ошибка: {error}", flush=True)
        raise SystemExit(1)


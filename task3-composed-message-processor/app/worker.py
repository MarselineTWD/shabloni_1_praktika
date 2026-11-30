import logging
import os

from .calculations import CALCULATORS
from .common import (
    SCHEMA_VERSION,
    WORK_TYPES,
    connect_with_retry,
    declare_topology,
    publish,
    read_json,
    utc_now,
)


work_type = os.getenv("WORK_TYPE", "")
if work_type not in WORK_TYPES:
    raise RuntimeError("WORK_TYPE должен быть drilling, electrical или logistics")

logger = logging.getLogger(f"worker.{work_type}")


def run():
    queue = f"work.{work_type}"
    while True:
        conn = connect_with_retry(logger)
        try:
            channel = conn.channel()
            declare_topology(channel)
            channel.basic_qos(prefetch_count=1)

            def on_message(ch, method, properties, body):
                try:
                    request = read_json(body)
                    if request.get("work_type") != work_type:
                        raise ValueError("Сообщение попало не тому исполнителю")
                    correlation_id = properties.correlation_id or request["correlation_id"]
                    calculation = CALCULATORS[work_type](request["payload"])
                    result = {
                        "schema_version": SCHEMA_VERSION,
                        "message_type": "estimate_part",
                        "request_id": request["request_id"],
                        "correlation_id": correlation_id,
                        "work_type": work_type,
                        "expected_work_types": request["expected_work_types"],
                        "calculated_at": utc_now(),
                        **calculation,
                    }
                    publish(
                        ch,
                        "estimate.part",
                        result,
                        correlation_id,
                        f"{correlation_id}:{work_type}:result",
                    )
                    logger.info("Готов расчёт %s для заявки %s", work_type, correlation_id)
                    ch.basic_ack(method.delivery_tag)
                except Exception:
                    logger.exception("Рабочее сообщение отклонено")
                    ch.basic_nack(method.delivery_tag, requeue=False)

            channel.basic_consume(queue, on_message)
            logger.info("Исполнитель %s ожидает работу", work_type)
            channel.start_consuming()
        except Exception:
            logger.exception("Исполнитель %s перезапускается", work_type)
        finally:
            if conn.is_open:
                conn.close()


if __name__ == "__main__":
    run()


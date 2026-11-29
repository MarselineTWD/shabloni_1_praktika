import logging

from .common import (
    MESSAGE_TTL_MS,
    REQUEST_QUEUE,
    SCHEMA_VERSION,
    WORK_TYPES,
    connect_with_retry,
    declare_topology,
    publish,
    read_json,
    utc_now,
)


logger = logging.getLogger("dispatcher")


def run():
    while True:
        conn = connect_with_retry(logger)
        try:
            channel = conn.channel()
            declare_topology(channel)
            channel.basic_qos(prefetch_count=1)

            def on_message(ch, method, properties, body):
                try:
                    request = read_json(body)
                    correlation_id = properties.correlation_id or request["correlation_id"]
                    work_types = request.get("work_types", [])
                    if sorted(work_types) != sorted(WORK_TYPES):
                        raise ValueError("Заявка должна содержать три известных вида работ")

                    for work_type in work_types:
                        part = {
                            "schema_version": SCHEMA_VERSION,
                            "message_type": "work_request",
                            "request_id": request["request_id"],
                            "correlation_id": correlation_id,
                            "work_type": work_type,
                            "expected_work_types": work_types,
                            "created_at": utc_now(),
                            "payload": request["payload"],
                        }
                        publish(
                            ch,
                            f"work.{work_type}",
                            part,
                            correlation_id,
                            f"{correlation_id}:{work_type}",
                            MESSAGE_TTL_MS,
                        )

                    logger.info("Заявка %s разделена и маршрутизирована", correlation_id)
                    ch.basic_ack(method.delivery_tag)
                except Exception:
                    logger.exception("Заявка отклонена")
                    ch.basic_nack(method.delivery_tag, requeue=False)

            channel.basic_consume(REQUEST_QUEUE, on_message)
            logger.info("Dispatcher ожидает заявки")
            channel.start_consuming()
        except Exception:
            logger.exception("Dispatcher перезапускается")
        finally:
            if conn.is_open:
                conn.close()


if __name__ == "__main__":
    run()


import json
import logging
import os
import sqlite3

from .calculations import make_final_estimate
from .common import (
    PARTS_QUEUE,
    SCHEMA_VERSION,
    connect_with_retry,
    declare_topology,
    publish,
    read_json,
)


logger = logging.getLogger("aggregator")
DB_PATH = os.getenv("AGGREGATOR_DB", "aggregator.db")


def open_db():
    db = sqlite3.connect(DB_PATH)
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS estimate_parts (
            request_id TEXT NOT NULL,
            work_type TEXT NOT NULL,
            payload TEXT NOT NULL,
            PRIMARY KEY (request_id, work_type)
        )
        """
    )
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS completed_requests (
            request_id TEXT PRIMARY KEY
        )
        """
    )
    db.commit()
    return db


def store_part(db, message):
    db.execute(
        "INSERT OR IGNORE INTO estimate_parts(request_id, work_type, payload) VALUES (?, ?, ?)",
        (message["request_id"], message["work_type"], json.dumps(message, ensure_ascii=False)),
    )
    db.commit()


def load_parts(db, request_id):
    rows = db.execute(
        "SELECT payload FROM estimate_parts WHERE request_id = ? ORDER BY work_type",
        (request_id,),
    ).fetchall()
    return [json.loads(row[0]) for row in rows]


def is_completed(db, request_id):
    row = db.execute(
        "SELECT 1 FROM completed_requests WHERE request_id = ?", (request_id,)
    ).fetchone()
    return row is not None


def mark_completed(db, request_id):
    db.execute("INSERT OR IGNORE INTO completed_requests(request_id) VALUES (?)", (request_id,))
    db.commit()


def run():
    db = open_db()
    while True:
        conn = connect_with_retry(logger)
        try:
            channel = conn.channel()
            declare_topology(channel)
            channel.basic_qos(prefetch_count=1)

            def on_message(ch, method, properties, body):
                try:
                    part = read_json(body)
                    correlation_id = properties.correlation_id or part["correlation_id"]
                    store_part(db, part)
                    parts = load_parts(db, part["request_id"])
                    expected = set(part["expected_work_types"])
                    received = {item["work_type"] for item in parts}

                    if received == expected and not is_completed(db, part["request_id"]):
                        final = make_final_estimate(parts, SCHEMA_VERSION)
                        publish(
                            ch,
                            "estimate.final",
                            final,
                            correlation_id,
                            f"{correlation_id}:final",
                        )
                        mark_completed(db, part["request_id"])
                        logger.info("Собрана итоговая смета %s", correlation_id)
                    else:
                        logger.info(
                            "Для заявки %s получено %s из %s частей",
                            correlation_id,
                            len(received),
                            len(expected),
                        )
                    ch.basic_ack(method.delivery_tag)
                except Exception:
                    logger.exception("Часть сметы отклонена")
                    ch.basic_nack(method.delivery_tag, requeue=False)

            channel.basic_consume(PARTS_QUEUE, on_message)
            logger.info("Aggregator ожидает части смет")
            channel.start_consuming()
        except Exception:
            logger.exception("Aggregator перезапускается")
        finally:
            if conn.is_open:
                conn.close()


if __name__ == "__main__":
    run()


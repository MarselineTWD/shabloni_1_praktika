import logging
import threading
import uuid

from flask import Flask, jsonify, request

from .common import (
    FINAL_QUEUE,
    SCHEMA_VERSION,
    WORK_TYPES,
    connect_with_retry,
    declare_topology,
    publish,
    read_json,
    utc_now,
)


logger = logging.getLogger("initiator")
app = Flask(__name__)
estimates = {}


def validate_request(data):
    required = ("well_id", "depth_m", "electrical_points", "distance_km", "cargo_tons")
    missing = [field for field in required if field not in data]
    if missing:
        raise ValueError("Не заполнены поля: " + ", ".join(missing))
    if not isinstance(data["well_id"], str) or not data["well_id"].strip():
        raise ValueError("Поле well_id должно быть непустой строкой")
    for field in required[1:]:
        value = data[field]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
            raise ValueError(f"Поле {field} должно быть положительным числом")


@app.post("/requests")
def create_request():
    data = request.get_json(silent=True) or {}
    try:
        validate_request(data)
    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    request_id = str(uuid.uuid4())
    message = {
        "schema_version": SCHEMA_VERSION,
        "message_type": "repair_request",
        "request_id": request_id,
        "correlation_id": request_id,
        "created_at": utc_now(),
        "work_types": list(WORK_TYPES),
        "payload": {
            "well_id": data["well_id"].strip(),
            "depth_m": data["depth_m"],
            "electrical_points": data["electrical_points"],
            "distance_km": data["distance_km"],
            "cargo_tons": data["cargo_tons"],
        },
    }

    conn = connect_with_retry(logger)
    try:
        channel = conn.channel()
        declare_topology(channel)
        publish(channel, "repair.request", message, request_id, request_id)
    finally:
        conn.close()

    return jsonify({"request_id": request_id, "status": "accepted"}), 202


@app.get("/estimates/<request_id>")
def get_estimate(request_id):
    estimate = estimates.get(request_id)
    if estimate is None:
        return jsonify({"request_id": request_id, "status": "processing"}), 202
    return jsonify(estimate)


@app.get("/estimates")
def get_estimates():
    return jsonify(list(estimates.values()))


@app.get("/health")
def health():
    return jsonify({"status": "ok"})


def consume_final_estimates():
    while True:
        conn = connect_with_retry(logger)
        try:
            channel = conn.channel()
            declare_topology(channel)
            channel.basic_qos(prefetch_count=10)

            def on_message(ch, method, properties, body):
                try:
                    message = read_json(body)
                    correlation_id = properties.correlation_id or message["correlation_id"]
                    estimates[correlation_id] = message
                    logger.info("Получена итоговая смета %s", correlation_id)
                    ch.basic_ack(method.delivery_tag)
                except Exception:
                    logger.exception("Не удалось обработать итоговую смету")
                    ch.basic_nack(method.delivery_tag, requeue=False)

            channel.basic_consume(FINAL_QUEUE, on_message)
            channel.start_consuming()
        except Exception:
            logger.exception("Потребитель итоговых смет перезапускается")
        finally:
            if conn.is_open:
                conn.close()


if __name__ == "__main__":
    threading.Thread(target=consume_final_estimates, daemon=True).start()
    app.run(host="0.0.0.0", port=8080, threaded=True)


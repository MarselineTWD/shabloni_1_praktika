import math

from datetime import datetime, timezone


def calculate_drilling(request):
    depth_m = positive_number(request, "depth_m")
    return {
        "cost_rub": round(depth_m * 1200),
        "duration_days": max(1, math.ceil(depth_m / 150)),
        "details": f"Бурение {depth_m:g} м",
    }


def calculate_electrical(request):
    points = positive_number(request, "electrical_points")
    return {
        "cost_rub": round(points * 45_000),
        "duration_days": max(1, math.ceil(points / 4)),
        "details": f"Монтаж {points:g} электрических точек",
    }


def calculate_logistics(request):
    distance_km = positive_number(request, "distance_km")
    cargo_tons = positive_number(request, "cargo_tons")
    return {
        "cost_rub": round(distance_km * 250 + cargo_tons * 5_000),
        "duration_days": max(1, math.ceil(distance_km / 500)),
        "details": f"Доставка {cargo_tons:g} т на {distance_km:g} км",
    }


CALCULATORS = {
    "drilling": calculate_drilling,
    "electrical": calculate_electrical,
    "logistics": calculate_logistics,
}


def positive_number(data, field):
    value = data.get(field)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        raise ValueError(f"Поле {field} должно быть положительным числом")
    return value


def make_final_estimate(parts, schema_version="1.0"):
    first = parts[0]
    return {
        "schema_version": schema_version,
        "message_type": "final_estimate",
        "request_id": first["request_id"],
        "correlation_id": first["correlation_id"],
        "created_at": datetime.now(timezone.utc).isoformat(),
        "total_cost_rub": sum(part["cost_rub"] for part in parts),
        "total_duration_days": max(part["duration_days"] for part in parts),
        "duration_rule": "Работы выполняются параллельно, поэтому взят максимальный срок",
        "items": sorted(parts, key=lambda part: part["work_type"]),
    }


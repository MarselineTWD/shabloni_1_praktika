import unittest

from app.calculations import (
    calculate_drilling,
    calculate_electrical,
    calculate_logistics,
    make_final_estimate,
)


class CalculationTests(unittest.TestCase):
    def setUp(self):
        self.request = {
            "depth_m": 1200,
            "electrical_points": 8,
            "distance_km": 350,
            "cargo_tons": 12,
        }

    def test_drilling(self):
        self.assertEqual(calculate_drilling(self.request)["cost_rub"], 1_440_000)
        self.assertEqual(calculate_drilling(self.request)["duration_days"], 8)

    def test_electrical(self):
        self.assertEqual(calculate_electrical(self.request)["cost_rub"], 360_000)
        self.assertEqual(calculate_electrical(self.request)["duration_days"], 2)

    def test_logistics(self):
        self.assertEqual(calculate_logistics(self.request)["cost_rub"], 147_500)
        self.assertEqual(calculate_logistics(self.request)["duration_days"], 1)

    def test_aggregator_sums_cost_and_uses_max_duration(self):
        parts = [
            self.part("drilling", 1_440_000, 8),
            self.part("electrical", 360_000, 2),
            self.part("logistics", 147_500, 1),
        ]
        result = make_final_estimate(parts)
        self.assertEqual(result["total_cost_rub"], 1_947_500)
        self.assertEqual(result["total_duration_days"], 8)

    @staticmethod
    def part(work_type, cost, days):
        return {
            "request_id": "request-1",
            "correlation_id": "request-1",
            "work_type": work_type,
            "cost_rub": cost,
            "duration_days": days,
        }


if __name__ == "__main__":
    unittest.main()


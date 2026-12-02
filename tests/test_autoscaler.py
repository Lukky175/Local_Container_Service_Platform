import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "app" / "autoscaler"))

from autoscaler import (  # noqa: E402
    CPU_QUERY,
    MAX_REPLICAS,
    MIN_REPLICAS,
    evaluate_scaling_decision,
    read_replica_floor,
    scale_app,
)


class ScalingPolicyTests(unittest.TestCase):
    def test_high_cpu_scales_up_after_two_consecutive_checks(self):
        high, low, target, reason = evaluate_scaling_decision(75, 3, 3, 0, 0, True)
        self.assertEqual((high, low, target), (1, 0, None))

        high, low, target, reason = evaluate_scaling_decision(80, 3, 3, high, low, True)
        self.assertEqual((high, low, target), (0, 0, 4))
        self.assertIn("stayed above", reason)

    def test_normal_cpu_resets_sustained_high_and_low_counters(self):
        self.assertEqual(
            evaluate_scaling_decision(40, 4, 3, 1, 2, True),
            (0, 0, None, None),
        )

    def test_low_cpu_scales_down_after_six_checks_but_never_below_floor(self):
        high = 0
        low = 0
        for _ in range(5):
            high, low, target, reason = evaluate_scaling_decision(20, 5, 3, high, low, True)
            self.assertIsNone(target)

        high, low, target, reason = evaluate_scaling_decision(20, 5, 3, high, low, True)
        self.assertEqual((high, low, target), (0, 0, 4))
        self.assertIn("stayed below", reason)

        high = 0
        low = 0
        for _ in range(6):
            high, low, target, reason = evaluate_scaling_decision(10, 3, 3, high, low, True)
        self.assertIsNone(target)
        self.assertEqual(low, 0)

    def test_cooldown_prevents_action_until_a_later_check(self):
        high, low, target, _ = evaluate_scaling_decision(90, 3, 3, 1, 0, False)
        self.assertEqual((high, low, target), (2, 0, None))
        high, low, target, _ = evaluate_scaling_decision(90, 3, 3, high, low, True)
        self.assertEqual((high, low, target), (0, 0, 4))

    def test_replica_limits_are_respected(self):
        high, low, target, _ = evaluate_scaling_decision(100, MAX_REPLICAS, 3, 1, 0, True)
        self.assertIsNone(target)
        self.assertEqual(high, 0)

        with self.assertRaises(ValueError):
            scale_app(MIN_REPLICAS - 1, dry_run=True)
        with self.assertRaises(ValueError):
            scale_app(MAX_REPLICAS + 1, dry_run=True)

    def test_replica_floor_is_clamped_and_invalid_files_fall_back_safely(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "scaling.json"
            path.write_text('{"replica_floor": 99, "reason": "high"}', encoding="utf-8")
            self.assertEqual(read_replica_floor(path), (MAX_REPLICAS, "high"))

            path.write_text("[]", encoding="utf-8")
            self.assertEqual(read_replica_floor(path), (MIN_REPLICAS, "CPU policy"))

    def test_cpu_query_uses_the_app_service_and_short_rate_window(self):
        self.assertIn('container_label_com_docker_compose_service="app"', CPU_QUERY)
        self.assertIn("[8s]", CPU_QUERY)


if __name__ == "__main__":
    unittest.main()

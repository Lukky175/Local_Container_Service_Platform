import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import run  # noqa: E402


class ControlPlaneTests(unittest.TestCase):
    def test_format_uptime_handles_seconds_minutes_hours_and_days(self):
        self.assertEqual(run.format_uptime(42), "42s")
        self.assertEqual(run.format_uptime(125), "2m 05s")
        self.assertEqual(run.format_uptime(3661), "1h 01:01")
        self.assertEqual(run.format_uptime(90061), "1d 01:01:01")
        self.assertEqual(run.format_uptime(-1), "0s")

    def test_metric_series_uses_container_name_or_id(self):
        result = [
            {"metric": {"name": "app-1"}, "value": [0, "12.5"]},
            {"metric": {"name": "", "id": "/container-id"}, "value": [0, "4"]},
        ]
        with patch.object(run, "query_prometheus", return_value=result):
            self.assertEqual(
                run.metric_series("unused"),
                [{"name": "app-1", "value": 12.5}, {"name": "/container-id", "value": 4.0}],
            )

    def test_metrics_snapshot_returns_resource_and_traffic_values(self):
        cpu = [{"name": "app-1", "value": 55.5}]
        memory = [{"name": "app-1", "value": 81.0}]
        query_results = [
            [{"value": [0, "7.25"]}],
            [{"value": [0, "1"]}],
        ]
        with patch.object(run, "metric_series", side_effect=[cpu, memory]), patch.object(
            run, "query_prometheus", side_effect=query_results
        ):
            snapshot = run.metrics_snapshot()

        self.assertTrue(snapshot["ok"])
        self.assertEqual(snapshot["cpu_percent_per_core"], cpu)
        self.assertEqual(snapshot["memory_megabytes"], memory)
        self.assertEqual(snapshot["request_rate"], 7.25)
        self.assertEqual(snapshot["healthy_backends"], 1)

    def test_continuous_load_runs_until_stop_and_rejects_overlap(self):
        coordinator = run.LoadCoordinator()

        def controlled_worker(_work_seconds, stop_event):
            while not stop_event.wait(0.01):
                with coordinator.lock:
                    coordinator.state["successful"] += 1
                    served_by = coordinator.state["served_by"]
                    served_by["test-replica"] = served_by.get("test-replica", 0) + 1

        coordinator._worker = controlled_worker
        with tempfile.TemporaryDirectory() as folder:
            control_file = Path(folder) / "scaling.json"
            with patch.object(run, "CONTROL_FILE", control_file):
                started, _ = coordinator.start("low")
                self.assertTrue(started)
                time.sleep(0.04)
                active = coordinator.snapshot()
                self.assertTrue(active["active"])
                self.assertGreater(active["successful"], 0)
                self.assertEqual(coordinator.start("medium")[0], False)

                stopped, _ = coordinator.stop()
                self.assertTrue(stopped)
                self.assertTrue(coordinator.wait_until_stopped(timeout=2))

            finished = coordinator.snapshot()
            self.assertFalse(finished["active"])
            self.assertIsNotNone(finished["finished_at"])
            self.assertEqual(finished["served_by"]["test-replica"], finished["successful"])
            self.assertEqual(json.loads(control_file.read_text(encoding="utf-8"))["replica_floor"], 3)

    def test_stop_signals_workers_even_if_replica_floor_write_fails(self):
        coordinator = run.LoadCoordinator()
        write_count = 0

        def fail_on_stop(_floor, _reason):
            nonlocal write_count
            write_count += 1
            if write_count == 2:
                raise OSError("simulated control file failure")

        def controlled_worker(_work_seconds, stop_event):
            stop_event.wait(2)

        coordinator._worker = controlled_worker
        with tempfile.TemporaryDirectory() as folder:
            control_file = Path(folder) / "scaling.json"
            with patch.object(run, "CONTROL_FILE", control_file), patch.object(
                run, "set_replica_floor", side_effect=fail_on_stop
            ):
                started, _ = coordinator.start("low")
                self.assertTrue(started)
                time.sleep(0.02)
                stopped, result = coordinator.stop()
                self.assertFalse(stopped)
                self.assertIn("Could not update", result["error"])
                self.assertTrue(coordinator.wait_until_stopped(timeout=1))


if __name__ == "__main__":
    unittest.main()

import unittest
from unittest.mock import patch

from app import state


class PlotTraceTelemetryTests(unittest.TestCase):
    def setUp(self):
        with state._plot_trace_lock:
            state._plot_trace = {"job_id": None, "revision": 0, "distances": []}

    def test_retains_only_scalar_distances_across_runs(self):
        with patch.object(state, "_broadcast"), patch.object(state, "_enqueue_event"):
            state.start_plot_trace("job", reset=True)
            state.update_plot_trace("job", 12.5)
            state.start_plot_trace("job", reset=False)
            state.update_plot_trace("job", 3.25)

        self.assertEqual(state.plot_trace_snapshot(), {
            "job_id": "job",
            "revision": 2,
            "distances": [12.5, 3.25],
        })

    def test_new_job_resets_previous_progress(self):
        with patch.object(state, "_broadcast"):
            state.start_plot_trace("first", reset=True)
            state.start_plot_trace("second", reset=False)

        self.assertEqual(state.plot_trace_snapshot()["distances"], [0.0])
        self.assertEqual(state.plot_trace_snapshot()["job_id"], "second")


class ServoLiftTelemetryTests(unittest.TestCase):
    def test_coalesces_latest_count_for_active_job(self):
        with (patch.object(state, "_active_id", "job"),
              patch.object(state, "_enqueue_event") as enqueue):
            state.emit_servo_lifts("job", 42)

        enqueue.assert_called_once_with(
            {"type": "servo_lifts", "job_id": "job", "count": 42},
            "servo_lifts",
        )

    def test_ignores_inactive_job(self):
        with (patch.object(state, "_active_id", "other"),
              patch.object(state, "_enqueue_event") as enqueue):
            state.emit_servo_lifts("job", 42)

        enqueue.assert_not_called()


if __name__ == "__main__":
    unittest.main()

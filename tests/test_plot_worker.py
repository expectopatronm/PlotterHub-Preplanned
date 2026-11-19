import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app import plot_worker


class PlotterPortTests(unittest.TestCase):
    def test_reuses_and_closes_one_serial_session(self):
        serial_port = object()
        with (patch.object(plot_worker.ebb_serial, "openPort",
                           return_value=serial_port) as open_port,
              patch.object(plot_worker.ebb_serial, "closePort") as close_port):
            session = plot_worker._PlotterPort()

            self.assertIs(session.open(), serial_port)
            self.assertIs(session.open(), serial_port)
            session.close()
            session.close()

        open_port.assert_called_once_with()
        close_port.assert_called_once_with(serial_port)

    def test_reads_motor_holding_state(self):
        session = plot_worker._PlotterPort()
        session.port = object()
        with patch.object(plot_worker.ebb_motion, "query_enable_motors",
                          return_value=(1, 1)) as query:
            self.assertEqual(session.motor_state(), (1, 1))
        query.assert_called_once_with(session.port, verbose=False)

    def test_stage_leaves_shared_serial_session_open(self):
        class FakeAxiDraw:
            def __init__(self):
                self.options = SimpleNamespace()
                self.plot_status = SimpleNamespace(stopped=0)
                self.disconnected = False

            def plot_setup(self, _path):
                pass

            def plot_run(self, output=False):
                self.assert_output = output
                return "resume-svg"

            def disconnect(self):
                self.disconnected = True

        ad = FakeAxiDraw()
        job = {
            "job_id": "job",
            "speed_pendown": 25,
            "speed_penup": 75,
            "acceleration": 75,
            "paper_width_mm": 400,
            "paper_height_mm": 300,
            "preplanned": True,
            "plob_auto_rotated": False,
        }
        serial_port = object()
        with (patch.object(plot_worker, "TracedAxiDraw", return_value=ad),
              patch.object(plot_worker, "_start_position_poll"),
              patch.object(plot_worker, "_stop_position_poll")):
            stopped, output = plot_worker._run_stage(
                Path("plot.svg"), "plot", job, port=serial_port)

        self.assertEqual((stopped, output), (0, "resume-svg"))
        self.assertIs(ad.options.port, serial_port)
        self.assertFalse(ad.disconnected)


if __name__ == "__main__":
    unittest.main()

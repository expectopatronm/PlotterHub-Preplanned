import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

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


class ManualControlTests(unittest.TestCase):
    def test_home_raises_pen_before_returning_to_origin(self):
        with (patch.object(plot_worker, "_worker_thread", None),
              patch.object(plot_worker, "_run_manual_command") as command):
            plot_worker.home_plotter()

        self.assertEqual(
            command.call_args_list,
            [unittest.mock.call("raise_pen"), unittest.mock.call("walk_home")],
        )

    def test_home_rejects_motion_while_worker_is_running(self):
        worker = SimpleNamespace(is_alive=lambda: True)
        with (patch.object(plot_worker, "_worker_thread", worker),
              self.assertRaisesRegex(RuntimeError, "worker is running")):
            plot_worker.home_plotter()


class LiftCounterTests(unittest.TestCase):
    def tearDown(self):
        plot_worker._auto_rest_requested.clear()

    def test_requests_rest_on_configured_real_lift(self):
        pen = SimpleNamespace(phys=SimpleNamespace(z_up=False))

        def raise_pen(_ad):
            pen.phys.z_up = True

        pen.pen_raise = raise_pen
        ad = SimpleNamespace(pen=pen, transmit_pause_request=Mock())
        job = {
            "job_id": "job",
            "servo_rest_lift_interval": 3,
            "servo_lifts_since_rest": 0,
        }

        with (patch.object(plot_worker.state, "update_job") as update,
              patch.object(plot_worker.state, "emit_servo_lifts") as emit):
            plot_worker._install_lift_counter(ad, job)
            for _ in range(3):
                pen.phys.z_up = False
                pen.pen_raise(ad)

        self.assertEqual(ad._servo_lifts_since_rest, 3)
        ad.transmit_pause_request.assert_called_once_with()
        update.assert_called_once_with("job", servo_lifts_since_rest=3)
        self.assertEqual(emit.call_args_list, [
            unittest.mock.call("job", 1),
            unittest.mock.call("job", 2),
            unittest.mock.call("job", 3),
        ])

    def test_does_not_count_redundant_raise_command(self):
        pen = SimpleNamespace(phys=SimpleNamespace(z_up=True))
        pen.pen_raise = lambda _ad: None
        ad = SimpleNamespace(pen=pen, transmit_pause_request=Mock())

        plot_worker._install_lift_counter(ad, {
            "job_id": "job",
            "servo_rest_lift_interval": 500,
            "servo_lifts_since_rest": 12,
        })
        pen.pen_raise(ad)

        self.assertEqual(ad._servo_lifts_since_rest, 12)
        ad.transmit_pause_request.assert_not_called()


if __name__ == "__main__":
    unittest.main()

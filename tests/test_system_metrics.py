import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import system_metrics


class SystemMetricsTests(unittest.TestCase):
    def test_reports_cpu_memory_and_swap_percentages(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stat = root / "stat"
            meminfo = root / "meminfo"
            stat.write_text("cpu  100 0 50 850 0 0 0 0\n")
            meminfo.write_text(
                "MemTotal: 1000 kB\nMemAvailable: 400 kB\n"
                "SwapTotal: 200 kB\nSwapFree: 150 kB\n"
            )
            with (patch.object(system_metrics, "_PROC_STAT", stat),
                  patch.object(system_metrics, "_PROC_MEMINFO", meminfo),
                  patch.object(system_metrics, "_last_cpu", (900, 800))):
                metrics = system_metrics.snapshot()

        self.assertEqual(metrics, {
            "cpu_percent": 50.0,
            "memory_percent": 60.0,
            "swap_percent": 25.0,
        })


if __name__ == "__main__":
    unittest.main()

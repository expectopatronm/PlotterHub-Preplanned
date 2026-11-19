import io
import unittest

from app import camera


class CameraStreamTests(unittest.TestCase):
    def test_wraps_jpegs_as_multipart_frames(self):
        first = b"\xff\xd8first\xff\xd9"
        second = b"\xff\xd8second\xff\xd9"

        frames = list(camera._frames(io.BytesIO(b"noise" + first + second)))

        self.assertEqual(len(frames), 2)
        self.assertIn(first, frames[0])
        self.assertIn(second, frames[1])
        self.assertTrue(frames[0].startswith(b"--frame\r\n"))

    def test_csi_command_caps_resolution_and_frame_rate(self):
        command = camera._command({"kind": "csi"})

        self.assertIn("960", command)
        self.assertIn("540", command)
        self.assertIn("8", command)
        self.assertIn("mjpeg", command)


if __name__ == "__main__":
    unittest.main()

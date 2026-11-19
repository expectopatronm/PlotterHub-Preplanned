import logging
import subprocess
import threading
from pathlib import Path

log = logging.getLogger(__name__)

_BOUNDARY = b"frame"
_stream_lock = threading.Lock()


def _usb_camera() -> dict | None:
    for device in sorted(Path("/sys/class/video4linux").glob("video*")):
        try:
            name = (device / "name").read_text(errors="replace").strip()
        except OSError:
            continue
        if name.startswith(("bcm2835-", "rpivid", "unicam")):
            continue
        node = Path("/dev") / device.name
        if node.exists():
            return {"kind": "usb", "name": name, "device": str(node)}
    return None


def _csi_camera() -> dict | None:
    try:
        result = subprocess.run(
            ["rpicam-hello", "--list-cameras"], capture_output=True,
            text=True, timeout=5, check=False)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    output = f"{result.stdout}\n{result.stderr}"
    if result.returncode == 0 and "No cameras available" not in output:
        return {"kind": "csi", "name": "Raspberry Pi Camera", "device": None}
    return None


def camera_info() -> dict:
    camera = _usb_camera() or _csi_camera()
    return {"available": camera is not None, **(camera or {})}


def _command(info: dict) -> list[str]:
    if info["kind"] == "csi":
        return [
            "rpicam-vid", "--timeout", "0", "--nopreview", "--width", "960",
            "--height", "540", "--framerate", "8", "--codec", "mjpeg",
            "--quality", "75", "--output", "-",
        ]
    return [
        "ffmpeg", "-loglevel", "error", "-f", "v4l2", "-framerate", "8",
        "-video_size", "960x540", "-i", info["device"], "-an", "-f",
        "image2pipe", "-vcodec", "mjpeg", "-q:v", "8", "pipe:1",
    ]


def _frames(stream):
    buffer = bytearray()
    while chunk := stream.read(64 * 1024):
        buffer.extend(chunk)
        while True:
            start = buffer.find(b"\xff\xd8")
            end = buffer.find(b"\xff\xd9", start + 2) if start >= 0 else -1
            if start < 0 or end < 0:
                if start > 0:
                    del buffer[:start]
                break
            frame = bytes(buffer[start:end + 2])
            del buffer[:end + 2]
            yield (b"--" + _BOUNDARY + b"\r\nContent-Type: image/jpeg\r\n"
                   + f"Content-Length: {len(frame)}\r\n\r\n".encode()
                   + frame + b"\r\n")


def mjpeg_stream(info: dict):
    """Start one camera client and reject concurrent capture processes."""
    if not _stream_lock.acquire(blocking=False):
        raise RuntimeError("Camera is already being viewed")
    return _mjpeg_stream(info)


def _mjpeg_stream(info: dict):
    """Yield a capped MJPEG feed and stop capture when its client disconnects."""
    process = None
    try:
        process = subprocess.Popen(
            _command(info), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            bufsize=0)
        if process.stdout is None:
            return
        yield from _frames(process.stdout)
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=2)
        _stream_lock.release()

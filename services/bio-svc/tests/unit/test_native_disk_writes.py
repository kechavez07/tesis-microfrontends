"""[BIO-007] With the models connected, seen at the system call level (R8).

The audit hook of `support.py` cannot see what OpenCV, MediaPipe, TensorFlow or PyTorch write from
native code. `strace` can. Loading may write (matplotlib cache in the tmpfs), so only what happens
after the marker counts. The frames are synthetic noise: they never pass control 1, so the other
models are also run directly.
"""

import re
import subprocess
import sys
from pathlib import Path

from support import make_env

SERVICE = Path(__file__).parents[2]
MARKER = "/bio007-marker"

CHILD = """
import ctypes, os, sys
import numpy as np
from api_support import Service, jpeg_parts, noise_image
from app.arcface import ArcFaceEmbedder
from app.config import load_settings
from app.loader import load_models
from app.pipeline import FaceBox

controls, embedder = load_models(__import__("pathlib").Path("models"), load_settings(
    os.environ).thresholds)
service = Service(controls=controls)
challenge = service.new_challenge()
frame = np.random.default_rng(7).integers(0, 256, (480, 640, 3), np.uint8)
upload = jpeg_parts(noise_image(size=(1024, 1024)))
box = FaceBox(200, 120, 200, 200)

try:
    open("/bio007-marker")
except OSError:
    pass
assert service.verify(challenge, files=upload).json()["pad_ok"] is False
controls.no_phone(frame)
controls.landmarks(frame)
controls.locate(frame)
controls.liveness([frame] * 15, [box] * 15)
points = [(250.0, 180.0), (350.0, 180.0), (300.0, 240.0), (300.0, 290.0)]
ArcFaceEmbedder(embedder.infer, lambda _: points).embed(frame)
if sys.argv[1:]:
    libc = ctypes.CDLL(None)
    libc.close(libc.open(sys.argv[1].encode(), os.O_WRONLY | os.O_CREAT, 0o600))
"""

_WRITE = re.compile(
    r"\b(?:open|openat|openat2)\(.*\bO_(?:WRONLY|RDWR|CREAT)\b"
    r"|\b(?:creat|mkdir|mkdirat|rename|renameat|renameat2|unlink|unlinkat|truncate)\("
)
_PATH = re.compile(r'"([^"]*)"')


def _writes_after_marker(tmp_path, *arguments) -> list[str]:
    trace = tmp_path / "strace.log"
    calls = "open,openat,openat2,creat,mkdir,mkdirat,rename,renameat,renameat2,unlink,unlinkat"
    result = subprocess.run(
        ["strace", "-f", "-qq", "-o", str(trace), "-e", f"trace={calls},truncate"]
        + [sys.executable, "-c", CHILD, *arguments],
        cwd=SERVICE,
        env={
            **make_env(tmp_path),
            "PATH": "/usr/local/bin:/usr/bin:/bin",
            "PYTHONPATH": ":".join(sys.path),
            "PYTHONDONTWRITEBYTECODE": "1",
            "DEEPFACE_HOME": str(SERVICE / "models" / "deepface"),
            "TF_USE_LEGACY_KERAS": "1",
            "MPLCONFIGDIR": str(tmp_path / "matplotlib"),
            "OPENCV_IO_MAX_IMAGE_PIXELS": "2000000",
        },
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr[-3000:]
    lines = trace.read_text(errors="replace").splitlines()
    start = next(number for number, line in enumerate(lines) if MARKER in line)
    written = []
    for line in lines[start + 1 :]:
        if _WRITE.search(line) and " = -1 " not in line:
            path = _PATH.search(line)
            # `/proc` holds thread names, not data.
            if path and not path[1].startswith(("/proc/", "/dev/null")):
                written.append(path[1])
    return written


def test_bio_007_the_tracer_sees_a_write_made_by_native_code(tmp_path):
    """Control: without it, an empty record would prove nothing. Writes an empty file."""
    target = str(tmp_path / "native-write")

    assert _writes_after_marker(tmp_path, target) == [target]


def test_bio_007_no_model_writes_to_disk_while_judging_a_capture(tmp_path):
    assert _writes_after_marker(tmp_path) == []

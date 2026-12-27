"""Downloads the model weights pinned in `models/manifest.sha256` (#88, R15).

Runs only in the `models` stage of the Dockerfile, so it uses the standard library alone and
the application never imports it. A wrong hash fails the build.
"""

import hashlib
import http.client
import re
import ssl
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

_SHA256 = re.compile(r"[0-9a-f]{64}")
_TIMEOUT_SECONDS = 120
_ATTEMPTS = 5

# Only the weights reviewed in docs/arquitectura/licencias-modelos.md, each at a fixed version.
# Anything else (YOLO, RetinaFace, a branch or `latest`) needs that review before it goes here.
_MEDIAPIPE = r"https://storage\.googleapis\.com/mediapipe-models"
_APPROVED_SOURCES = tuple(
    re.compile(pattern)
    for pattern in (
        _MEDIAPIPE + r"/face_detector/blaze_face_short_range/float16/\d+/"
        r"blaze_face_short_range\.tflite",
        _MEDIAPIPE + r"/face_landmarker/face_landmarker/float16/\d+/face_landmarker\.task",
        _MEDIAPIPE + r"/object_detector/efficientdet_lite0/float16/\d+/efficientdet_lite0\.tflite",
        r"https://github\.com/serengil/deepface_models/releases/download/v1\.0/arcface_weights\.h5",
        r"https://github\.com/minivision-ai/Silent-Face-Anti-Spoofing/raw/[0-9a-f]{40}/"
        r"resources/anti_spoof_models/(2\.7_80x80_MiniFASNetV2|4_0_0_80x80_MiniFASNetV1SE)\.pth",
    )
)


class ModelsError(Exception):
    pass


@dataclass(frozen=True)
class Weight:
    sha256: str
    path: PurePosixPath
    url: str


def read_manifest(manifest: Path) -> list[Weight]:
    """One weight per line, `<sha256>  <path>  <https url>`; `#` starts a comment line."""
    weights: list[Weight] = []
    for number, line in enumerate(manifest.read_text(encoding="utf-8").splitlines(), start=1):
        fields = line.split()
        if not fields or fields[0].startswith("#"):
            continue
        if len(fields) != 3:
            raise ModelsError(f"manifest line {number}: expected hash, path and url")
        digest, name, url = fields
        path = PurePosixPath(name)
        if not _SHA256.fullmatch(digest):
            raise ModelsError(f"manifest line {number}: invalid sha256")
        if path.is_absolute() or ".." in path.parts or not path.parts:
            raise ModelsError(f"manifest line {number}: the path must stay inside the folder")
        if not any(source.fullmatch(url) for source in _APPROVED_SOURCES):
            raise ModelsError(f"manifest line {number}: source without a licence review: {url}")
        if any(weight.path == path for weight in weights):
            raise ModelsError(f"manifest line {number}: repeated path {path}")
        weights.append(Weight(digest, path, url))
    return weights


def _download(url: str) -> bytes:
    # read_manifest only lets approved https urls through; the hash check covers redirects.
    with urllib.request.urlopen(url, timeout=_TIMEOUT_SECONDS) as response:  # noqa: S310
        return response.read()


def _is_transient(error: Exception) -> bool:
    if isinstance(error, urllib.error.HTTPError):
        return error.code == 429 or error.code >= 500
    return not isinstance(getattr(error, "reason", None), ssl.SSLCertVerificationError)


def _failure(error: Exception, url: str) -> str:
    """The server that failed and why, never a path or a query: a redirected url may be signed."""
    if isinstance(error, urllib.error.HTTPError):
        url, reason = error.url, f"HTTP {error.code}"
    else:
        reason = type(getattr(error, "reason", error)).__name__
    return f"{urlsplit(url).hostname}: {reason}"


def _fetch(weight: Weight, download: Callable[[str], bytes], sleep: Callable) -> bytes:
    """Network errors, 429 and 5xx are retried, waiting twice as long each time."""
    for attempt in range(1, _ATTEMPTS + 1):
        try:
            return download(weight.url)
        except (OSError, http.client.HTTPException) as error:
            message = f"{weight.path}: {_failure(error, weight.url)}"
            if attempt == _ATTEMPTS or not _is_transient(error):
                # `from None`: the original error carries the url.
                raise ModelsError(f"{message} (attempt {attempt})") from None
        wait = 2**attempt
        print(f"models_fetch: {message}; retrying in {wait} s", file=sys.stderr)
        sleep(wait)


def fetch_models(
    manifest: Path,
    destination: Path,
    *,
    download: Callable[[str], bytes] | None = None,
    sleep: Callable[[float], None] | None = None,
) -> None:
    weights = read_manifest(manifest)
    destination.mkdir(parents=True, exist_ok=True)
    for weight in weights:
        content = _fetch(weight, download or _download, sleep or time.sleep)
        actual = hashlib.sha256(content).hexdigest()
        if actual != weight.sha256:
            raise ModelsError(f"{weight.path}: sha256 is {actual}, expected {weight.sha256}")
        target = destination / weight.path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)


def main(argv: list[str]) -> int:
    manifest, destination = map(Path, argv)
    try:
        fetch_models(manifest, destination)
    except (ModelsError, OSError) as error:
        print(f"models_fetch: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

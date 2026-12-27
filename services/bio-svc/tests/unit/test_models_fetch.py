"""Model weights are pinned by hash and fetched only while the image is built (#88, R15).

Every "weight" here is a few synthetic bytes and every download is a fake: no network.
"""

import hashlib
import http.client
import re
import socket
import ssl
import urllib.error
from email.message import Message
from pathlib import Path

import pytest

from app import models_fetch
from app.models_fetch import ModelsError, fetch_models

SERVICE = Path(__file__).parents[2]
URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "face_detector/blaze_face_short_range/float16/1/blaze_face_short_range.tflite"
)
CONTENT = b"synthetic weight"
DIGEST = hashlib.sha256(CONTENT).hexdigest()


def _manifest(tmp_path: Path, *lines: str) -> Path:
    path = tmp_path / "manifest.sha256"
    path.write_text("# comment\n\n" + "".join(f"{line}\n" for line in lines), encoding="utf-8")
    return path


def _serve(content: bytes = CONTENT):
    requested: list[str] = []

    def download(url: str) -> bytes:
        requested.append(url)
        return content

    download.requested = requested
    return download


def test_r15_a_matching_weight_is_written_under_its_manifest_path(tmp_path):
    manifest = _manifest(tmp_path, f"{DIGEST}  detector/v1.bin  {URL}")
    download = _serve()

    fetch_models(manifest, tmp_path / "out", download=download)

    assert (tmp_path / "out" / "detector" / "v1.bin").read_bytes() == CONTENT
    assert download.requested == [URL]


def test_r15_a_weight_with_another_hash_fails_and_is_not_written(tmp_path):
    manifest = _manifest(tmp_path, f"{DIGEST}  v1.bin  {URL}")

    with pytest.raises(ModelsError, match="v1.bin"):
        fetch_models(manifest, tmp_path / "out", download=_serve(b"tampered"))

    assert not (tmp_path / "out" / "v1.bin").exists()


@pytest.mark.parametrize(
    "line",
    [
        f"{DIGEST}  v1.bin",
        f"{DIGEST}  v1.bin  {URL}  extra",
        f"{DIGEST[:-1]}  v1.bin  {URL}",
        f"{DIGEST}  ../v1.bin  {URL}",
        f"{DIGEST}  /etc/v1.bin  {URL}",
        f"{DIGEST}  v1.bin  http://models.invalid/v1.bin",
        f"{DIGEST}  v1.bin  file:///etc/hostname",
    ],
)
def test_r15_an_invalid_line_fails_before_any_download(tmp_path, line):
    manifest = _manifest(tmp_path, f"{DIGEST}  ok.bin  {URL}", line)
    download = _serve()

    with pytest.raises(ModelsError):
        fetch_models(manifest, tmp_path / "out", download=download)

    assert download.requested == []


def test_r15_a_repeated_path_is_rejected(tmp_path):
    line = f"{DIGEST}  v1.bin  {URL}"

    with pytest.raises(ModelsError):
        fetch_models(_manifest(tmp_path, line, line), tmp_path / "out", download=_serve())


def test_r15_an_empty_manifest_leaves_an_empty_folder(tmp_path):
    fetch_models(_manifest(tmp_path), tmp_path / "out", download=_serve())

    assert list((tmp_path / "out").iterdir()) == []


def test_r15_the_command_exits_with_an_error_on_a_hash_mismatch(tmp_path, monkeypatch, capsys):
    manifest = _manifest(tmp_path, f"{DIGEST}  v1.bin  {URL}")
    monkeypatch.setattr(models_fetch, "_download", _serve(b"tampered"))

    assert models_fetch.main([str(manifest), str(tmp_path / "out")]) == 1
    assert "v1.bin" in capsys.readouterr().err


def _failing(*errors: Exception, content: bytes = CONTENT):
    """Raises each error in turn, then serves the content."""
    pending = list(errors)
    requested: list[str] = []

    def download(url: str) -> bytes:
        requested.append(url)
        if pending:
            raise pending.pop(0)
        return content

    download.requested = requested
    return download


def _http_error(code: int, url: str = URL) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(url, code, "Backend.max_conn reached", Message(), None)


TRANSIENT = [
    _http_error(429),
    _http_error(500),
    _http_error(503),
    urllib.error.URLError(socket.gaierror(-2, "Name or service not known")),
    TimeoutError(),
    ConnectionResetError(),
    http.client.IncompleteRead(b"half"),
]


@pytest.mark.parametrize("error", TRANSIENT, ids=repr)
def test_r15_a_transient_network_error_is_retried(tmp_path, error):
    manifest = _manifest(tmp_path, f"{DIGEST}  v1.bin  {URL}")
    download = _failing(error)

    fetch_models(manifest, tmp_path / "out", download=download, sleep=lambda _: None)

    assert (tmp_path / "out" / "v1.bin").read_bytes() == CONTENT
    assert len(download.requested) == 2


def test_r15_the_retries_wait_longer_each_time_and_are_limited(tmp_path):
    manifest = _manifest(tmp_path, f"{DIGEST}  v1.bin  {URL}")
    download = _failing(*[_http_error(503)] * 20)
    waits: list[float] = []

    with pytest.raises(ModelsError):
        fetch_models(manifest, tmp_path / "out", download=download, sleep=waits.append)

    assert len(download.requested) == 5
    assert waits == [2, 4, 8, 16]
    assert not (tmp_path / "out" / "v1.bin").exists()


@pytest.mark.parametrize(
    "error",
    [
        _http_error(403),
        _http_error(404),
        urllib.error.URLError(ssl.SSLCertVerificationError("self-signed certificate")),
    ],
    ids=repr,
)
def test_r15_an_error_that_will_not_go_away_is_not_retried(tmp_path, error):
    manifest = _manifest(tmp_path, f"{DIGEST}  v1.bin  {URL}")
    download = _failing(error)

    with pytest.raises(ModelsError):
        fetch_models(manifest, tmp_path / "out", download=download, sleep=pytest.fail)

    assert len(download.requested) == 1


def test_r15_a_hash_mismatch_is_not_retried(tmp_path):
    manifest = _manifest(tmp_path, f"{DIGEST}  v1.bin  {URL}")
    download = _serve(b"tampered")

    with pytest.raises(ModelsError, match="sha256"):
        fetch_models(manifest, tmp_path / "out", download=download, sleep=pytest.fail)

    assert len(download.requested) == 1


def test_r15_the_final_error_names_the_file_and_server_without_url_parameters(
    tmp_path, monkeypatch, capsys
):
    """A release download is redirected to a signed URL: the server that failed, not its token."""
    manifest = _manifest(tmp_path, f"{DIGEST}  detector/v1.bin  {URL}")
    redirected = "https://assets.example.invalid/blob/abc?sig=SIGNATURE&se=2026#frag"
    monkeypatch.setattr(models_fetch, "_download", _failing(*[_http_error(503, redirected)] * 20))
    monkeypatch.setattr(models_fetch.time, "sleep", lambda _: None)

    assert models_fetch.main([str(manifest), str(tmp_path / "out")]) == 1

    output = capsys.readouterr().err
    assert "detector/v1.bin" in output
    assert "assets.example.invalid" in output
    assert "503" in output
    assert not any(part in output for part in ("SIGNATURE", "sig=", "frag", "/blob/"))


def test_r15_the_versioned_manifest_is_well_formed():
    fetched = models_fetch.read_manifest(SERVICE / "models" / "manifest.sha256")

    assert all(re.fullmatch(r"[0-9a-f]{64}", entry.sha256) for entry in fetched)


MEDIAPIPE = "https://storage.googleapis.com/mediapipe-models"
SILENT_FACE = "https://github.com/minivision-ai/Silent-Face-Anti-Spoofing/raw"
COMMIT = "a" * 40


@pytest.mark.parametrize(
    "url",
    [
        f"{MEDIAPIPE}/face_detector/blaze_face_short_range/float16/1/blaze_face_short_range.tflite",
        f"{MEDIAPIPE}/face_landmarker/face_landmarker/float16/1/face_landmarker.task",
        f"{MEDIAPIPE}/object_detector/efficientdet_lite0/float16/1/efficientdet_lite0.tflite",
        "https://github.com/serengil/deepface_models/releases/download/v1.0/arcface_weights.h5",
        f"{SILENT_FACE}/{COMMIT}/resources/anti_spoof_models/2.7_80x80_MiniFASNetV2.pth",
        f"{SILENT_FACE}/{COMMIT}/resources/anti_spoof_models/4_0_0_80x80_MiniFASNetV1SE.pth",
    ],
)
def test_r15_every_model_with_a_reviewed_licence_can_be_pinned(tmp_path, url):
    manifest = _manifest(tmp_path, f"{DIGEST}  model.bin  {url}")

    assert [weight.url for weight in models_fetch.read_manifest(manifest)] == [url]


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/ultralytics/assets/releases/download/v8.3.0/yolov8n.pt",
        f"{SILENT_FACE}/{COMMIT}/resources/detection_model/Widerface-RetinaFace.caffemodel",
        f"{SILENT_FACE}/master/resources/anti_spoof_models/2.7_80x80_MiniFASNetV2.pth",
        f"{MEDIAPIPE}/face_landmarker/face_landmarker/float16/latest/face_landmarker.task",
        f"{MEDIAPIPE}/face_landmarker/face_landmarker/float16/1/face_landmarker.task?alt=other",
    ],
)
def test_r15_a_model_without_licence_review_or_fixed_version_is_refused(tmp_path, url):
    download = _serve()

    with pytest.raises(ModelsError, match="licence"):
        fetch_models(
            _manifest(tmp_path, f"{DIGEST}  model.bin  {url}"), tmp_path / "out", download=download
        )

    assert download.requested == []


SILENT_FACE_PINNED = f"{SILENT_FACE}/b6d5f04ad78778917853b25c778acef6d5626d15/resources"
PINNED = {
    "mediapipe/blaze_face_short_range.tflite": (
        "b4578f35940bf5a1a655214a1cce5cab13eba73c1297cd78e1a04c2380b0152f",
        f"{MEDIAPIPE}/face_detector/blaze_face_short_range/float16/1/blaze_face_short_range.tflite",
    ),
    "mediapipe/face_landmarker.task": (
        "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff",
        f"{MEDIAPIPE}/face_landmarker/face_landmarker/float16/1/face_landmarker.task",
    ),
    "mediapipe/efficientdet_lite0.tflite": (
        "4b59100025bea1235a84c1038879a6cccc9f6c49f5e41144e91e74d99e780993",
        f"{MEDIAPIPE}/object_detector/efficientdet_lite0/float16/1/efficientdet_lite0.tflite",
    ),
    "deepface/.deepface/weights/arcface_weights.h5": (
        "6336979c0c602cae08d1122a66f4dfb862d059bbcd8ef80306aef2b2249b0c93",
        "https://github.com/serengil/deepface_models/releases/download/v1.0/arcface_weights.h5",
    ),
    "silent-face/2.7_80x80_MiniFASNetV2.pth": (
        "a5eb02e1843f19b5386b953cc4c9f011c3f985d0ee2bb9819eea9a142099bec0",
        f"{SILENT_FACE_PINNED}/anti_spoof_models/2.7_80x80_MiniFASNetV2.pth",
    ),
    "silent-face/4_0_0_80x80_MiniFASNetV1SE.pth": (
        "84ee1d37d96894d5e82de5a57df044ef80a58be2b218b5ed7cdfd875ec2f5990",
        f"{SILENT_FACE_PINNED}/anti_spoof_models/4_0_0_80x80_MiniFASNetV1SE.pth",
    ),
}


def test_r15_the_versioned_manifest_pins_the_six_reviewed_weights():
    pinned = models_fetch.read_manifest(SERVICE / "models" / "manifest.sha256")

    assert {str(weight.path): (weight.sha256, weight.url) for weight in pinned} == PINNED


def test_r15_the_application_never_imports_the_downloader():
    others = [p for p in (SERVICE / "app").rglob("*.py") if p.name != "models_fetch.py"]

    assert others
    assert not any("models_fetch" in p.read_text(encoding="utf-8") for p in others)

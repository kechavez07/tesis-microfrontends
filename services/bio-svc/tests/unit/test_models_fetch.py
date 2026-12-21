"""Model weights are pinned by hash and fetched only while the image is built (#88, R15).

Every "weight" here is a few synthetic bytes and every download is a fake: no network.
"""

import hashlib
import re
from pathlib import Path

import pytest

from app import models_fetch
from app.models_fetch import ModelsError, fetch_models

SERVICE = Path(__file__).parents[2]
URL = "https://models.invalid/v1/detector.bin"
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


def test_r15_the_versioned_manifest_is_well_formed(tmp_path):
    fetched = models_fetch.read_manifest(SERVICE / "models" / "manifest.sha256")

    assert all(re.fullmatch(r"[0-9a-f]{64}", entry.sha256) for entry in fetched)


def test_r15_the_application_never_imports_the_downloader():
    others = [p for p in (SERVICE / "app").rglob("*.py") if p.name != "models_fetch.py"]

    assert others
    assert not any("models_fetch" in p.read_text(encoding="utf-8") for p in others)

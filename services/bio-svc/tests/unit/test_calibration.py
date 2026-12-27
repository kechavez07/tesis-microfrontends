"""[BIO-004] Calibration of tau (ADR-0013, ADR-0021). Only synthetic noise, never a face."""

import json

import cv2
import numpy as np
import pytest
from support import make_env, record_file_writes

from app import calibration
from app.config import load_settings


class FakeEmbedder:
    """Three solid 8x8 blocks pick the vector: images of one identity stay close."""

    version_modelo = "synthetic-v1"

    def __init__(self):
        self.returned = []

    def embed(self, frame):
        high, low, sample = (round(float(frame[:, x : x + 8].mean()) / 12) for x in (0, 8, 16))
        identity = high * 20 + low
        vector = np.random.default_rng(identity).standard_normal(512)
        vector += 0.1 * np.random.default_rng([identity, sample]).standard_normal(512)
        self.returned.append(vector.astype(np.float32))
        return self.returned[-1]


def make_dataset(root, identities=6, samples=3):
    for identity in range(identities):
        folder = root / f"person_{identity}"
        folder.mkdir(parents=True)
        for sample in range(samples):
            image = np.zeros((8, 24, 3), np.uint8)
            for block, code in enumerate((*divmod(identity, 20), sample)):
                image[:, block * 8 : block * 8 + 8] = code * 12
            encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 100])[1]
            (folder / f"{sample}.jpg").write_bytes(encoded.tobytes())
    return root


@pytest.mark.parametrize("allowed", [0, 1, 3])
def test_bio_004_tau_is_the_largest_value_within_the_target_fmr(allowed):
    """[BIO-004] `distance <= tau` accepts at most FMR of the impostor pairs."""
    impostors = np.linspace(0.2, 1.2, 30_000)
    fmr = (allowed + 0.5) / impostors.size

    tau = calibration.threshold_at_fmr(impostors, fmr)

    assert np.count_nonzero(impostors <= tau) == allowed
    assert np.count_nonzero(impostors <= np.nextafter(tau, np.inf)) == allowed + 1


def test_bio_004_tau_never_exceeds_the_fmr_with_tied_distances():
    impostors = np.array([0.3] * 5 + [0.9] * 29_995)

    tau = calibration.threshold_at_fmr(impostors, 1e-4)  # 3 allowed, but 5 share the lowest value

    assert np.count_nonzero(impostors <= tau) == 0


def test_bio_004_calibration_needs_at_least_30000_impostor_pairs():
    with pytest.raises(calibration.CalibrationError):
        calibration.threshold_at_fmr(np.full(29_999, 0.5), 1e-4)


def test_bio_004_a_non_finite_distance_aborts_the_calibration():
    impostors = np.full(30_000, 0.5)
    impostors[7] = np.nan

    with pytest.raises(calibration.CalibrationError):
        calibration.threshold_at_fmr(impostors, 1e-4)


def test_bio_004_impostor_pairs_are_distinct_cross_identity_and_reproducible():
    labels = np.repeat(np.arange(300), 2)

    pairs = calibration.impostor_pairs(labels, 30_000, seed=1)

    assert pairs.shape == (30_000, 2)
    assert np.all(labels[pairs[:, 0]] != labels[pairs[:, 1]])
    assert np.all(pairs[:, 0] < pairs[:, 1])
    assert len(np.unique(pairs, axis=0)) == 30_000
    assert np.array_equal(pairs, calibration.impostor_pairs(labels, 30_000, seed=1))


def test_bio_004_too_small_a_dataset_cannot_give_the_impostor_pairs():
    with pytest.raises(calibration.CalibrationError):
        calibration.impostor_pairs(np.arange(100), 30_000, seed=1)  # only 4950 exist


def test_bio_004_report_is_aggregate_and_its_tau_is_accepted_by_the_service(tmp_path, capsys):
    dataset = make_dataset(tmp_path / "lfw", identities=300, samples=2)
    embedder = FakeEmbedder()
    env = make_env(tmp_path)

    with record_file_writes() as writes:
        code = calibration.main([str(dataset), "--impostor-pairs", "30000"], embedder=embedder)

    out, err = capsys.readouterr()
    assert code == 0, err
    report = json.loads(out)
    assert writes == []
    assert set(report) == {
        "version_modelo",
        "tau",
        "fmr_objetivo",
        "fmr_observada",
        "fnmr",
        "identidades",
        "imagenes",
        "imagenes_sin_cara",
        "pares_impostores",
        "pares_genuinos",
        "semilla",
    }
    assert report["identidades"] == 300
    assert report["imagenes"] == 600
    assert report["pares_genuinos"] == 300
    assert report["pares_impostores"] >= 30_000
    assert report["fmr_observada"] <= report["fmr_objetivo"] == 1e-4
    assert "person_" not in out and str(dataset) not in out
    assert not any(vector.any() for vector in embedder.returned)
    env["BIO_UMBRAL_TAU"] = report["tau"]
    assert load_settings(env).tau == float(report["tau"])


def test_r8_frames_are_overwritten_when_the_embedder_fails(tmp_path):
    """[BIO-004] The calibration does not keep a frame after a failure."""
    frames = []

    class Failing(FakeEmbedder):
        def embed(self, frame):
            frames.append(frame)
            if len(frames) == 3:
                raise RuntimeError("synthetic failure")
            return super().embed(frame)

    dataset = make_dataset(tmp_path, identities=300, samples=2)

    with pytest.raises(RuntimeError):
        calibration.main([str(dataset), "--impostor-pairs", "30000"], embedder=Failing())

    assert len(frames) == 3
    assert not any(frame.any() for frame in frames)


def test_bio_004_without_the_models_the_script_fails_closed(tmp_path, capsys, monkeypatch):
    from app import loader

    def missing(*args, **kwargs):
        raise FileNotFoundError("/app/models/secret-path")

    monkeypatch.setattr(loader, "load_calibration_embedder", missing)

    code = calibration.main([str(make_dataset(tmp_path))])

    captured = capsys.readouterr()
    assert code == 2
    assert captured.out == ""
    assert "modelo" in captured.err
    assert "#88" not in captured.err and "secret-path" not in captured.err


def test_bio_004_without_an_injected_embedder_the_script_loads_the_real_one(
    tmp_path, capsys, monkeypatch
):
    from app import loader

    monkeypatch.setattr(loader, "load_calibration_embedder", lambda *args: FakeEmbedder())
    dataset = make_dataset(tmp_path, identities=300, samples=2)

    assert calibration.main([str(dataset), "--impostor-pairs", "30000"]) == 0
    assert json.loads(capsys.readouterr().out)["version_modelo"] == "synthetic-v1"


def test_bio_004_images_without_a_detectable_face_are_left_out_and_counted(tmp_path, capsys):
    """[BIO-004] A public dataset has some: they must not stop or distort the run silently."""
    from app.templates import NoFaceError

    class Picky(FakeEmbedder):
        def embed(self, frame):
            if len(self.returned) == 3 and not getattr(self, "refused", False):
                self.refused = True
                raise NoFaceError
            return super().embed(frame)

    dataset = make_dataset(tmp_path, identities=300, samples=2)

    code = calibration.main([str(dataset), "--impostor-pairs", "30000"], embedder=Picky())

    report = json.loads(capsys.readouterr().out)
    assert code == 0
    assert report["imagenes_sin_cara"] == 1
    assert report["imagenes"] == 599
    assert report["pares_genuinos"] == 299


@pytest.mark.parametrize("content", [None, b"not an image"])
def test_bio_004_an_unusable_dataset_fails_without_naming_files(tmp_path, capsys, content):
    if content is not None:
        (tmp_path / "person_0").mkdir()
        (tmp_path / "person_0" / "0.jpg").write_bytes(content)

    code = calibration.main([str(tmp_path)], embedder=FakeEmbedder())

    captured = capsys.readouterr()
    assert code != 0
    assert captured.out == ""
    assert "person_0" not in captured.err

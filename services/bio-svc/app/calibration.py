"""Calibration of tau on LFW at a target FMR (ADR-0013). `python -m app.calibration <lfw_dir>`.

The dataset is mounted outside the repository. Images and embeddings stay in memory and only
aggregate figures are printed (R8, R11). tau is a cosine distance (ADR-0021).
"""

import argparse
import json
import math
import sys
from collections.abc import Sequence
from pathlib import Path

import cv2
import numpy as np

from app import loader
from app.config import MODELS_DIR
from app.templates import Embedder, NoFaceError, cosine_distance

TARGET_FMR = 1e-4
MIN_IMPOSTOR_PAIRS = 30_000
# Ten times the minimum: about 30 false matches at the target FMR instead of 3.
DEFAULT_IMPOSTOR_PAIRS = 300_000
DEFAULT_SEED = 73
TAU_DECIMALS = 6


class CalibrationError(Exception):
    pass


def threshold_at_fmr(impostors: np.ndarray, fmr: float) -> float:
    """Largest tau whose share of impostor distances `<= tau` does not exceed `fmr`."""
    if impostors.size < MIN_IMPOSTOR_PAIRS:
        raise CalibrationError(f"hacen falta al menos {MIN_IMPOSTOR_PAIRS} pares impostores")
    if not np.isfinite(impostors).all():
        raise CalibrationError("hay distancias no finitas")
    allowed = int(impostors.size * fmr)
    first_rejected = np.partition(impostors, allowed)[allowed]
    return float(np.nextafter(first_rejected, -np.inf))


def impostor_pairs(labels: np.ndarray, count: int, *, seed: int) -> np.ndarray:
    """`count` distinct index pairs `(i < j)` of different identities, reproducible by `seed`."""
    _, per_identity = np.unique(labels, return_counts=True)
    size = labels.size
    available = (size * size - int((per_identity**2).sum())) // 2
    if available < count:
        raise CalibrationError(f"el conjunto solo permite {available} pares impostores")
    generator = np.random.default_rng(seed)
    keys = np.empty(0, dtype=np.int64)
    while keys.size < count:
        first, second = generator.integers(size, size=(2, count))
        low, high = np.minimum(first, second), np.maximum(first, second)
        valid = labels[low] != labels[high]
        keys = np.concatenate([keys, low[valid] * size + high[valid]])
        # Deduplicate keeping the draw order: sorting would bias the cut towards low indexes.
        keys = keys[np.sort(np.unique(keys, return_index=True)[1])]
    return np.column_stack(np.divmod(keys[:count], size))


def _read(path: Path) -> np.ndarray:
    data = np.frombuffer(path.read_bytes(), np.uint8)
    frame = cv2.imdecode(data, cv2.IMREAD_COLOR) if data.size else None
    if frame is None:
        raise CalibrationError("hay una imagen que no se puede decodificar")
    return frame


def _images(root: Path) -> tuple[list[Path], np.ndarray]:
    """LFW layout: one folder per identity."""
    paths = sorted(root.glob("*/*.jpg"))
    if not paths:
        raise CalibrationError("no hay imágenes con la estructura <identidad>/<imagen>.jpg")
    _, labels = np.unique([path.parent.name for path in paths], return_inverse=True)
    return paths, labels


def _embed(paths: Sequence[Path], embedder: Embedder) -> tuple[np.ndarray, np.ndarray]:
    """The embeddings, and which images gave one: without a detectable face there is none."""
    matrix = None
    kept = np.zeros(len(paths), dtype=bool)
    completed = False
    try:
        for index, path in enumerate(paths):
            frame = _read(path)
            try:
                returned = embedder.embed(frame)
            except NoFaceError:
                continue
            finally:
                frame.fill(0)
            if matrix is None:
                matrix = np.empty((len(paths), returned.size), dtype=np.float32)
            matrix[np.count_nonzero(kept)] = returned
            kept[index] = True
            returned.fill(0)
        if matrix is None:
            raise CalibrationError("ninguna imagen tiene una cara detectable")
        completed = True
        return matrix[: np.count_nonzero(kept)], kept
    finally:
        if not completed and matrix is not None:
            matrix.fill(0)


def _distances(matrix: np.ndarray, pairs: np.ndarray) -> np.ndarray:
    # The service computes its distance with this function: the calibration must not differ.
    return np.array([cosine_distance(matrix[i], matrix[j]) for i, j in pairs], dtype=np.float64)


def _genuine_pairs(labels: np.ndarray) -> np.ndarray:
    pairs = []
    for label in range(int(labels.max()) + 1):
        members = np.flatnonzero(labels == label)
        first, second = np.triu_indices(members.size, k=1)
        pairs.append(np.column_stack((members[first], members[second])))
    return np.concatenate(pairs)


def calibrate(root: Path, embedder: Embedder, *, pairs: int, seed: int) -> dict:
    if pairs < MIN_IMPOSTOR_PAIRS:
        raise CalibrationError(f"hacen falta al menos {MIN_IMPOSTOR_PAIRS} pares impostores")
    paths, labels = _images(root)
    # Fails before the slow part if the dataset is too small.
    impostor_pairs(labels, pairs, seed=seed)
    if not _genuine_pairs(labels).size:
        raise CalibrationError("ninguna identidad tiene dos imágenes: no hay pares genuinos")

    matrix, kept = _embed(paths, embedder)
    try:
        labels = labels[kept]
        impostor_index = impostor_pairs(labels, pairs, seed=seed)
        genuine_index = _genuine_pairs(labels)
        if not genuine_index.size:
            raise CalibrationError("ninguna identidad tiene dos imágenes con cara detectable")
        impostors = _distances(matrix, impostor_index)
        genuine = _distances(matrix, genuine_index)
    finally:
        matrix.fill(0)

    scale = 10**TAU_DECIMALS
    # Rounded down, so the printed value keeps the FMR guarantee.
    tau = math.floor(threshold_at_fmr(impostors, TARGET_FMR) * scale) / scale
    if not 0.0 < tau < 1.0:
        raise CalibrationError("el umbral calibrado queda fuera de (0, 1)")
    if not np.isfinite(genuine).all():
        raise CalibrationError("hay distancias no finitas")
    return {
        "version_modelo": embedder.version_modelo,
        "tau": f"{tau:.{TAU_DECIMALS}f}",
        "fmr_objetivo": TARGET_FMR,
        "fmr_observada": np.count_nonzero(impostors <= tau) / impostors.size,
        "fnmr": np.count_nonzero(genuine > tau) / genuine.size,
        "identidades": len(np.unique(labels)),
        "imagenes": len(labels),
        "imagenes_sin_cara": len(paths) - len(labels),
        "pares_impostores": len(impostors),
        "pares_genuinos": len(genuine),
        "semilla": seed,
    }


def main(argv: Sequence[str] | None = None, *, embedder: Embedder | None = None) -> int:
    parser = argparse.ArgumentParser(prog="app.calibration", description=__doc__.split("\n")[0])
    parser.add_argument("dataset", type=Path, help="LFW, montado fuera del repositorio")
    parser.add_argument("--impostor-pairs", type=int, default=DEFAULT_IMPOSTOR_PAIRS)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args(argv)

    # Fail closed: a threshold is only meaningful for the model that will serve it.
    if embedder is None:
        try:
            embedder = loader.load_calibration_embedder(MODELS_DIR)
        except Exception as error:
            # Only the type: the message may carry a path.
            reason = type(error).__name__
            print(f"error: no se puede cargar el modelo de embeddings ({reason})", file=sys.stderr)
            return 2
    try:
        report = calibrate(args.dataset, embedder, pairs=args.impostor_pairs, seed=args.seed)
    except CalibrationError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except OSError:
        # The message of an OSError carries the path, which names a person.
        print("error: no se puede leer el conjunto de datos", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

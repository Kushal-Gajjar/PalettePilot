from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from time import perf_counter
from typing import Any

import numpy as np
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATASET = ROOT / "data" / "sample_pixels.csv"
DEFAULT_OUTPUT = ROOT / "data" / "evaluation_results.json"
SILHOUETTE_SAMPLE_SIZE = 2000
RANDOM_STATE = 42
REQUIRED_FIELDS = ("image_id", "x", "y", "r", "g", "b")


def load_dataset(path: Path) -> tuple[np.ndarray, list[str]]:
    with Path(path).open("r", newline="", encoding="utf-8") as csv_file:
        reader = csv.DictReader(csv_file)
        if reader.fieldnames is None or any(
            field not in reader.fieldnames for field in REQUIRED_FIELDS
        ):
            raise ValueError(f"Dataset must contain columns: {', '.join(REQUIRED_FIELDS)}")
        colors: list[tuple[int, int, int]] = []
        image_ids: list[str] = []
        for line_number, row in enumerate(reader, start=2):
            try:
                rgb = (int(row["r"]), int(row["g"]), int(row["b"]))
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid RGB value on CSV line {line_number}.") from exc
            if any(channel < 0 or channel > 255 for channel in rgb):
                raise ValueError(
                    f"RGB values must be integers from 0 to 255 on CSV line {line_number}."
                )
            colors.append(rgb)
            image_ids.append(row["image_id"])
    if not colors:
        raise ValueError("The pixel dataset has no rows.")
    return np.asarray(colors, dtype=np.uint8), image_ids


def reconstruction_rmse(
    pixels: np.ndarray, labels: np.ndarray, centers: np.ndarray
) -> float:
    rounded = np.rint(centers).clip(0, 255).astype(np.float32)
    reconstructed = rounded[labels]
    return float(np.sqrt(np.mean((pixels.astype(np.float32) - reconstructed) ** 2)))


def calculate_inertia(
    pixels: np.ndarray, labels: np.ndarray, centers: np.ndarray
) -> float:
    differences = pixels.astype(np.float64) - centers[labels].astype(np.float64)
    squared_distances = np.sum(differences * differences, axis=1, dtype=np.float64)
    return float(np.sum(squared_distances, dtype=np.float64))


def evaluate_dataset(
    dataset_path: Path = DEFAULT_DATASET,
    output_path: Path = DEFAULT_OUTPUT,
) -> dict[str, Any]:
    pixels, image_ids = load_dataset(dataset_path)
    distinct_count = len(np.unique(pixels, axis=0))
    results: list[dict[str, Any]] = []

    for requested_k in range(3, 9):
        effective_k = min(requested_k, distinct_count, len(pixels))
        if effective_k < 1:
            raise ValueError("At least one distinct RGB color is required.")
        values = pixels.astype(np.float32)
        model = KMeans(
            n_clusters=effective_k,
            random_state=RANDOM_STATE,
            n_init=10,
            max_iter=100,
            algorithm="lloyd",
        )
        started = perf_counter()
        with threadpool_limits(limits=1):
            labels = model.fit_predict(values)
        processing_ms = (perf_counter() - started) * 1000

        valid_labels = len(np.unique(labels))
        silhouette: float | None = None
        silhouette_note: str | None = None
        if 2 <= valid_labels < len(values):
            sample_size = min(SILHOUETTE_SAMPLE_SIZE, len(values))
            try:
                silhouette = float(
                    silhouette_score(
                        values,
                        labels,
                        sample_size=sample_size,
                        random_state=RANDOM_STATE,
                    )
                )
            except ValueError as exc:
                silhouette_note = f"Not calculated for this sample: {exc}"
        else:
            silhouette_note = "Not valid because the data has fewer than two clusters."

        results.append(
            {
                "requested_k": requested_k,
                "effective_k": valid_labels,
                "inertia": round(
                    calculate_inertia(values, labels, model.cluster_centers_), 1
                ),
                "silhouette_score": (
                    round(silhouette, 6) if silhouette is not None else None
                ),
                "silhouette_note": silhouette_note,
                "reconstruction_rmse_rgb": round(
                    reconstruction_rmse(values, labels, model.cluster_centers_), 6
                ),
                "processing_ms": round(processing_ms, 3),
            }
        )

    resolved_dataset = Path(dataset_path).resolve()
    try:
        dataset_reference = resolved_dataset.relative_to(ROOT).as_posix()
    except ValueError:
        dataset_reference = resolved_dataset.name

    report = {
        "dataset": dataset_reference,
        "dataset_rows": int(len(pixels)),
        "image_count": len(set(image_ids)),
        "image_ids": sorted(set(image_ids)),
        "clustering": {
            "algorithm": "sklearn.cluster.KMeans",
            "random_state": RANDOM_STATE,
            "n_init": 10,
            "max_iter": 100,
            "color_reconstruction_error": (
                "RMSE over all RGB channels between sampled pixel values and "
                "their assigned rounded cluster center, on a 0-255 scale."
            ),
            "processing_time": "K-Means fit_predict wall time; silhouette time excluded.",
            "silhouette": (
                f"Euclidean silhouette score using deterministic random_state={RANDOM_STATE} "
                f"subsampling up to {SILHOUETTE_SAMPLE_SIZE:,} dataset rows; omitted "
                "when fewer than two clusters are present or the score is invalid."
            ),
        },
        "results": results,
    }

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate K-Means clustering on the generated pixel CSV."
    )
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    report = evaluate_dataset(args.dataset, args.output)
    print(
        f"Evaluated {report['dataset_rows']:,} pixels from "
        f"{report['image_count']} images; wrote {args.output}."
    )
    for result in report["results"]:
        silhouette = result["silhouette_score"]
        silhouette_text = "n/a" if silhouette is None else f"{silhouette:.4f}"
        print(
            f"k={result['requested_k']} inertia={result['inertia']:.2f} "
            f"silhouette={silhouette_text} "
            f"RMSE={result['reconstruction_rmse_rgb']:.3f} "
            f"fit={result['processing_ms']:.2f} ms"
        )


if __name__ == "__main__":
    main()

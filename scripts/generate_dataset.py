from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Iterator

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_DIR = ROOT / "static" / "samples"
DEFAULT_OUTPUT = ROOT / "data" / "sample_pixels.csv"
SAMPLES = (
    ("ember-ridge", "ember-ridge.png"),
    ("lunar-bloom", "lunar-bloom.png"),
    ("tidal-cove", "tidal-cove.png"),
)
MAX_GRID_WIDTH = 160
MAX_GRID_HEIGHT = 100
ALPHA_THRESHOLD = 16
CSV_FIELDS = ("image_id", "x", "y", "r", "g", "b")


def _indices(length: int, maximum: int) -> list[int]:
    count = min(length, maximum)
    if count <= 1:
        return [0]
    return sorted(
        {
            round(index * (length - 1) / (count - 1))
            for index in range(count)
        }
    )


def sample_image_rows(image_id: str, image_path: Path) -> Iterator[dict[str, int | str]]:
    with Image.open(image_path) as opened:
        image = ImageOps.exif_transpose(opened).convert("RGBA")
        pixels = image.load()
        width, height = image.size
        for y in _indices(height, MAX_GRID_HEIGHT):
            for x in _indices(width, MAX_GRID_WIDTH):
                red, green, blue, alpha = pixels[x, y]
                if alpha > ALPHA_THRESHOLD:
                    yield {
                        "image_id": image_id,
                        "x": x,
                        "y": y,
                        "r": red,
                        "g": green,
                        "b": blue,
                    }


def generate_dataset(output_path: Path = DEFAULT_OUTPUT) -> int:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    row_count = 0
    with output_path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for image_id, filename in SAMPLES:
            image_path = SAMPLE_DIR / filename
            if not image_path.is_file():
                raise FileNotFoundError(f"Bundled sample image is missing: {image_path}")
            for row in sample_image_rows(image_id, image_path):
                writer.writerow(row)
                row_count += 1
    return row_count


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build the public pixel dataset from bundled sample images only."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="CSV output path (defaults to data/sample_pixels.csv).",
    )
    args = parser.parse_args()
    count = generate_dataset(args.output)
    print(f"Wrote {count:,} bundled-image pixels to {args.output}")


if __name__ == "__main__":
    main()

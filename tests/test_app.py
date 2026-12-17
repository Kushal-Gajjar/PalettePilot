from __future__ import annotations

import io
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from app import app
from palette_engine import (
    PaletteInputError,
    analyze_image,
    build_themes,
    contrast_ratio,
    hex_to_rgb,
    rgb_to_hex,
)
from scripts.evaluate import load_dataset
from scripts.generate_dataset import generate_dataset

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_IMAGE = ROOT / "static" / "samples" / "ember-ridge.png"


def image_bytes(
    image_format: str,
    mode: str = "RGB",
    size: tuple[int, int] = (32, 24),
    color: tuple[int, ...] | None = None,
) -> bytes:
    if color is None:
        color = (72, 140, 190, 255) if mode == "RGBA" else (72, 140, 190)
    image = Image.new(mode, size, color)
    output = io.BytesIO()
    image.save(output, format=image_format)
    return output.getvalue()


class PalettePilotTests(unittest.TestCase):
    def setUp(self) -> None:
        app.config.update(TESTING=True)
        self.client = app.test_client()

    def test_health_and_bundled_samples(self) -> None:
        self.assertEqual(self.client.get("/api/health").json["status"], "ok")
        samples = self.client.get("/api/samples").get_json()
        self.assertEqual(
            [sample["id"] for sample in samples],
            ["ember-ridge", "lunar-bloom", "tidal-cove"],
        )
        for sample in samples:
            response = self.client.get(sample["url"])
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.mimetype, "image/png")
            response.close()

    def test_palette_response_comes_from_backend_and_is_well_formed(self) -> None:
        response = self.client.post(
            "/api/palette",
            data={"sample_id": "ember-ridge", "k": "5"},
        )
        self.assertEqual(response.status_code, 200)
        result = response.get_json()
        self.assertEqual(result["source"]["kind"], "sample")
        self.assertEqual(result["requested_count"], 5)
        self.assertGreater(result["sampled_pixels"], 0)
        self.assertGreaterEqual(result["effective_count"], 3)
        self.assertEqual(len(result["palette"]), result["effective_count"])
        self.assertTrue(
            all(
                {"hex", "rgb", "count", "percentage"} <= color.keys()
                for color in result["palette"]
            )
        )
        self.assertAlmostEqual(
            sum(color["percentage"] for color in result["palette"]),
            100.0,
            places=2,
        )
        self.assertEqual(set(result["themes"]), {"light", "dark"})
        self.assertIn("inertia", result["metrics"])
        self.assertIn("reconstruction_rmse", result["metrics"])
        self.assertIn("processing_ms", result["metrics"])

    def test_sample_analysis_is_reproducible_except_for_wall_time(self) -> None:
        image = SAMPLE_IMAGE.read_bytes()
        first = analyze_image(image, 5, {"kind": "sample", "id": "test", "name": "Test"})
        second = analyze_image(image, 5, {"kind": "sample", "id": "test", "name": "Test"})
        self.assertEqual(first.to_dict()["palette"], second.to_dict()["palette"])
        self.assertEqual(first.metrics["inertia"], second.metrics["inertia"])
        self.assertEqual(
            first.metrics["reconstruction_rmse"],
            second.metrics["reconstruction_rmse"],
        )

    def test_light_and_dark_theme_text_pairs_meet_wcag_aa(self) -> None:
        result = analyze_image(
            SAMPLE_IMAGE.read_bytes(),
            5,
            {"kind": "sample", "id": "test", "name": "Test"},
        )
        original_hex = [color.hex for color in result.palette]
        themes, _contrast = build_themes(result.palette)
        self.assertEqual([color.hex for color in result.palette], original_hex)
        self.assertEqual(set(themes), {"light", "dark"})
        self.assertNotEqual(original_hex, list(themes["light"].values()))
        for mode, ratios in result.contrast.items():
            with self.subTest(mode=mode):
                self.assertGreaterEqual(ratios["minimum_text"], 4.5)
                self.assertGreaterEqual(ratios["text_background"], 4.5)
                self.assertGreaterEqual(ratios["muted_background"], 4.5)
                self.assertGreaterEqual(ratios["text_surface"], 4.5)
                self.assertGreaterEqual(ratios["on_accent_accent"], 4.5)

    def test_every_bundled_sample_can_be_analyzed_at_all_palette_sizes(self) -> None:
        for sample_id in ("ember-ridge", "lunar-bloom", "tidal-cove"):
            for count in range(3, 9):
                with self.subTest(sample=sample_id, count=count):
                    response = self.client.post(
                        "/api/palette",
                        data={"sample_id": sample_id, "k": str(count)},
                    )
                    self.assertEqual(response.status_code, 200)
                    result = response.get_json()
                    self.assertLessEqual(result["effective_count"], count)

    def test_supported_upload_formats_and_in_memory_handling(self) -> None:
        cases = (
            ("PNG", "image/png", "sample.png"),
            ("JPEG", "image/jpeg", "sample.jpg"),
            ("WEBP", "image/webp", "sample.webp"),
        )
        for image_format, mime_type, filename in cases:
            with self.subTest(format=image_format):
                response = self.client.post(
                    "/api/palette",
                    data={
                        "k": "3",
                        "image": (io.BytesIO(image_bytes(image_format)), filename, mime_type),
                    },
                    content_type="multipart/form-data",
                )
                self.assertEqual(response.status_code, 200, response.get_json())
                self.assertEqual(response.get_json()["source"]["kind"], "upload")
        self.assertFalse((ROOT / "uploads").exists())

    def test_invalid_images_and_sample_ids_are_reported(self) -> None:
        response = self.client.post(
            "/api/palette",
            data={
                "k": "3",
                "image": (io.BytesIO(b"not an image"), "invalid.png", "image/png"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.get_json())
        self.assertEqual(
            self.client.post(
                "/api/palette", data={"sample_id": "..\\private.png", "k": "3"}
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post("/api/palette", data={"sample_id": "unknown", "k": "3"}).status_code,
            400,
        )
        self.assertEqual(
            self.client.post("/api/palette", data={"sample_id": "ember-ridge", "k": "2"}).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                "/api/palette",
                data=json.dumps({"sample_id": "ember-ridge", "k": 3.5}),
                content_type="application/json",
            ).status_code,
            400,
        )

    def test_monochrome_and_transparent_images(self) -> None:
        solid = image_bytes("PNG", color=(61, 61, 61))
        solid_result = analyze_image(solid, 8, {"kind": "upload", "id": "upload", "name": "gray.png"})
        self.assertEqual(solid_result.effective_count, 1)
        self.assertEqual(solid_result.palette[0].hex, "#3D3D3D")
        self.assertAlmostEqual(solid_result.palette[0].percentage, 100.0)

        gray = Image.new("L", (32, 16))
        for x in range(gray.width):
            for y in range(gray.height):
                gray.putpixel((x, y), x * 8)
        output = io.BytesIO()
        gray.save(output, format="PNG")
        gray_result = analyze_image(
            output.getvalue(),
            3,
            {"kind": "upload", "id": "upload", "name": "gray-gradient.png"},
        )
        for color in gray_result.palette:
            self.assertEqual(len(set(color.rgb)), 1)

        transparent = image_bytes("PNG", mode="RGBA", color=(255, 0, 0, 0))
        with self.assertRaisesRegex(PaletteInputError, "no visible pixels"):
            analyze_image(
                transparent,
                3,
                {"kind": "upload", "id": "upload", "name": "transparent.png"},
            )

    def test_hex_rgb_conversion_and_contrast_helpers(self) -> None:
        self.assertEqual(hex_to_rgb("#3f56c6"), (63, 86, 198))
        self.assertEqual(rgb_to_hex((63, 86, 198)), "#3F56C6")
        self.assertAlmostEqual(contrast_ratio((0, 0, 0), (255, 255, 255)), 21.0)
        with self.assertRaises(ValueError):
            hex_to_rgb("#xyz")

    def test_dataset_generator_is_reproducible_and_uses_only_bundled_samples(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            first = Path(temp_dir) / "first.csv"
            second = Path(temp_dir) / "second.csv"
            first_count = generate_dataset(first)
            second_count = generate_dataset(second)
            self.assertGreater(first_count, 0)
            self.assertEqual(first_count, second_count)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            text = first.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("image_id,x,y,r,g,b\n"))
            self.assertTrue(all(sample in text for sample in ("ember-ridge", "lunar-bloom", "tidal-cove")))
            self.assertNotIn("upload", text)

    def test_evaluator_rejects_rgb_values_outside_channel_range(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            dataset = Path(temp_dir) / "invalid.csv"
            for rgb in ("-1,0,0", "0,256,0"):
                with self.subTest(rgb=rgb):
                    dataset.write_text(
                        f"image_id,x,y,r,g,b\nsample,0,0,{rgb}\n",
                        encoding="utf-8",
                    )
                    with self.assertRaisesRegex(
                        ValueError, "RGB values must be integers from 0 to 255"
                    ):
                        load_dataset(dataset)


if __name__ == "__main__":
    unittest.main()

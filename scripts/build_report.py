from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from PIL import Image as PillowImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "project_report.pdf"
DEFAULT_METRICS = ROOT / "data" / "evaluation_results.json"
DEFAULT_DATASET = ROOT / "data" / "sample_pixels.csv"
DEFAULT_SCREENSHOTS = (
    ROOT / "screenshots" / "desktop.png",
    ROOT / "screenshots" / "mobile.png",
)


def _read_dataset_summary(dataset_path: Path) -> tuple[int, int]:
    with dataset_path.open("r", newline="", encoding="utf-8") as csv_file:
        reader = csv.DictReader(csv_file)
        if reader.fieldnames is None or not {
            "image_id",
            "x",
            "y",
            "r",
            "g",
            "b",
        }.issubset(reader.fieldnames):
            raise ValueError("The dataset is missing its documented pixel columns.")
        image_ids: set[str] = set()
        rows = 0
        for row in reader:
            rows += 1
            image_ids.add(row["image_id"])
    if rows == 0:
        raise ValueError("The dataset has no sampled pixels.")
    return rows, len(image_ids)


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "ReportTitle",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=28,
            leading=32,
            textColor=colors.HexColor("#18262A"),
            alignment=TA_LEFT,
            spaceAfter=12,
        ),
        "subtitle": ParagraphStyle(
            "ReportSubtitle",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=12,
            leading=17,
            textColor=colors.HexColor("#526267"),
            spaceAfter=20,
        ),
        "heading": ParagraphStyle(
            "SectionHeading",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=16,
            leading=20,
            textColor=colors.HexColor("#18262A"),
            spaceBefore=8,
            spaceAfter=7,
            keepWithNext=True,
        ),
        "body": ParagraphStyle(
            "ReportBody",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=9.5,
            leading=14,
            textColor=colors.HexColor("#26383D"),
            alignment=TA_LEFT,
            spaceAfter=7,
        ),
        "caption": ParagraphStyle(
            "FigureCaption",
            parent=base["Normal"],
            fontName="Helvetica-Oblique",
            fontSize=8,
            leading=11,
            textColor=colors.HexColor("#526267"),
            alignment=TA_CENTER,
            spaceAfter=14,
        ),
        "small": ParagraphStyle(
            "SmallNote",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8,
            leading=11,
            textColor=colors.HexColor("#526267"),
            spaceAfter=5,
        ),
    }


def _page_chrome(canvas: Any, document: Any) -> None:
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#D8DDD8"))
    canvas.setLineWidth(0.5)
    canvas.line(0.65 * inch, 0.53 * inch, A4[0] - 0.65 * inch, 0.53 * inch)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#687579"))
    canvas.drawString(0.65 * inch, 0.35 * inch, "PalettePilot · Image to theme studio")
    canvas.drawRightString(A4[0] - 0.65 * inch, 0.35 * inch, f"Page {document.page}")
    canvas.restoreState()


def _screenshot_flowable(path: Path) -> Image:
    if not path.is_file() or path.stat().st_size == 0:
        raise FileNotFoundError(f"An actual application screenshot is required: {path}")
    with PillowImage.open(path) as screenshot:
        width, height = screenshot.size
    max_width = 7.0 * inch
    max_height = 8.25 * inch
    scale = min(max_width / width, max_height / height)
    return Image(str(path), width=width * scale, height=height * scale)


def _metric_table(results: list[dict[str, Any]], styles: dict[str, ParagraphStyle]) -> Table:
    rows = [["Requested k", "Effective k", "Inertia", "Silhouette", "RGB RMSE", "Fit ms"]]
    for result in results:
        silhouette = result["silhouette_score"]
        rows.append(
            [
                str(result["requested_k"]),
                str(result["effective_k"]),
                f"{result['inertia']:.2f}",
                "N/A" if silhouette is None else f"{silhouette:.4f}",
                f"{result['reconstruction_rmse_rgb']:.3f}",
                f"{result['processing_ms']:.2f}",
            ]
        )
    table = Table(rows, repeatRows=1, hAlign="LEFT", colWidths=[0.78 * inch] * 6)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#18262A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("TEXTCOLOR", (0, 1), (-1, -1), colors.HexColor("#26383D")),
                ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#F3F4EF")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F4EF")]),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#D8DDD8")),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return table


def build_report(
    output_path: Path = DEFAULT_OUTPUT,
    metrics_path: Path = DEFAULT_METRICS,
    dataset_path: Path = DEFAULT_DATASET,
    screenshot_paths: tuple[Path, ...] = DEFAULT_SCREENSHOTS,
) -> Path:
    for required in (metrics_path, dataset_path, *screenshot_paths):
        if not Path(required).is_file():
            raise FileNotFoundError(f"Required measured input is missing: {required}")
    metrics = json.loads(Path(metrics_path).read_text(encoding="utf-8"))
    results = metrics.get("results")
    if not isinstance(results, list) or not results:
        raise ValueError("Evaluation results are missing; run scripts/evaluate.py first.")
    row_count, image_count = _read_dataset_summary(Path(dataset_path))
    if metrics.get("dataset_rows") != row_count:
        raise ValueError("Evaluation metrics do not match the current dataset row count.")

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    document = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        rightMargin=0.65 * inch,
        leftMargin=0.65 * inch,
        topMargin=0.62 * inch,
        bottomMargin=0.72 * inch,
        title="PalettePilot Project Report",
        author="Kushal Gajjar",
    )
    styles = _styles()
    story = [
        Spacer(1, 0.48 * inch),
        Paragraph("PalettePilot", styles["title"]),
        Paragraph(
            "Image-to-website color theme generation with deterministic K-Means clustering",
            styles["subtitle"],
        ),
        Paragraph(
            "IBM SkillsBuild × BharatCares Winter Training Program 2026 · Submission 2",
            styles["body"],
        ),
        Paragraph("Prepared by Kushal Gajjar", styles["body"]),
        Spacer(1, 0.34 * inch),
        Paragraph("Project overview", styles["heading"]),
        Paragraph(
            "PalettePilot turns an image into a small, usable website color system. "
            "It finds dominant colors with a local Python machine-learning backend, "
            "then presents the original extraction separately from accessible light "
            "and dark theme tokens.",
            styles["body"],
        ),
        Paragraph("Problem and objectives", styles["heading"]),
        Paragraph(
            "Choosing a coherent set of web colors from a photograph is a repetitive "
            "design task. The project aims to make that first step reproducible and "
            "understandable: upload or choose an image, inspect dominant colors and "
            "their pixel proportions, review a live portfolio preview, and export "
            "CSS, JSON, or a PNG swatch sheet.",
            styles["body"],
        ),
        Paragraph("Technology", styles["heading"]),
        Paragraph(
            "Python, Flask, NumPy, Scikit-learn, Pillow, HTML5, CSS3, and vanilla "
            "JavaScript. The application performs inference locally and does not "
            "require an account, database, paid API, or cloud model.",
            styles["body"],
        ),
        Paragraph("Dataset and privacy", styles["heading"]),
        Paragraph(
            f"The reproducible CSV contains {row_count:,} sampled pixels from "
            f"{image_count} bundled sample images. Each row records image_id, "
            "source-image pixel coordinates, and RGB values. The public dataset "
            "generator reads only those bundled files; private uploads are processed "
            "in memory and are never added to the dataset.",
            styles["body"],
        ),
        Paragraph("Algorithm and methodology", styles["heading"]),
        Paragraph(
            "Images are EXIF-oriented, resized deterministically to bound processing, "
            "and transparent pixels are excluded. Scikit-learn KMeans uses "
            f"random_state={metrics['clustering']['random_state']}, "
            f"n_init={metrics['clustering']['n_init']}, and Lloyd's algorithm. "
            "Cluster membership counts provide palette proportions. Light and dark "
            "theme tokens are derived separately and checked with WCAG relative "
            "luminance contrast calculations.",
            styles["body"],
        ),
        Paragraph("Measured evaluation", styles["heading"]),
        Paragraph(
            f"The evaluation script measures inertia, silhouette score where "
            f"valid, RGB reconstruction RMSE, and K-Means fit time from the "
            f"generated CSV ({row_count:,} rows).",
            styles["body"],
        ),
        _metric_table(results, styles),
        Spacer(1, 7),
        Paragraph(
            "RMSE is measured over RGB channels on the 0–255 scale, comparing each "
            "dataset pixel to its assigned rounded center. Silhouette uses the "
            "deterministic sample size and validity rules documented in the script. "
            "Fit time excludes silhouette computation.",
            styles["small"],
        ),
        PageBreak(),
        Paragraph("Working application · desktop", styles["heading"]),
        _screenshot_flowable(Path(screenshot_paths[0])),
        Paragraph("Captured from the running local application.", styles["caption"]),
        PageBreak(),
        Paragraph("Working application · mobile", styles["heading"]),
        _screenshot_flowable(Path(screenshot_paths[1])),
        Paragraph("Captured from the running local application at a mobile viewport.", styles["caption"]),
        PageBreak(),
        Paragraph("Limitations", styles["heading"]),
        Paragraph(
            "K-Means groups colors by Euclidean distance in RGB space, which is not "
            "perceptually uniform. Resizing and deterministic pixel sampling make "
            "processing practical but can miss very small image details. The included "
            "dataset has three illustrative bundled images and should not be treated "
            "as a representative population. Silhouette and reconstruction measures "
            "describe clustering structure and color error; they are not semantic "
            "image-understanding accuracy.",
            styles["body"],
        ),
        Paragraph("Conclusion", styles["heading"]),
        Paragraph(
            "PalettePilot combines image preprocessing, deterministic K-Means "
            "clustering, dataset evaluation, contrast-checked themes, a live "
            "preview, and local exports. The app runs locally, and its "
            "preprocessing, clustering, and evaluation scripts can be inspected "
            "separately.",
            styles["body"],
        ),
    ]
    document.build(story, onFirstPage=_page_chrome, onLaterPages=_page_chrome)
    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build the project PDF from real evaluation results and screenshots."
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--metrics", type=Path, default=DEFAULT_METRICS)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--desktop", type=Path, default=DEFAULT_SCREENSHOTS[0])
    parser.add_argument("--mobile", type=Path, default=DEFAULT_SCREENSHOTS[1])
    args = parser.parse_args()
    result = build_report(
        args.output,
        args.metrics,
        args.dataset,
        (args.desktop, args.mobile),
    )
    print(f"Built report using measured results and screenshots: {result}")


if __name__ == "__main__":
    main()

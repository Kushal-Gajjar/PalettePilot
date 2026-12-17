from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass
from io import BytesIO
from pathlib import PurePath
from time import perf_counter
from typing import Any

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError
from sklearn.cluster import KMeans
from threadpoolctl import threadpool_limits

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_SOURCE_PIXELS = 48_000_000
MAX_SAMPLE_SIDE = 320
SUPPORTED_FORMATS = {"JPEG", "PNG", "WEBP"}
ALPHA_THRESHOLD = 16
RANDOM_STATE = 42

_BLACK = (0, 0, 0)
_WHITE = (255, 255, 255)


class PaletteInputError(ValueError):
    """Raised when image or palette input is invalid."""


@dataclass(frozen=True)
class PaletteColor:
    hex: str
    rgb: tuple[int, int, int]
    count: int
    percentage: float


@dataclass(frozen=True)
class PaletteResult:
    source: dict[str, str]
    requested_count: int
    effective_count: int
    sampled_pixels: int
    palette: list[PaletteColor]
    themes: dict[str, dict[str, str]]
    contrast: dict[str, dict[str, float]]
    metrics: dict[str, float]

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["palette"] = [
            {**asdict(color), "rgb": list(color.rgb)} for color in self.palette
        ]
        return result


def rgb_to_hex(rgb: tuple[int, int, int] | list[int]) -> str:
    if len(rgb) != 3 or any(not 0 <= int(channel) <= 255 for channel in rgb):
        raise ValueError("RGB values must contain three integers from 0 to 255.")
    return "#" + "".join(f"{int(channel):02X}" for channel in rgb)


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    normalized = value.removeprefix("#")
    if len(normalized) != 6:
        raise ValueError("HEX colors must contain six hexadecimal digits.")
    try:
        return tuple(int(normalized[index : index + 2], 16) for index in (0, 2, 4))
    except ValueError as exc:
        raise ValueError("HEX colors must contain six hexadecimal digits.") from exc


def relative_luminance(rgb: tuple[int, int, int] | list[int]) -> float:
    channels = [channel / 255 for channel in rgb]
    linear = [
        channel / 12.92
        if channel <= 0.04045
        else ((channel + 0.055) / 1.055) ** 2.4
        for channel in channels
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(
    first: tuple[int, int, int] | list[int],
    second: tuple[int, int, int] | list[int],
) -> float:
    lighter, darker = sorted(
        (relative_luminance(first), relative_luminance(second)), reverse=True
    )
    return (lighter + 0.05) / (darker + 0.05)


def _mix(
    first: tuple[int, int, int], second: tuple[int, int, int], amount: float
) -> tuple[int, int, int]:
    return tuple(
        round(left * (1 - amount) + right * amount)
        for left, right in zip(first, second)
    )


def _ensure_contrast(
    foreground: tuple[int, int, int],
    background: tuple[int, int, int],
    target: float,
) -> tuple[int, int, int]:
    if contrast_ratio(foreground, background) >= target:
        return foreground

    endpoint = max((_BLACK, _WHITE), key=lambda color: contrast_ratio(color, background))
    low, high = 0.0, 1.0
    for _ in range(24):
        amount = (low + high) / 2
        candidate = _mix(foreground, endpoint, amount)
        if contrast_ratio(candidate, background) >= target:
            high = amount
        else:
            low = amount
    return _mix(foreground, endpoint, high)


def _theme_for(
    palette: list[PaletteColor], mode: str
) -> tuple[dict[str, str], dict[str, float]]:
    dominant = palette[0].rgb
    if mode == "light":
        background = _mix(dominant, _WHITE, 0.94)
        surface = _mix(dominant, _WHITE, 0.975)
        text_seed = _mix(background, _BLACK, 0.84)
    else:
        background = _mix(dominant, _BLACK, 0.88)
        surface = _mix(dominant, _BLACK, 0.78)
        text_seed = _mix(background, _WHITE, 0.88)

    text = _ensure_contrast(text_seed, background, 4.5)
    muted = _ensure_contrast(_mix(text, background, 0.34), background, 4.5)
    surface_text = _ensure_contrast(text, surface, 4.5)

    accent_seed = max(
        (color.rgb for color in palette),
        key=lambda rgb: (
            max(rgb) - min(rgb),
            contrast_ratio(rgb, background),
        ),
    )
    accent = _ensure_contrast(accent_seed, background, 3.0)
    on_accent_seed = max(
        (_BLACK, _WHITE), key=lambda color: contrast_ratio(color, accent)
    )
    on_accent = _ensure_contrast(on_accent_seed, accent, 4.5)
    on_surface = _ensure_contrast(surface_text, surface, 4.5)
    border = _mix(background, text, 0.18)
    tokens = {
        "background": rgb_to_hex(background),
        "text": rgb_to_hex(text),
        "muted": rgb_to_hex(muted),
        "surface": rgb_to_hex(surface),
        "on_surface": rgb_to_hex(on_surface),
        "accent": rgb_to_hex(accent),
        "on_accent": rgb_to_hex(on_accent),
        "border": rgb_to_hex(border),
    }
    ratios = {
        "text_background": contrast_ratio(text, background),
        "muted_background": contrast_ratio(muted, background),
        "text_surface": contrast_ratio(surface_text, surface),
        "on_accent_accent": contrast_ratio(on_accent, accent),
        "minimum_text": min(
            contrast_ratio(text, background),
            contrast_ratio(muted, background),
            contrast_ratio(surface_text, surface),
            contrast_ratio(on_accent, accent),
        ),
    }
    return tokens, ratios


def build_themes(
    palette: list[PaletteColor],
) -> tuple[dict[str, dict[str, str]], dict[str, dict[str, float]]]:
    themes: dict[str, dict[str, str]] = {}
    contrast: dict[str, dict[str, float]] = {}
    for mode in ("light", "dark"):
        themes[mode], contrast[mode] = _theme_for(palette, mode)
    return themes, contrast


def _decode_pixels(image_bytes: bytes) -> np.ndarray:
    if not image_bytes:
        raise PaletteInputError("The image file is empty.")
    if len(image_bytes) > MAX_UPLOAD_BYTES:
        raise PaletteInputError("Choose an image under 10 MB.")

    try:
        with Image.open(BytesIO(image_bytes)) as opened:
            if opened.format not in SUPPORTED_FORMATS:
                raise PaletteInputError("Use a JPEG, PNG, or WebP image.")
            if opened.width * opened.height > MAX_SOURCE_PIXELS:
                raise PaletteInputError("Choose an image under 48 megapixels.")
            image = ImageOps.exif_transpose(opened)
            image.thumbnail(
                (MAX_SAMPLE_SIDE, MAX_SAMPLE_SIDE),
                Image.Resampling.LANCZOS,
            )
            rgba = np.asarray(image.convert("RGBA"), dtype=np.uint8)
    except PaletteInputError:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise PaletteInputError(
            "Could not read this image. Upload a valid JPEG, PNG, or WebP file."
        ) from exc

    visible = rgba[:, :, 3] > ALPHA_THRESHOLD
    pixels = rgba[:, :, :3][visible]
    if pixels.size == 0:
        raise PaletteInputError(
            "This image has no visible pixels. Try an image with visible color."
        )
    return pixels.astype(np.uint8, copy=False)


def _percentages(counts: list[int], total: int) -> list[float]:
    basis_points = [count * 10_000 // total for count in counts]
    remainders = [count * 10_000 % total for count in counts]
    remaining = 10_000 - sum(basis_points)
    for index in sorted(range(len(counts)), key=lambda item: (-remainders[item], item))[
        :remaining
    ]:
        basis_points[index] += 1
    return [points / 100 for points in basis_points]


def _inertia(
    pixels: np.ndarray, labels: np.ndarray, centers: np.ndarray
) -> float:
    differences = pixels.astype(np.float64) - centers[labels].astype(np.float64)
    squared_distances = np.sum(differences * differences, axis=1, dtype=np.float64)
    return float(np.sum(squared_distances, dtype=np.float64))


def analyze_image(
    image_bytes: bytes,
    requested_count: int,
    source: dict[str, str],
) -> PaletteResult:
    started = perf_counter()
    if (
        isinstance(requested_count, bool)
        or not isinstance(requested_count, int)
        or not 3 <= requested_count <= 8
    ):
        raise PaletteInputError("Choose a palette size from 3 to 8 colors.")

    pixels = _decode_pixels(image_bytes)
    unique_count = len(np.unique(pixels, axis=0))
    effective_count = min(requested_count, unique_count)
    matrix = pixels.astype(np.float32)
    model = KMeans(
        n_clusters=effective_count,
        random_state=RANDOM_STATE,
        n_init=10,
        max_iter=100,
        algorithm="lloyd",
    )
    with threadpool_limits(limits=1):
        labels = model.fit_predict(matrix)
    centers = np.rint(model.cluster_centers_).clip(0, 255).astype(np.uint8)
    counts = np.bincount(labels, minlength=effective_count)

    grouped: Counter[str] = Counter()
    rgb_by_hex: dict[str, tuple[int, int, int]] = {}
    for center, count in zip(centers, counts):
        if count:
            rgb = tuple(int(channel) for channel in center)
            value = rgb_to_hex(rgb)
            grouped[value] += int(count)
            rgb_by_hex[value] = rgb

    ordered = sorted(grouped.items(), key=lambda item: (-item[1], item[0]))
    palette: list[PaletteColor] = []
    percentages = _percentages([count for _, count in ordered], len(pixels))
    for (value, count), percentage in zip(ordered, percentages):
        palette.append(
            PaletteColor(
                hex=value,
                rgb=rgb_by_hex[value],
                count=count,
                percentage=round(percentage, 2),
            )
        )

    themes, contrast = build_themes(palette)
    reconstructed = centers[labels].astype(np.float32)
    reconstruction_rmse = float(
        np.sqrt(np.mean((matrix - reconstructed) ** 2))
    )
    elapsed_ms = (perf_counter() - started) * 1000
    return PaletteResult(
        source=source,
        requested_count=requested_count,
        effective_count=len(palette),
        sampled_pixels=int(len(pixels)),
        palette=palette,
        themes=themes,
        contrast=contrast,
        metrics={
            "inertia": round(_inertia(matrix, labels, model.cluster_centers_), 1),
            "reconstruction_rmse": round(reconstruction_rmse, 4),
            "processing_ms": round(elapsed_ms, 2),
        },
    )


def safe_display_name(filename: str) -> str:
    return PurePath(filename.replace("\\", "/")).name[:120] or "Uploaded image"

"""SCUM map coordinate calibration, sector calculation, and Warzone PNG renderer."""

from __future__ import annotations

import io
import math
import os
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

MAP_WIDTH = 1080.0
MAP_HEIGHT = 1080.0

# 16 calibrated intersections from Frontend/src/utils/mapCalibration.ts
ALL_INTERSECTIONS: List[Dict[str, float]] = [
    # Row D-C (Y = 216px)
    {"gameX": 314400.000, "gameY": 314399.938, "pixelX": 216.0, "pixelY": 216.0},
    {"gameX": 9620.312, "gameY": 314373.688, "pixelX": 432.0, "pixelY": 216.0},
    {"gameX": -295196.812, "gameY": 314368.094, "pixelX": 648.0, "pixelY": 216.0},
    {"gameX": -599999.062, "gameY": 314380.656, "pixelX": 864.0, "pixelY": 216.0},
    # Row C-B (Y = 432px)
    {"gameX": 314400.000, "gameY": 9599.969, "pixelX": 216.0, "pixelY": 432.0},
    {"gameX": 9599.000, "gameY": 9587.815, "pixelX": 432.0, "pixelY": 432.0},
    {"gameX": -295200.000, "gameY": 9599.965, "pixelX": 648.0, "pixelY": 432.0},
    {"gameX": -600005.250, "gameY": 9593.698, "pixelX": 864.0, "pixelY": 432.0},
    # Row B-A (Y = 648px)
    {"gameX": 314401.500, "gameY": -295219.562, "pixelX": 216.0, "pixelY": 648.0},
    {"gameX": 9593.594, "gameY": -295233.000, "pixelX": 432.0, "pixelY": 648.0},
    {"gameX": -295192.781, "gameY": -295188.625, "pixelX": 648.0, "pixelY": 648.0},
    {"gameX": -600001.312, "gameY": -295201.375, "pixelX": 864.0, "pixelY": 648.0},
    # Row A-Z (Y = 864px)
    {"gameX": 314400.000, "gameY": -599981.438, "pixelX": 216.0, "pixelY": 864.0},
    {"gameX": 9600.000, "gameY": -600000.000, "pixelX": 432.0, "pixelY": 864.0},
    {"gameX": -295205.219, "gameY": -599993.750, "pixelX": 648.0, "pixelY": 864.0},
    {"gameX": -600000.000, "gameY": -600000.000, "pixelX": 864.0, "pixelY": 864.0},
]

_SECTOR_ROW_LETTERS = ("D", "C", "B", "A", "Z")


def _solve_3x3(A: List[List[float]], b: List[float]) -> Tuple[float, float, float]:
    """Solve a 3x3 linear system using partial pivoting Gaussian elimination."""
    M = [
        [float(A[0][0]), float(A[0][1]), float(A[0][2]), float(b[0])],
        [float(A[1][0]), float(A[1][1]), float(A[1][2]), float(b[1])],
        [float(A[2][0]), float(A[2][1]), float(A[2][2]), float(b[2])],
    ]

    for i in range(3):
        max_row = i
        for r in range(i + 1, 3):
            if abs(M[r][i]) > abs(M[max_row][i]):
                max_row = r
        if max_row != i:
            M[i], M[max_row] = M[max_row], M[i]

        pivot = M[i][i]
        if abs(pivot) < 1e-12:
            return 0.0, 0.0, 0.0

        for c in range(i, 4):
            M[i][c] /= pivot

        for r in range(3):
            if r == i:
                continue
            factor = M[r][i]
            for c in range(i, 4):
                M[r][c] -= factor * M[i][c]

    return M[0][3], M[1][3], M[2][3]


def _compute_affine_transform() -> Tuple[float, float, float, float, float, float]:
    """Compute 2D least-squares affine fit matching Frontend mapCalibration.ts."""
    s_xx = s_xy = s_x1 = s_yy = s_y1 = s_11 = 0.0
    s_x_px = s_y_px = s_1_px = 0.0
    s_x_py = s_y_py = s_1_py = 0.0

    for pt in ALL_INTERSECTIONS:
        x = pt["gameX"]
        y = pt["gameY"]
        pixel_x_calc = MAP_WIDTH - pt["pixelX"]
        pixel_y_calc = pt["pixelY"]

        s_xx += x * x
        s_xy += x * y
        s_x1 += x
        s_yy += y * y
        s_y1 += y
        s_11 += 1.0

        s_x_px += x * pixel_x_calc
        s_y_px += y * pixel_x_calc
        s_1_px += pixel_x_calc

        s_x_py += x * pixel_y_calc
        s_y_py += y * pixel_y_calc
        s_1_py += pixel_y_calc

    A = [
        [s_xx, s_xy, s_x1],
        [s_xy, s_yy, s_y1],
        [s_x1, s_y1, s_11],
    ]
    ax, bx, cx = _solve_3x3(A, [s_x_px, s_y_px, s_1_px])
    ay, by, cy = _solve_3x3(A, [s_x_py, s_y_py, s_1_py])
    return ax, bx, cx, ay, by, cy


_AFFINE = _compute_affine_transform()


def parse_raw_coordinates(coord_str: Optional[str]) -> Optional[Tuple[float, float, float]]:
    """Parse SCUM coordinate strings like `{X=... Y=... Z=...|P=...}` or space-separated XYZ."""
    if not coord_str:
        return None
    text = str(coord_str).strip()
    if not text:
        return None

    m = re.search(r"X=([\d.\-]+)[,\s]+Y=([\d.\-]+)[,\s]+Z=([\d.\-]+)", text, re.IGNORECASE)
    if m:
        try:
            return float(m.group(1)), float(m.group(2)), float(m.group(3))
        except ValueError:
            pass

    cleaned = text.replace(",", " ").replace("{", " ").replace("}", " ").replace("|", " ")
    parts: List[float] = []
    for token in cleaned.split():
        if "=" in token:
            token = token.split("=", 1)[1]
        clean_num = re.sub(r"[^\d.\-]", "", token)
        if clean_num:
            try:
                parts.append(float(clean_num))
            except ValueError:
                pass
    if len(parts) >= 3:
        return parts[0], parts[1], parts[2]
    return None


def game_to_pixel(game_x: float, game_y: float) -> Tuple[float, float]:
    """Convert SCUM world (X, Y) coordinates into calibrated (px, py) on 1080x1080 map."""
    ax, bx, cx, ay, by, cy = _AFFINE
    calculated_x = ax * float(game_x) + bx * float(game_y) + cx
    calculated_y = ay * float(game_x) + by * float(game_y) + cy

    pixel_x = MAP_WIDTH - calculated_x
    pixel_y = calculated_y

    clamped_x = max(0.0, min(MAP_WIDTH, pixel_x))
    clamped_y = max(0.0, min(MAP_HEIGHT, pixel_y))
    return clamped_x, clamped_y


def pixel_to_sector(pixel_x: float, pixel_y: float) -> str:
    """Convert 1080x1080 pixel coordinates to SCUM 5x5 sector name (e.g., B2, D4, Z0)."""
    quad_size = MAP_WIDTH / 5.0
    col_idx = max(0, min(4, int(math.floor(float(pixel_x) / quad_size))))
    row_idx = max(0, min(4, int(math.floor(float(pixel_y) / quad_size))))
    letter = _SECTOR_ROW_LETTERS[row_idx]
    number = 4 - col_idx
    return f"{letter}{number}"


def calculate_sector(game_x: float, game_y: float) -> str:
    """Compute the SCUM 5x5 sector (D4..Z0) for a single world coordinate."""
    px, py = game_to_pixel(game_x, game_y)
    return pixel_to_sector(px, py)


def calculate_rect_sectors(top_x: float, top_y: float, bottom_x: float, bottom_y: float) -> str:
    """Compute deduplicated sector label for a rectangular Warzone area."""
    min_x, max_x = min(float(top_x), float(bottom_x)), max(float(top_x), float(bottom_x))
    min_y, max_y = min(float(top_y), float(bottom_y)), max(float(top_y), float(bottom_y))

    center_sector = calculate_sector((min_x + max_x) / 2.0, (min_y + max_y) / 2.0)
    corner_sectors: List[str] = [center_sector]
    for cx, cy in ((min_x, max_y), (max_x, max_y), (min_x, min_y), (max_x, min_y)):
        sec = calculate_sector(cx, cy)
        if sec not in corner_sectors:
            corner_sectors.append(sec)

    if len(corner_sectors) == 1:
        return center_sector
    return " / ".join(corner_sectors)


def _resolve_map_image_path() -> Optional[Path]:
    """Locate bundled Map.webp (or fallback Map.png) in dev or PyInstaller builds."""
    candidates: List[Path] = []
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        candidates.extend([
            exe_dir / "data" / "imagens" / "map" / "Map.webp",
            exe_dir / "_internal" / "data" / "imagens" / "map" / "Map.webp",
            exe_dir / "data" / "imagens" / "map" / "Map.png",
        ])

    backend_root = Path(__file__).resolve().parent.parent
    repo_root = backend_root.parent
    candidates.extend([
        Path("data") / "imagens" / "map" / "Map.webp",
        backend_root / "data" / "imagens" / "map" / "Map.webp",
        repo_root / "Frontend" / "src" / "assets" / "maps" / "Map.webp",
        Path("data") / "imagens" / "map" / "Map.png",
        backend_root / "data" / "imagens" / "map" / "Map.png",
        repo_root / "Frontend" / "src" / "assets" / "maps" / "Map.png",
    ])

    for path in candidates:
        try:
            if path.exists() and path.is_file():
                return path
        except OSError:
            continue
    return None


def _load_font(size: int) -> ImageFont.ImageFont:
    """Load a crisp TrueType font on Windows/Linux with safe PIL default fallback."""
    font_candidates = [
        "arialbd.ttf",
        "arial.ttf",
        "segoeuib.ttf",
        "segoeui.ttf",
        os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts", "arialbd.ttf"),
        os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts", "arial.ttf"),
        "DejaVuSans-Bold.ttf",
    ]
    for fp in font_candidates:
        try:
            return ImageFont.truetype(fp, size=size)
        except Exception:
            continue
    return ImageFont.load_default()


def render_warzone_map_png(
    area_name: str,
    sector_label: str,
    top_x: float,
    top_y: float,
    bottom_x: float,
    bottom_y: float,
    status: str = "active",
) -> Optional[bytes]:
    """Render the SCUM map PNG highlighting the rectangular Warzone area."""
    map_path = _resolve_map_image_path()
    if map_path is None:
        return None

    try:
        with Image.open(map_path) as src_img:
            base = src_img.convert("RGBA")
    except Exception:
        return None

    w, h = base.size
    if w <= 0 or h <= 0:
        return None

    scale_x = float(w) / MAP_WIDTH
    scale_y = float(h) / MAP_HEIGHT

    min_x, max_x = min(float(top_x), float(bottom_x)), max(float(top_x), float(bottom_x))
    min_y, max_y = min(float(top_y), float(bottom_y)), max(float(top_y), float(bottom_y))

    corners_px = [
        game_to_pixel(min_x, max_y),
        game_to_pixel(max_x, max_y),
        game_to_pixel(min_x, min_y),
        game_to_pixel(max_x, min_y),
    ]
    xs = [pt[0] * scale_x for pt in corners_px]
    ys = [pt[1] * scale_y for pt in corners_px]

    left = min(xs)
    right = max(xs)
    top = min(ys)
    bottom = max(ys)

    # Ensure at least a 20x20 px visible box for very tight arenas
    if (right - left) < 20.0:
        cx = (left + right) / 2.0
        left = max(4.0, cx - 10.0)
        right = min(w - 4.0, cx + 10.0)
    if (bottom - top) < 20.0:
        cy = (top + bottom) / 2.0
        top = max(4.0, cy - 10.0)
        bottom = min(h - 4.0, cy + 10.0)

    is_active = str(status or "active").lower() == "active"
    fill_rgba = (239, 68, 68, 75) if is_active else (100, 116, 139, 80)
    border_rgba = (239, 68, 68, 255) if is_active else (148, 163, 184, 240)
    accent_rgba = (254, 202, 202, 255) if is_active else (226, 232, 240, 230)

    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Zone rectangle fill + double border
    draw.rectangle([left, top, right, bottom], fill=fill_rgba, outline=border_rgba, width=3)

    # Subtle corner ticks
    tick = max(6.0, min(14.0, (right - left) * 0.25, (bottom - top) * 0.25))
    for cx_pt, cy_pt, dx, dy in (
        (left, top, tick, tick),
        (right, top, -tick, tick),
        (left, bottom, tick, -tick),
        (right, bottom, -tick, -tick),
    ):
        draw.line([(cx_pt, cy_pt), (cx_pt + dx, cy_pt)], fill=accent_rgba, width=2)
        draw.line([(cx_pt, cy_pt), (cx_pt, cy_pt + dy)], fill=accent_rgba, width=2)

    # Center crosshair
    center_x = (left + right) / 2.0
    center_y = (top + bottom) / 2.0
    cross = 7.0
    draw.line([(center_x - cross, center_y), (center_x + cross, center_y)], fill=accent_rgba, width=2)
    draw.line([(center_x, center_y - cross), (center_x, center_y + cross)], fill=accent_rgba, width=2)
    draw.ellipse([center_x - 3, center_y - 3, center_x + 3, center_y + 3], fill=border_rgba, outline=(255, 255, 255, 255))

    # Top header pill
    safe_area = str(area_name or "Warzone").strip() or "Warzone"
    safe_sector = str(sector_label or "-").strip() or "-"
    prefix = "WARZONE" if is_active else "WARZONE ENDED"
    header_text = f"{prefix}: {safe_area} ({safe_sector})"

    font = _load_font(max(16, int(w * 0.022)))
    try:
        bbox = draw.textbbox((0, 0), header_text, font=font)
        text_w = bbox[2] - bbox[0]
        text_h = bbox[3] - bbox[1]
    except Exception:
        text_w = len(header_text) * 9
        text_h = 18

    pad_x = 14
    pad_y = 8
    pill_w = min(w - 24, text_w + pad_x * 2)
    pill_h = text_h + pad_y * 2
    pill_left = max(12.0, (w - pill_w) / 2.0)
    pill_top = 12.0

    draw.rounded_rectangle(
        [pill_left, pill_top, pill_left + pill_w, pill_top + pill_h],
        radius=10,
        fill=(11, 14, 19, 215),
        outline=border_rgba,
        width=2,
    )
    draw.text(
        (pill_left + (pill_w - text_w) / 2.0, pill_top + pad_y - 1),
        header_text,
        fill=(255, 255, 255, 255),
        font=font,
    )

    composed = Image.alpha_composite(base, overlay)

    # Resize cleanly to max 760x760 preserving aspect ratio
    max_dim = 760
    if w > max_dim or h > max_dim:
        composed.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)

    out_buf = io.BytesIO()
    composed.convert("RGB").save(out_buf, format="PNG", optimize=True)
    return out_buf.getvalue()

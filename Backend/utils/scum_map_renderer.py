"""SCUM map coordinate calibration, sector calculation, and Warzone PNG renderer."""

from __future__ import annotations

import io
import math
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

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
    drop_points: Optional[List[Dict[str, Any]]] = None,
    zoom_to_arena: bool = True,
) -> Optional[bytes]:
    """Render a SCUM map PNG highlighting the Warzone area and optional loot drop points."""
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

    drop_points_px: List[Tuple[float, float]] = []
    for dp in drop_points or []:
        if not isinstance(dp, dict):
            continue
        try:
            dx = float(dp["x"])
            dy = float(dp["y"])
        except (KeyError, TypeError, ValueError):
            continue
        drop_points_px.append(game_to_pixel(dx, dy))

    all_pts = corners_px + drop_points_px
    min_px_x = min(pt[0] for pt in all_pts)
    max_px_x = max(pt[0] for pt in all_pts)
    min_px_y = min(pt[1] for pt in all_pts)
    max_px_y = max(pt[1] for pt in all_pts)

    if zoom_to_arena:
        raw_span = max(max_px_x - min_px_x, max_px_y - min_px_y)
        span = min(MAP_WIDTH, max(180.0, raw_span * 1.9 + 40.0))
        view_cx = (min_px_x + max_px_x) / 2.0
        view_cy = (min_px_y + max_px_y) / 2.0
        vx = max(0.0, min(MAP_WIDTH - span, view_cx - span / 2.0))
        vy = max(0.0, min(MAP_HEIGHT - span, view_cy - span / 2.0))

        crop_left = max(0, min(w - 1, int(round(vx * scale_x))))
        crop_top = max(0, min(h - 1, int(round(vy * scale_y))))
        crop_right = max(crop_left + 1, min(w, int(round((vx + span) * scale_x))))
        crop_bottom = max(crop_top + 1, min(h, int(round((vy + span) * scale_y))))
        base = base.crop((crop_left, crop_top, crop_right, crop_bottom))
        vx_actual = float(crop_left) / scale_x
        vy_actual = float(crop_top) / scale_y
        span_x_actual = max(1e-6, float(crop_right - crop_left) / scale_x)
        span_y_actual = max(1e-6, float(crop_bottom - crop_top) / scale_y)
        out_w, out_h = 760, 760
        base = base.resize((out_w, out_h), Image.Resampling.LANCZOS)
    else:
        vx_actual = 0.0
        vy_actual = 0.0
        span_x_actual = MAP_WIDTH
        span_y_actual = MAP_HEIGHT
        max_dim = 760
        if w > max_dim or h > max_dim:
            base.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        out_w, out_h = base.size

    def _to_canvas(px_x: float, px_y: float) -> Tuple[float, float]:
        return (
            ((px_x - vx_actual) / span_x_actual) * out_w,
            ((px_y - vy_actual) / span_y_actual) * out_h,
        )

    canvas_corners = [_to_canvas(px_x, px_y) for px_x, px_y in corners_px]
    left = min(pt[0] for pt in canvas_corners)
    right = max(pt[0] for pt in canvas_corners)
    top = min(pt[1] for pt in canvas_corners)
    bottom = max(pt[1] for pt in canvas_corners)

    # Ensure at least a 20x20 px visible box for very tight arenas
    if (right - left) < 20.0:
        cx = (left + right) / 2.0
        left = max(4.0, cx - 10.0)
        right = min(out_w - 4.0, cx + 10.0)
    if (bottom - top) < 20.0:
        cy = (top + bottom) / 2.0
        top = max(4.0, cy - 10.0)
        bottom = min(out_h - 4.0, cy + 10.0)

    is_active = str(status or "active").lower() == "active"
    fill_rgba = (239, 68, 68, 70) if is_active else (100, 116, 139, 80)
    border_rgba = (239, 68, 68, 255) if is_active else (148, 163, 184, 240)
    accent_rgba = (254, 202, 202, 255) if is_active else (226, 232, 240, 230)

    overlay = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Zone rectangle fill + border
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

    # Possible loot drop locations only (no names, no coordinates, no taxi points)
    for dx_px, dy_px in drop_points_px:
        mx, my = _to_canvas(dx_px, dy_px)
        draw.ellipse([mx - 12, my - 12, mx + 12, my + 12], fill=(245, 158, 11, 55))
        draw.ellipse([mx - 8, my - 8, mx + 8, my + 8], fill=(15, 23, 42, 235))
        draw.ellipse([mx - 6, my - 6, mx + 6, my + 6], fill=(245, 158, 11, 255))
        draw.ellipse([mx - 2.2, my - 2.2, mx + 2.2, my + 2.2], fill=(255, 255, 255, 255))

    # Top header pill
    safe_area = str(area_name or "Warzone").strip() or "Warzone"
    safe_sector = str(sector_label or "-").strip() or "-"
    prefix = "WARZONE" if is_active else "WARZONE ENDED"
    header_text = f"{prefix}: {safe_area} ({safe_sector})"

    font = _load_font(max(16, int(out_w * 0.022)))
    try:
        bbox = draw.textbbox((0, 0), header_text, font=font)
        text_w = bbox[2] - bbox[0]
        text_h = bbox[3] - bbox[1]
    except Exception:
        text_w = len(header_text) * 9
        text_h = 18

    pad_x = 14
    pad_y = 8
    pill_w = min(out_w - 24, text_w + pad_x * 2)
    pill_h = text_h + pad_y * 2
    pill_left = max(12.0, (out_w - pill_w) / 2.0)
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

    # Bottom-left legend pill (Warzone area + Loot Drops when present)
    legend_font = _load_font(max(13, int(out_w * 0.017)))
    legend_items: List[Tuple[str, Tuple[int, int, int, int], str]] = [
        ("rect", border_rgba, "Warzone"),
    ]
    if drop_points_px:
        legend_items.append(("dot", (245, 158, 11, 255), f"Loot Drops ({len(drop_points_px)})"))

    legend_gap = 14
    swatch_size = 10
    swatch_text_gap = 6
    legend_pad_x = 11
    legend_pad_y = 7
    item_widths: List[float] = []
    max_item_h = 14
    for _, _, label in legend_items:
        try:
            lb = draw.textbbox((0, 0), label, font=legend_font)
            lw = lb[2] - lb[0]
            lh = lb[3] - lb[1]
        except Exception:
            lw = len(label) * 7
            lh = 14
        item_widths.append(swatch_size + swatch_text_gap + lw)
        if lh > max_item_h:
            max_item_h = lh

    legend_w = legend_pad_x * 2 + sum(item_widths) + legend_gap * (len(legend_items) - 1)
    legend_h = max(28, max_item_h + legend_pad_y * 2)
    legend_left = 12.0
    legend_top = float(out_h) - legend_h - 12.0

    draw.rounded_rectangle(
        [legend_left, legend_top, legend_left + legend_w, legend_top + legend_h],
        radius=8,
        fill=(11, 14, 19, 215),
        outline=(51, 65, 85, 220),
        width=1,
    )

    cursor_x = legend_left + legend_pad_x
    center_row_y = legend_top + legend_h / 2.0
    for idx, (kind, color, label) in enumerate(legend_items):
        if kind == "rect":
            draw.rectangle(
                [cursor_x, center_row_y - 5, cursor_x + swatch_size, center_row_y + 5],
                fill=(color[0], color[1], color[2], 90),
                outline=color,
                width=2,
            )
        else:
            draw.ellipse(
                [cursor_x + 1, center_row_y - 4, cursor_x + swatch_size - 1, center_row_y + 4],
                fill=color,
                outline=(255, 255, 255, 230),
                width=1,
            )
        draw.text(
            (cursor_x + swatch_size + swatch_text_gap, center_row_y - max_item_h / 2.0 - 1),
            label,
            fill=(241, 245, 249, 255),
            font=legend_font,
        )
        cursor_x += item_widths[idx] + legend_gap

    composed = Image.alpha_composite(base, overlay)

    out_buf = io.BytesIO()
    composed.convert("RGB").save(out_buf, format="PNG", optimize=True)
    return out_buf.getvalue()

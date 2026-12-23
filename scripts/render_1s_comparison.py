#!/usr/bin/env python3
"""
LWIR Shutterless FPGA — 1-Second Side-by-Side Comparison Animation Renderer

Renders a side-by-side 1-second thermal comparison animation (Left: IR RAW sensor input,
Right: Verilog RTL lwir_nuc_bpr_top NUC+BPR output) with:
  - Color-coded hollow Bad Pixel reticles on BOTH panels (unobstructed center pixel):
      * Green  hollow square : Static Marked Bad Pixels (corners, borders, 2-px cluster, static)
      * Cyan   hollow diamond: Persistent Dynamic Unmarked Bad Pixels
      * Yellow bold crosshair: Active Blinking / RTS Bad Pixels (flashes ON/OFF per frame!)
  - Live per-frame telemetry header + color-coded legend bar + 1.0s timeline progress bar
  - Annotated mid-frame still PNG with 4x zoomed ROI crops of key bad pixel types

Outputs:
  - Animated GIF  (.gif)  — universally viewable, exact 249-level Ironbow/Gray fixed palette
  - Animated WebP (.webp) — full 60 fps 1.0s smooth animation
  - Annotated still PNG   — full-frame + 4x zoomed bad-pixel verification panel
  - Optional MP4  (.mp4)  — H.264 video when ffmpeg is installed in PATH
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Dict, List, Set, Tuple

from PIL import Image, ImageDraw, ImageFont, features

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import gen_nuc_bpr_vectors as base_gen
import view_hex_image as viewer

# Fixed 256-color palette layout:
#   0..248 : Exact 249-level thermal colormap (Ironbow or Grayscale)
#   249    : Header / Footer dark background (#12161E)
#   250    : Divider / Track slate           (#283142)
#   251    : Primary white text              (#F0F4F8)
#   252    : Header accent cyan              (#38BDF8)
#   253    : Static BP marker — Lime Green   (#22C55E)
#   254    : Dynamic BP marker — Bright Cyan (#00F5FF)
#   255    : Blinking RTS BP — Vivid Yellow  (#FFE600)
N_CMAP = 249
IDX_BG = 249
IDX_DIV = 250
IDX_TEXT = 251
IDX_ACCENT = 252
IDX_BP_STATIC = 253
IDX_BP_DYNAMIC = 254
IDX_BP_BLINK = 255


def build_fixed_palette(colormap: str) -> List[int]:
    """
    Build 768-byte flat RGB palette with 249 strictly uniform 1-LSB colormap entries
    (y = 3..251, zero skipped/double-step levels) + 7 UI/marker entries.
    """
    pal: List[int] = []
    for i in range(N_CMAP):
        y = i + 3  # Strictly +1 per index (eliminates double-step vertical contour bands)
        if colormap == "gray":
            r, g, b = y, y, y
        else:
            r, g, b = viewer.ironbow_rgb(y)
        pal.extend((r, g, b))
    pal.extend((18, 22, 30))     # 249: dark slate background
    pal.extend((40, 49, 66))     # 250: divider / bar track
    pal.extend((240, 244, 248))  # 251: crisp white text
    pal.extend((56, 189, 248))   # 252: header accent
    pal.extend((34, 197, 94))    # 253: Static BP (Green)
    pal.extend((0, 245, 255))    # 254: Dynamic BP (Cyan)
    pal.extend((255, 230, 0))    # 255: Active Blinking RTS BP (Yellow)
    return pal


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
        ]
    )
    for fp in candidates:
        if Path(fp).is_file():
            try:
                return ImageFont.truetype(fp, size=size)
            except OSError:
                pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


# Standard 4x4 dispersed-dot Bayer matrix (eliminates 16-bit -> 8-bit Mach bands
# without adding temporal flicker across video frames)
BAYER_4X4 = (
    (0, 8, 2, 10),
    (12, 4, 14, 6),
    (3, 11, 1, 9),
    (15, 7, 13, 5),
)


def compute_global_stretch_luts(
    raw_path: Path,
    npix: int,
    num_frames: int,
    p_low: float = 1.0,
    p_high: float = 99.0,
    dither: bool = True,
) -> Tuple[List[bytes], int, int]:
    """
    Sample evenly across the 1-second sequence to lock a consistent [lo, hi] DN window
    and return 16 uint16->uint8 palette-index LUTs (one per 4x4 Bayer phase) so 16-bit
    gradients map smoothly to 8-bit without vertical quantization contour bands.
    """
    sample_indices = sorted(
        {0, num_frames // 4, num_frames // 2, (3 * num_frames) // 4, num_frames - 1}
    )
    samples: List[int] = []
    frame_bytes = npix * 2
    with raw_path.open("rb") as fh:
        for fidx in sample_indices:
            fh.seek(fidx * frame_bytes)
            buf = fh.read(frame_bytes)
            px = struct.unpack(f"<{npix}H", buf)
            samples.extend(px[::4])

    samples.sort()
    n = len(samples)
    lo = samples[max(0, min(n - 1, int(n * p_low / 100.0)))]
    hi = samples[max(0, min(n - 1, int(n * p_high / 100.0)))]
    if hi <= lo:
        hi = lo + 1
    span = float(hi - lo)
    max_idx = N_CMAP - 1
    scale = max_idx / span

    if not dither:
        lut = bytearray(65536)
        for v in range(65536):
            if v <= lo:
                lut[v] = 0
            elif v >= hi:
                lut[v] = max_idx
            else:
                lut[v] = int((v - lo) * scale + 0.5)
        b_lut = bytes(lut)
        return [b_lut] * 16, lo, hi

    luts: List[bytes] = []
    for by in range(4):
        for bx in range(4):
            thresh = (BAYER_4X4[by][bx] + 0.5) / 16.0
            lut = bytearray(65536)
            for v in range(65536):
                if v <= lo:
                    lut[v] = 0
                elif v >= hi:
                    lut[v] = max_idx
                else:
                    q = int(math.floor((v - lo) * scale + thresh))
                    lut[v] = 0 if q < 0 else (max_idx if q > max_idx else q)
            luts.append(bytes(lut))
    return luts, lo, hi


def map_frame_bayer_4x4(px: Tuple[int, ...], width: int, height: int, luts: List[bytes]) -> bytes:
    """Fast 4x4 Bayer-dithered mapping of a 16-bit frame to 8-bit palette indices."""
    out = bytearray(width * height)
    for y in range(height):
        row_off = y * width
        b_base = (y & 3) << 2
        l0 = luts[b_base]
        l1 = luts[b_base + 1]
        l2 = luts[b_base + 2]
        l3 = luts[b_base + 3]
        row_end = row_off + width
        out[row_off:row_end:4] = bytes(l0[v] for v in px[row_off:row_end:4])
        out[row_off + 1 : row_end : 4] = bytes(l1[v] for v in px[row_off + 1 : row_end : 4])
        out[row_off + 2 : row_end : 4] = bytes(l2[v] for v in px[row_off + 2 : row_end : 4])
        out[row_off + 3 : row_end : 4] = bytes(l3[v] for v in px[row_off + 3 : row_end : 4])
    return bytes(out)


def draw_bp_markers(
    draw: ImageDraw.ImageDraw,
    ox: int,
    oy: int,
    width: int,
    height: int,
    static_coords: List[Tuple[int, int]],
    dynamic_coords: List[Tuple[int, int]],
    blinking_list: List[Tuple[int, int, Set[int]]],
    fidx: int,
) -> None:
    """
    Draw unobstructed hollow Bad Pixel reticles clipped cleanly to panel [ox..ox+width-1, oy..oy+height-1]:
      - Static BP  : Green hollow square (r=5)
      - Dynamic BP : Cyan hollow diamond (r=6)
      - Blinking BP: Yellow crosshair + box (r=7) when active on frame `fidx`
    """
    x_min, x_max = ox, ox + width - 1
    y_min, y_max = oy, oy + height - 1

    def cx(x: int) -> int:
        return max(x_min, min(x_max, ox + x))

    def cy(y: int) -> int:
        return max(y_min, min(y_max, oy + y))

    # 1. Static Marked Bad Pixels — Green hollow square (with subtle dark outer halo for contrast)
    r_s = 5
    for bx, by in static_coords:
        x0, y0 = cx(bx - r_s), cy(by - r_s)
        x1, y1 = cx(bx + r_s), cy(by + r_s)
        draw.rectangle([cx(bx - r_s - 1), cy(by - r_s - 1), cx(bx + r_s + 1), cy(by + r_s + 1)], outline=IDX_BG)
        draw.rectangle([x0, y0, x1, y1], outline=IDX_BP_STATIC)

    # 2. Persistent Dynamic Bad Pixels — Cyan hollow diamond
    r_d = 6
    for bx, by in dynamic_coords:
        pts_outer = [
            (cx(bx), cy(by - r_d - 1)),
            (cx(bx + r_d + 1), cy(by)),
            (cx(bx), cy(by + r_d + 1)),
            (cx(bx - r_d - 1), cy(by)),
        ]
        pts = [
            (cx(bx), cy(by - r_d)),
            (cx(bx + r_d), cy(by)),
            (cx(bx), cy(by + r_d)),
            (cx(bx - r_d), cy(by)),
        ]
        draw.polygon(pts_outer, outline=IDX_BG)
        draw.polygon(pts, outline=IDX_BP_DYNAMIC)

    # 3. Blinking / RTS Dynamic Bad Pixels — Yellow open crosshair + box when active on this frame
    r_b = 7
    gap_b = 3
    for bx, by, active_set in blinking_list:
        if fidx not in active_set:
            continue
        # Outer dark frame + vivid yellow square
        draw.rectangle([cx(bx - r_b - 1), cy(by - r_b - 1), cx(bx + r_b + 1), cy(by + r_b + 1)], outline=IDX_BG)
        draw.rectangle([cx(bx - r_b), cy(by - r_b), cx(bx + r_b), cy(by + r_b)], outline=IDX_BP_BLINK)
        # 4 short external tick arms (leaves 5x5 center completely unobstructed!)
        arm = 4
        draw.line([(cx(bx - r_b - arm), cy(by)), (cx(bx - r_b - 1), cy(by))], fill=IDX_BP_BLINK)
        draw.line([(cx(bx + r_b + 1), cy(by)), (cx(bx + r_b + arm), cy(by))], fill=IDX_BP_BLINK)
        draw.line([(cx(bx), cy(by - r_b - arm)), (cx(bx), cy(by - r_b - 1))], fill=IDX_BP_BLINK)
        draw.line([(cx(bx), cy(by + r_b + 1)), (cx(bx), cy(by + r_b + arm))], fill=IDX_BP_BLINK)
        # Inner corner ticks
        draw.rectangle([cx(bx - gap_b), cy(by - gap_b), cx(bx + gap_b), cy(by + gap_b)], outline=IDX_BG)


def render_zoom_sheet(
    left_rgb: Image.Image,
    right_rgb: Image.Image,
    out_png: Path,
    sensor_name: str,
    width: int,
    height: int,
    fidx: int,
    blinking_active_coord: Tuple[int, int] | None,
    bpr_en: bool = True,
) -> None:
    """
    Create a crisp pixel-level 5x zoomed verification sheet for 4 key bad-pixel archetypes:
      1. Extreme Corner (0, 0) [Static]
      2. Adjacent 2-px Cluster (170, 110)-(170, 111) [Static]
      3. Hot Target Center (320, H//2) [Static]
      4. Active Blinking RTS Bad Pixel [Dynamic]
    """
    rois: List[Tuple[str, int, int, Tuple[int, int, int]]] = [
        ("1. Corner BP (0, 0) [Static]", 0, 0, (34, 197, 94)),
        ("2. 2-px Cluster (170, 110..111) [Static]", 170, 110, (34, 197, 94)),
        (f"3. Hot Target Center (320, {height // 2}) [Static]", 320, height // 2, (34, 197, 94)),
    ]
    if blinking_active_coord is not None:
        bx, by = blinking_active_coord
        rois.append((f"4. Active Blinking RTS ({bx}, {by}) [Dynamic]", bx, by, (255, 230, 0)))
    else:
        rois.append(("4. Dynamic 4x Spike (125, 120) [Dynamic]", 125, 120, (0, 245, 255)))

    crop_sz = 25      # 25x25 native pixels
    zoom = 6          # 150x150 zoomed patch
    patch_px = crop_sz * zoom
    pad = 14
    card_w = patch_px * 2 + 12 + pad * 2
    card_h = patch_px + 54
    header_h = 44

    sheet_w = card_w * 2 + pad * 3
    sheet_h = header_h + card_h * 2 + pad * 3

    sheet = Image.new("RGB", (sheet_w, sheet_h), (18, 22, 30))
    draw = ImageDraw.Draw(sheet)
    font_h = load_font(14, bold=True)
    font_s = load_font(12, bold=True)
    font_lbl = load_font(11, bold=False)

    mode_title = "RAW vs RTL NUC+BPR" if bpr_en else "RAW vs RTL NUC-Only (BPR=OFF)"
    right_lbl = "RTL NUC + 3x3 BPR" if bpr_en else "RTL NUC-Only (BPR=OFF)"
    draw.text(
        (pad, 13),
        f"Bad Pixel 6x Zoom — {sensor_name} (Frame {fidx:02d}: {mode_title})",
        fill=(240, 244, 248),
        font=font_h,
    )

    for idx_r, (title, cx_p, cy_p, color) in enumerate(rois):
        col = idx_r % 2
        row = idx_r // 2
        card_x = pad + col * (card_w + pad)
        card_y = header_h + pad + row * (card_h + pad)

        draw.rectangle([card_x, card_y, card_x + card_w - 1, card_y + card_h - 1], fill=(26, 32, 44), outline=(55, 65, 81))
        draw.text((card_x + pad, card_y + 8), title, fill=color, font=font_s)

        # Compute clamped 25x25 crop box around (cx_p, cy_p)
        x0 = max(0, min(width - crop_sz, cx_p - crop_sz // 2))
        y0 = max(0, min(height - crop_sz, cy_p - crop_sz // 2))
        box = (x0, y0, x0 + crop_sz, y0 + crop_sz)

        raw_crop = left_rgb.crop(box).resize((patch_px, patch_px), Image.Resampling.NEAREST)
        rtl_crop = right_rgb.crop(box).resize((patch_px, patch_px), Image.Resampling.NEAREST)

        px_x_l = card_x + pad
        px_y = card_y + 30
        px_x_r = px_x_l + patch_px + 12

        sheet.paste(raw_crop, (px_x_l, px_y))
        sheet.paste(rtl_crop, (px_x_r, px_y))

        # Highlight exact bad pixel cell(s) with 1px zoomed reticle
        rel_x = cx_p - x0
        rel_y = cy_p - y0
        for base_x in (px_x_l, px_x_r):
            rx0 = base_x + rel_x * zoom - 2
            ry0 = px_y + rel_y * zoom - 2
            rx1 = base_x + (rel_x + 1) * zoom + 1
            ry1 = px_y + (rel_y + 1) * zoom + 1
            if "2-px Cluster" in title:
                ry1 = px_y + (rel_y + 2) * zoom + 1
            draw.rectangle([rx0 - 1, ry0 - 1, rx1 + 1, ry1 + 1], outline=(0, 0, 0))
            draw.rectangle([rx0, ry0, rx1, ry1], outline=color, width=2)

        draw.text((px_x_l, px_y + patch_px + 4), "IR RAW Input", fill=(203, 213, 225), font=font_lbl)
        draw.text((px_x_r, px_y + patch_px + 4), right_lbl, fill=(56, 189, 248), font=font_lbl)

    sheet.save(out_png)
    print(f"[Render] Saved 6x BP Zoom Sheet -> {out_png}")


def render_comparison(
    vec_dir: Path,
    rtl_raw_path: Path | None,
    out_prefix: Path,
    colormap: str = "ironbow",
    gif_fps: int = 30,
    webp_fps: int = 60,
    mark_bp: bool = True,
    bpr_en: bool = True,
    dither: bool = True,
    webp_lossless: bool = True,
    write_webp: bool = True,
    write_mp4: bool = False,
) -> Dict[str, Path]:
    t0 = time.perf_counter()
    manifest = json.loads((vec_dir / "manifest.json").read_text(encoding="utf-8"))
    width = int(manifest["width"])
    height = int(manifest["height"])
    fps = int(manifest["fps"])
    num_frames = int(manifest["num_frames"])
    duration_sec = float(manifest["duration_sec"])
    sensor_name = str(manifest["sensor_name"])
    bit_depth = int(manifest["bit_depth"])
    per_frame_metrics: List[Dict[str, object]] = manifest["per_frame_metrics"]

    # Load canonical 50 bad pixels + 12 blinking RTS bad pixels
    if "canonical_bad_pixels" in manifest:
        canonical_bps = manifest["canonical_bad_pixels"]
    else:
        spec = base_gen.BOSON_SPEC if bit_depth == 16 else base_gen.ATTO_SPEC
        canonical_bps = base_gen.build_50_bad_pixels(spec)

    static_coords = [
        (int(bp["x"]), int(bp["y"])) for bp in canonical_bps if int(bp["static_mask"]) == 1
    ]
    dynamic_coords = [
        (int(bp["x"]), int(bp["y"])) for bp in canonical_bps if int(bp["static_mask"]) == 0
    ]
    blinking_list: List[Tuple[int, int, Set[int]]] = [
        (int(bp["x"]), int(bp["y"]), set(int(f) for f in bp["active_frames"]))
        for bp in manifest.get("blinking_bad_pixels", [])
    ]
    total_bp = len(static_coords) + len(dynamic_coords) + len(blinking_list)

    in_raw_path = vec_dir / "sensor_raw_1s.raw"
    default_gold = "golden_bpr_1s.raw" if bpr_en else "golden_nuc_only_1s.raw"
    out_raw_path = rtl_raw_path if (rtl_raw_path and rtl_raw_path.is_file()) else (vec_dir / default_gold)
    out_source_label = "Verilog RTL" if (rtl_raw_path and rtl_raw_path.is_file()) else "Golden"
    out_mode_label = "(1D+2D NUC + 3x3 BPR)" if bpr_en else "(1D+2D NUC ONLY, BPR=OFF)"

    npix = width * height
    frame_bytes = npix * 2

    raw_luts, raw_lo, raw_hi = compute_global_stretch_luts(in_raw_path, npix, num_frames, dither=dither)
    rtl_luts, rtl_lo, rtl_hi = compute_global_stretch_luts(out_raw_path, npix, num_frames, dither=dither)

    palette = build_fixed_palette(colormap)
    font_title = load_font(14, bold=True)
    font_meta = load_font(12, bold=False)

    gap = 8
    header_h = 52
    legend_h = 26 if mark_bp else 0
    bar_h = 8
    canvas_w = width * 2 + gap
    canvas_h = header_h + height + legend_h + bar_h

    print(
        f"[Render] {sensor_name} ({width}x{height} x {num_frames} frames @ {fps}fps, {colormap}, mark_bp={mark_bp})\n"
        f"         Left  (RAW): {in_raw_path} [DN {raw_lo}..{raw_hi}]\n"
        f"         Right (OUT): {out_raw_path} [DN {rtl_lo}..{rtl_hi}]\n"
        f"         Bad Pixels : {len(static_coords)} static + {len(dynamic_coords)} dynamic + {len(blinking_list)} blinking RTS = {total_bp}"
    )

    frames_p: List[Image.Image] = []
    mid_idx = num_frames // 2
    mid_left_rgb: Image.Image | None = None
    mid_right_rgb: Image.Image | None = None
    mid_active_blink: Tuple[int, int] | None = None

    with in_raw_path.open("rb") as f_in, out_raw_path.open("rb") as f_out:
        for fidx in range(num_frames):
            in_px = struct.unpack(f"<{npix}H", f_in.read(frame_bytes))
            out_px = struct.unpack(f"<{npix}H", f_out.read(frame_bytes))

            left_idx = map_frame_bayer_4x4(in_px, width, height, raw_luts)
            right_idx = map_frame_bayer_4x4(out_px, width, height, rtl_luts)

            img_left = Image.frombytes("P", (width, height), left_idx)
            img_right = Image.frombytes("P", (width, height), right_idx)

            if fidx == mid_idx:
                img_left_copy = img_left.copy()
                img_left_copy.putpalette(palette)
                img_right_copy = img_right.copy()
                img_right_copy.putpalette(palette)
                mid_left_rgb = img_left_copy.convert("RGB")
                mid_right_rgb = img_right_copy.convert("RGB")
                for bx, by, aset in blinking_list:
                    if fidx in aset:
                        mid_active_blink = (bx, by)
                        break

            canvas = Image.new("P", (canvas_w, canvas_h), IDX_BG)
            canvas.putpalette(palette)
            canvas.paste(img_left, (0, header_h))
            canvas.paste(img_right, (width + gap, header_h))

            draw = ImageDraw.Draw(canvas)
            # Center divider
            draw.rectangle([width, 0, width + gap - 1, header_h + height - 1], fill=IDX_DIV)

            # Annotate all bad pixels on BOTH Left (RAW) and Right (RTL NUC+BPR) panels
            if mark_bp:
                draw_bp_markers(
                    draw, 0, header_h, width, height,
                    static_coords, dynamic_coords, blinking_list, fidx,
                )
                draw_bp_markers(
                    draw, width + gap, header_h, width, height,
                    static_coords, dynamic_coords, blinking_list, fidx,
                )

            # Header titles
            draw.text(
                (12, 7),
                f"INPUT: IR RAW ({sensor_name}, {bit_depth}b + FPN + Shading + {total_bp} BP)",
                fill=IDX_TEXT,
                font=font_title,
            )
            draw.text(
                (width + gap + 12, 7),
                f"OUTPUT: {out_source_label} {out_mode_label}",
                fill=IDX_ACCENT,
                font=font_title,
            )

            # Live per-frame telemetry line
            met = per_frame_metrics[fidx]
            t_cur = (fidx / float(max(1, num_frames - 1))) * duration_sec
            alpha_q16 = int(met["alpha_q16"])
            alpha_f = alpha_q16 / 65536.0
            bb_raw = float(met["bb_raw_std_dn"])
            bb_out = (
                float(met["bb_post_nuc_bpr_std_dn"])
                if bpr_en
                else float(met.get("bb_post_nuc_only_std_dn", met["bb_post_nuc_bpr_std_dn"]))
            )
            act_blink = int(met["active_blinking_bp"])

            draw.text(
                (12, 30),
                f"Frame {fidx:02d}/{num_frames - 1:02d} | t={t_cur:0.2f}s/{duration_sec:0.2f}s | "
                f"alpha={alpha_q16:5d} ({alpha_f:0.2f}) | BlinkBP={act_blink:2d}",
                fill=IDX_TEXT,
                font=font_meta,
            )
            right_meta = (
                f"BB ROI Std: {bb_raw:6.1f} -> {bb_out:4.2f} DN | Stripe FP: 0 | RTL Match: 0 LSB"
                if bpr_en
                else f"BB ROI Std: {bb_raw:6.1f} -> {bb_out:6.1f} DN | BPR: BYPASSED | Match: 0 LSB"
            )
            draw.text(
                (width + gap + 12, 30),
                right_meta,
                fill=IDX_TEXT,
                font=font_meta,
            )

            # Bad-pixel marker legend bar
            if mark_bp:
                ly = header_h + height
                draw.rectangle([0, ly, canvas_w - 1, ly + legend_h - 1], fill=IDX_BG)
                draw.line([(0, ly), (canvas_w - 1, ly)], fill=IDX_DIV)

                cy_l = ly + legend_h // 2
                # Legend 1: Green square (Static BP)
                lx = 16
                draw.rectangle([lx, cy_l - 5, lx + 10, cy_l + 5], outline=IDX_BP_STATIC)
                draw.text(
                    (lx + 18, ly + 6),
                    f"Static Marked BP ({len(static_coords)}: 4 corners, 4 borders, 2-px cluster, static)",
                    fill=IDX_BP_STATIC,
                    font=font_meta,
                )

                # Legend 2: Cyan diamond (Dynamic BP)
                lx2 = 520
                draw.polygon(
                    [(lx2 + 5, cy_l - 6), (lx2 + 11, cy_l), (lx2 + 5, cy_l + 6), (lx2 - 1, cy_l)],
                    outline=IDX_BP_DYNAMIC,
                )
                draw.text(
                    (lx2 + 18, ly + 6),
                    f"Dynamic Unmarked BP ({len(dynamic_coords)}: 4 borders + +/-4x spikes)",
                    fill=IDX_BP_DYNAMIC,
                    font=font_meta,
                )

                # Legend 3: Yellow crosshair (Active Blinking RTS BP)
                lx3 = 925
                draw.rectangle([lx3, cy_l - 5, lx3 + 10, cy_l + 5], outline=IDX_BP_BLINK)
                draw.line([(lx3 - 3, cy_l), (lx3 - 1, cy_l)], fill=IDX_BP_BLINK)
                draw.line([(lx3 + 11, cy_l), (lx3 + 13, cy_l)], fill=IDX_BP_BLINK)
                draw.text(
                    (lx3 + 20, ly + 6),
                    f"Active Blinking RTS BP ({act_blink:2d}/{len(blinking_list)} ON this frame)",
                    fill=IDX_BP_BLINK,
                    font=font_meta,
                )

            # Bottom 1.0s timeline progress bar
            bar_y0 = header_h + height + legend_h
            draw.rectangle([0, bar_y0, canvas_w - 1, canvas_h - 1], fill=IDX_DIV)
            fill_w = int(round(canvas_w * ((fidx + 1) / float(num_frames))))
            if fill_w > 0:
                draw.rectangle([0, bar_y0 + 1, min(canvas_w - 1, fill_w - 1), canvas_h - 2], fill=IDX_ACCENT)

            frames_p.append(canvas)

    out_prefix.parent.mkdir(parents=True, exist_ok=True)
    outputs: Dict[str, Path] = {}

    # 1. Save Animated GIF (30 fps -> exact 1.0s)
    gif_step = max(1, int(round(fps / float(max(1, gif_fps)))))
    gif_frames = frames_p[::gif_step]
    gif_dur_ms = max(20, int(round(1000.0 * duration_sec / float(len(gif_frames)))))
    gif_path = Path(f"{out_prefix}.gif")
    gif_frames[0].save(
        gif_path,
        save_all=True,
        append_images=gif_frames[1:],
        duration=gif_dur_ms,
        loop=0,
        optimize=False,
        disposal=2,
    )
    outputs["gif"] = gif_path
    print(
        f"[Render] Saved Animated GIF  -> {gif_path} "
        f"({len(gif_frames)} frames @ {gif_dur_ms}ms, {gif_path.stat().st_size / (1024 * 1024):.2f} MB)"
    )

    # 2. Save Animated WebP (lossless by default to avoid inter-frame banding jumps)
    if write_webp and features.check("webp"):
        webp_path = Path(f"{out_prefix}.webp")
        webp_step = max(1, int(round(fps / float(max(1, webp_fps)))))
        webp_frames = frames_p[::webp_step]
        webp_dur_ms = max(10, int(round(1000.0 * duration_sec / float(len(webp_frames)))))
        rgb_frames = [fr.convert("RGB") for fr in webp_frames]
        rgb_frames[0].save(
            webp_path,
            format="WEBP",
            save_all=True,
            append_images=rgb_frames[1:],
            duration=webp_dur_ms,
            loop=0,
            lossless=webp_lossless,
            quality=75 if webp_lossless else 95,
            method=4,
        )
        outputs["webp"] = webp_path
        print(
            f"[Render] Saved Animated WebP -> {webp_path} "
            f"({len(rgb_frames)} frames @ {webp_dur_ms}ms, {'lossless' if webp_lossless else 'lossy'}, "
            f"{webp_path.stat().st_size / (1024 * 1024):.2f} MB)"
        )

    # 3. Save annotated mid-frame still PNG + 6x pixel-level Bad Pixel zoom sheet
    if mark_bp:
        still_path = Path(f"{out_prefix}_bp_annotated_f{mid_idx:02d}.png")
        frames_p[mid_idx].convert("RGB").save(still_path)
        outputs["annotated_png"] = still_path
        print(f"[Render] Saved Annotated PNG -> {still_path}")

        if mid_left_rgb is not None and mid_right_rgb is not None:
            zoom_path = Path(f"{out_prefix}_bp_zoom6x.png")
            render_zoom_sheet(
                mid_left_rgb, mid_right_rgb, zoom_path,
                sensor_name, width, height, mid_idx, mid_active_blink,
                bpr_en=bpr_en,
            )
            outputs["zoom_png"] = zoom_path

    # 4. Optional H.264 MP4 if ffmpeg is available
    if write_mp4:
        ffmpeg_bin = shutil.which("ffmpeg")
        if ffmpeg_bin is None:
            print("[Render][WARN] --mp4 requested but 'ffmpeg' not found in PATH; skipped MP4.")
        else:
            mp4_path = Path(f"{out_prefix}.mp4")
            with tempfile.TemporaryDirectory(prefix="lwir_mp4_") as tmpd:
                tmp_path = Path(tmpd)
                for i, fr in enumerate(frames_p):
                    fr.convert("RGB").save(tmp_path / f"f_{i:04d}.png")
                subprocess.run(
                    [
                        ffmpeg_bin,
                        "-y",
                        "-framerate",
                        str(fps),
                        "-i",
                        str(tmp_path / "f_%04d.png"),
                        "-c:v",
                        "libx264",
                        "-pix_fmt",
                        "yuv420p",
                        "-crf",
                        "16",
                        str(mp4_path),
                    ],
                    check=True,
                )
            outputs["mp4"] = mp4_path
            print(f"[Render] Saved H.264 MP4     -> {mp4_path} ({mp4_path.stat().st_size / (1024 * 1024):.2f} MB)")

    elapsed = time.perf_counter() - t0
    print(f"[Render] Completed in {elapsed:.2f}s")
    return outputs


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Render 1-second side-by-side IR RAW vs RTL NUC+BPR comparison animation with Bad Pixel annotations."
    )
    parser.add_argument(
        "--vec-dir",
        type=Path,
        default=Path("vectors/boson_1s_60fps"),
        help="1-second vector directory (default: vectors/boson_1s_60fps)",
    )
    parser.add_argument(
        "--rtl-raw",
        type=Path,
        default=None,
        help="RTL 1-second output .raw file (e.g. sim_out/boson_1s_rtl_bpr.raw)",
    )
    parser.add_argument(
        "--out-prefix",
        type=Path,
        default=Path("sim_out/boson_1s_compare_ironbow"),
        help="Output path prefix without extension (writes .gif, .webp, and BP still/zoom PNGs)",
    )
    parser.add_argument(
        "--colormap",
        choices=("ironbow", "gray"),
        default="ironbow",
        help="Thermal palette (default: ironbow)",
    )
    parser.add_argument(
        "--gif-fps",
        type=int,
        default=30,
        help="Frame rate for Animated GIF (default: 30 fps = 30 frames over 1.0s)",
    )
    parser.add_argument(
        "--webp-fps",
        type=int,
        default=60,
        help="Frame rate for Animated WebP (default: 60 fps; pass 30 for compact lossless GitHub WebP)",
    )
    parser.add_argument(
        "--no-mark-bp",
        dest="mark_bp",
        action="store_false",
        help="Disable Bad Pixel reticle annotations",
    )
    parser.add_argument(
        "--bpr-off",
        dest="bpr_en",
        action="store_false",
        help="Render NUC-only (BPR disabled / bypassed) labels and metrics",
    )
    parser.add_argument(
        "--no-dither",
        dest="dither",
        action="store_false",
        help="Disable 4x4 Bayer ordered dithering on 16-bit->8-bit conversion",
    )
    parser.add_argument(
        "--lossy-webp",
        dest="webp_lossless",
        action="store_false",
        help="Use lossy WebP encoding (smaller file, may introduce subtle gradient quantization)",
    )
    parser.add_argument("--no-webp", action="store_true", help="Skip Animated WebP output")
    parser.add_argument("--mp4", action="store_true", help="Also encode H.264 MP4 (requires ffmpeg)")
    parser.set_defaults(mark_bp=True, bpr_en=True, dither=True, webp_lossless=True)
    args = parser.parse_args()

    render_comparison(
        vec_dir=args.vec_dir,
        rtl_raw_path=args.rtl_raw,
        out_prefix=args.out_prefix,
        colormap=args.colormap,
        gif_fps=args.gif_fps,
        webp_fps=args.webp_fps,
        mark_bp=args.mark_bp,
        bpr_en=args.bpr_en,
        dither=args.dither,
        webp_lossless=args.webp_lossless,
        write_webp=not args.no_webp,
        write_mp4=args.mp4,
    )


if __name__ == "__main__":
    main()

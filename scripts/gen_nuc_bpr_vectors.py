#!/usr/bin/env python3
"""
LWIR Dual-Resolution Uncooled Shutterless System — Synthetic RAW Vector Generator
Specification: VER-PLAN-LWIR-001 Section 2 (Tables 2.1, 2.2, 2.3)

Generates deterministic binary & HEX test vector suites for:
  1. FLIR Boson+ 640       -> vectors/boson_640x512_16b/ (640x512, 16-bit, alpha_q16=24576, thresh=1500)
  2. Lynred ATTO640D-04+   -> vectors/atto_640x480_14b/  (640x480, 14-bit, alpha_q16=40960, thresh=500)
"""

from __future__ import annotations

import argparse
import json
import math
import random
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple


@dataclass(frozen=True)
class SensorVectorSpec:
    name: str
    out_subdir: str
    width: int
    height: int
    bit_depth: int
    max_dn: int
    alpha_q16: int
    bpr_thresh: int
    seed: int
    # Ground truth scene levels (DN)
    grad_left_dn: int
    grad_span_dn: int
    bb_dn: int
    hot_circle_dn: int
    cold_rect_dn: int
    stripe_amp_dn: int
    # Noise & shading parameters
    off_low_mean: int
    off_high_mean: int
    row_fpn_std: float
    pix_fpn_std: float
    shading_center_dn: int
    shading_edge_span_dn: int


BOSON_SPEC = SensorVectorSpec(
    name="FLIR Boson+ 640",
    out_subdir="boson_640x512_16b",
    width=640,
    height=512,
    bit_depth=16,
    max_dn=65535,
    alpha_q16=24576,       # 0.375 in Q0.16
    bpr_thresh=1500,
    seed=20261207,
    grad_left_dn=21000,
    grad_span_dn=3200,     # ~5.0 DN/px horizontal slope -> corner BPR residual <= 6 DN
    bb_dn=23000,           # Uniform Blackbody ROI (Rows 64..191, Cols 64..191)
    hot_circle_dn=33500,   # High-temp circular target
    cold_rect_dn=13500,    # Low-temp rectangular target
    stripe_amp_dn=4500,    # High-contrast vertical stripe bar chart (3x bpr_thresh)
    off_low_mean=13500,
    off_high_mean=17500,
    row_fpn_std=720.0,
    pix_fpn_std=1820.0,    # Produces ~2,198 DN raw std dev in 128x128 Blackbody ROI
    shading_center_dn=-640,
    shading_edge_span_dn=1440,
)

ATTO_SPEC = SensorVectorSpec(
    name="Lynred ATTO640D-04+",
    out_subdir="atto_640x480_14b",
    width=640,
    height=480,
    bit_depth=14,
    max_dn=16383,          # 14-bit zero-extended to 16-bit
    alpha_q16=40960,       # 0.625 in Q0.16
    bpr_thresh=500,
    seed=20261208,
    grad_left_dn=5200,
    grad_span_dn=800,      # ~1.25 DN/px horizontal slope -> corner BPR residual <= 2 DN
    bb_dn=5800,
    hot_circle_dn=8400,
    cold_rect_dn=3400,
    stripe_amp_dn=1300,    # > 2.5x bpr_thresh
    off_low_mean=3300,
    off_high_mean=4300,
    row_fpn_std=190.0,
    pix_fpn_std=498.0,     # Produces ~595 DN raw std dev in 128x128 Blackbody ROI
    shading_center_dn=-160,
    shading_edge_span_dn=360,
)


def build_shading_16x16(spec: SensorVectorSpec) -> List[List[int]]:
    """Build 16x16 signed int16 Narcissus concave rotational paraboloid grid."""
    grid: List[List[int]] = []
    for gy in range(16):
        row: List[int] = []
        v = (gy - 7.5) / 7.5
        for gx in range(16):
            u = (gx - 7.5) / 7.5
            r2 = 0.5 * (u * u + v * v)  # 0.0 at center, 1.0 at corners
            val = int(round(spec.shading_center_dn + spec.shading_edge_span_dn * r2))
            val = max(-32768, min(32767, val))
            row.append(val)
        grid.append(row)
    return grid


def shading_bilinear_row_tables(
    grid: List[List[int]], width: int, height: int
) -> List[List[int]]:
    """Bit-exact 2D 16x16 integer bilinear interpolation per Section 3.1.2."""
    u_lut = [(x * 15 * 256) // (width - 1) for x in range(width)]
    v_lut = [(y * 15 * 256) // (height - 1) for y in range(height)]

    x0_arr = [u >> 8 for u in u_lut]
    fx_arr = [u & 255 for u in u_lut]
    x1_arr = [min(x0 + 1, 15) for x0 in x0_arr]

    s_map: List[List[int]] = []
    for y in range(height):
        v_fp = v_lut[y]
        y0 = v_fp >> 8
        fy = v_fp & 255
        y1 = min(y0 + 1, 15)
        g_y0 = grid[y0]
        g_y1 = grid[y1]
        inv_fy = 256 - fy

        s_row: List[int] = [0] * width
        for x in range(width):
            x0 = x0_arr[x]
            x1 = x1_arr[x]
            fx = fx_arr[x]
            inv_fx = 256 - fx

            top = (g_y0[x0] * inv_fx + g_y0[x1] * fx + 128) >> 8
            bot = (g_y1[x0] * inv_fx + g_y1[x1] * fx + 128) >> 8
            s_row[x] = (top * inv_fy + bot * fy + 128) >> 8
        s_map.append(s_row)
    return s_map


def smooth_step(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def build_ground_truth_scene(
    spec: SensorVectorSpec,
) -> Tuple[List[List[int]], Dict[str, Tuple[int, int, int, int]]]:
    """
    Construct physically structured Ground Truth scene (VER-PLAN-LWIR-001 Sec 2.2.1):
      1. Smooth horizontal thermal gradient across full frame
      2. 128x128 Uniform Blackbody ROI at Rows [64..191], Cols [64..191]
      3. High-temperature circular target at frame center (cx=320, cy=H//2)
      4. Low-temperature rectangular target at bottom-right
      5. High-contrast 3-px vertical stripe test chart at top-right (BPR 0-false-positive check)
    """
    W, H = spec.width, spec.height
    cx, cy = 320, H // 2

    # Region bounding boxes (x0, y0, x1_inclusive, y1_inclusive)
    bb_roi = (64, 64, 191, 191)
    stripe_roi = (432, 68, 587, 179)  # Interior test ROI (vertical taper outside 68..179)
    cold_rect_roi = (460, H - 150, 580, H - 50)

    gt: List[List[int]] = [[0] * W for _ in range(H)]
    apron = 6.0

    for y in range(H):
        for x in range(W):
            # 1. Base horizontal gradient
            val = float(spec.grad_left_dn) + (float(spec.grad_span_dn) * x) / float(W - 1)

            # 2. Uniform Blackbody ROI [64..191, 64..191] with smooth outer apron
            dx_bb = max(64 - x, 0, x - 191)
            dy_bb = max(64 - y, 0, y - 191)
            d_bb = math.hypot(dx_bb, dy_bb)
            if d_bb == 0.0:
                val = float(spec.bb_dn)
            elif d_bb < apron:
                w_bb = 1.0 - smooth_step(d_bb / apron)
                val = (1.0 - w_bb) * val + w_bb * float(spec.bb_dn)

            # 3. High-temperature circular target at (cx, cy): plateau r<=26, cosine roll-off 26..40
            r_circ = math.hypot(x - cx, y - cy)
            if r_circ <= 26.0:
                val = float(spec.hot_circle_dn)
            elif r_circ < 40.0:
                w_c = 1.0 - smooth_step((r_circ - 26.0) / 14.0)
                val = (1.0 - w_c) * val + w_c * float(spec.hot_circle_dn)

            # 4. Low-temperature rectangular target at bottom-right with smooth 10-px bevel
            rx0, ry0, rx1, ry1 = cold_rect_roi
            dx_r = max(rx0 - x, 0, x - rx1)
            dy_r = max(ry0 - y, 0, y - ry1)
            d_rect = math.hypot(dx_r, dy_r)
            if d_rect == 0.0:
                val = float(spec.cold_rect_dn)
            elif d_rect < 10.0:
                w_r = 1.0 - smooth_step(d_rect / 10.0)
                val = (1.0 - w_r) * val + w_r * float(spec.cold_rect_dn)

            # 5. High-frequency 3-px wide vertical stripe bar chart at x in [432..587], y in [60..187]
            # Each bar is 3 pixels wide -> every pixel inside y in [68..179] has >=5 same-level
            # neighbors in its 3x3 window, so 3x3 BPR must have 0 false positives!
            if 432 <= x <= 587 and 60 <= y <= 187:
                bar_idx = (x - 432) // 3
                if (bar_idx % 2) == 1:
                    if y < 68:
                        v_env = smooth_step((y - 60) / 8.0)
                    elif y > 179:
                        v_env = smooth_step((187 - y) / 8.0)
                    else:
                        v_env = 1.0
                    val += v_env * float(spec.stripe_amp_dn)

            gt[y][x] = max(0, min(spec.max_dn, int(round(val))))

    regions = {
        "uniform_blackbody_roi": bb_roi,
        "high_freq_stripe_roi": stripe_roi,
        "cold_rect_roi": cold_rect_roi,
        "hot_circle_center": (cx, cy, 26, 40),
    }
    return gt, regions


def build_50_bad_pixels(spec: SensorVectorSpec) -> List[Dict[str, object]]:
    """
    Construct the 50-bad-pixel full-coverage test matrix (VER-PLAN-LWIR-001 Sec 2.2.4):
      - 4 corner pixels: (0,0), (639,0), (0,H-1), (639,H-1)
      - 8 border pixels: top row, bottom row, leftmost col, rightmost col
      - 2 adjacent cluster pixels: (170,110) and (170,111) (both Static_Mask = 1)
      - 18 static marked bad pixels (Static_Mask = 1): stuck-high, stuck-low, mid-stuck, hot target center
      - 18 dynamic unmarked bad pixels (Static_Mask = 0): +-4*thresh impulse spikes & dynamic saturation
    Total = 50 bad pixels.
    """
    W, H = spec.width, spec.height
    cx, cy = 320, H // 2
    bps: List[Dict[str, object]] = []

    # 1. Four extreme corners (4)
    corners = [
        (0,     0,     1, "corner_stuck_high", "stuck_high"),
        (W - 1, 0,     1, "corner_stuck_low",  "stuck_low"),
        (0,     H - 1, 1, "corner_stuck_high", "stuck_high"),
        (W - 1, H - 1, 1, "corner_stuck_low",  "stuck_low"),
    ]
    for x, y, mask, cat, mode in corners:
        bps.append({"x": x, "y": y, "static_mask": mask, "category": cat, "mode": mode})

    # 2. Eight border pixels (top, bottom, left, right) — mix of static & dynamic (8)
    borders = [
        (120,   0,     1, "border_top_static",     "stuck_high"),
        (380,   0,     0, "border_top_dynamic",    "pos_spike_4x"),
        (150,   H - 1, 1, "border_bottom_static",  "stuck_low"),
        (410,   H - 1, 0, "border_bottom_dynamic", "neg_spike_4x"),
        (0,     130,   1, "border_left_static",    "stuck_low"),
        (0,     330,   0, "border_left_dynamic",   "pos_spike_4x"),
        (W - 1, 140,   1, "border_right_static",   "stuck_high"),
        (W - 1, 350,   0, "border_right_dynamic",  "neg_spike_4x"),
    ]
    for x, y, mask, cat, mode in borders:
        bps.append({"x": x, "y": y, "static_mask": mask, "category": cat, "mode": mode})

    # 3. Adjacent 2-pixel cluster at (170, 110) and (170, 111) inside Blackbody ROI (2)
    bps.append({"x": 170, "y": 110, "static_mask": 1, "category": "adjacent_cluster_2px", "mode": "stuck_high"})
    bps.append({"x": 170, "y": 111, "static_mask": 1, "category": "adjacent_cluster_2px", "mode": "stuck_low"})

    # 4. 18 Static Marked Bad Pixels (Static_Mask = 1)
    # Includes hot circle center (cx, cy), Blackbody ROI points, cold target interior, smooth gradient
    static_coords = [
        (cx,  cy,      "static_hot_target_center", "stuck_low"),
        (85,  85,      "static_stuck_high",        "stuck_high"),
        (110, 95,      "static_stuck_low",         "stuck_low"),
        (140, 140,     "static_mid_stuck",         "mid_stuck"),
        (95,  165,     "static_stuck_high",        "stuck_high"),
        (160, 175,     "static_mid_stuck",         "mid_stuck"),
        (500, H - 100, "static_cold_target",       "stuck_high"),
        (540, H - 80,  "static_cold_target",       "mid_stuck"),
        (40,  50,      "static_stuck_high",        "stuck_high"),
        (230, 80,      "static_stuck_low",         "stuck_low"),
        (260, 140,     "static_mid_stuck",         "mid_stuck"),
        (50,  250,     "static_stuck_low",         "stuck_low"),
        (130, 280,     "static_stuck_high",        "stuck_high"),
        (210, 320,     "static_mid_stuck",         "mid_stuck"),
        (290, 390,     "static_stuck_low",         "stuck_low"),
        (370, 410,     "static_stuck_high",        "stuck_high"),
        (80,  430,     "static_mid_stuck",         "mid_stuck"),
        (240, 445,     "static_stuck_high",        "stuck_high"),
    ]
    for x, y, cat, mode in static_coords:
        bps.append({"x": x, "y": y, "static_mask": 1, "category": cat, "mode": mode})

    # 5. 18 Dynamic Unmarked Bad Pixels (Static_Mask = 0)
    dynamic_coords = [
        (78,  120,     "dynamic_pos_spike_4x", "pos_spike_4x"),
        (125, 120,     "dynamic_neg_spike_4x", "neg_spike_4x"),
        (150, 80,      "dynamic_sat_high",     "stuck_high"),
        (180, 155,     "dynamic_sat_low",      "stuck_low"),
        (105, 180,     "dynamic_pos_spike_4x", "pos_spike_4x"),
        (cx - 10, cy + 8, "dynamic_hot_plateau_spike", "neg_spike_4x"),
        (520, H - 120, "dynamic_cold_rect_spike", "pos_spike_4x"),
        (35,  95,      "dynamic_pos_spike_4x", "pos_spike_4x"),
        (220, 40,      "dynamic_neg_spike_4x", "neg_spike_4x"),
        (310, 90,      "dynamic_pos_spike_4x", "pos_spike_4x"),
        (390, 130,     "dynamic_neg_spike_4x", "neg_spike_4x"),
        (45,  210,     "dynamic_sat_high",     "stuck_high"),
        (175, 240,     "dynamic_neg_spike_4x", "neg_spike_4x"),
        (250, 210,     "dynamic_pos_spike_4x", "pos_spike_4x"),
        (415, 250,     "dynamic_neg_spike_4x", "neg_spike_4x"),
        (90,  360,     "dynamic_pos_spike_4x", "pos_spike_4x"),
        (195, 395,     "dynamic_sat_low",      "stuck_low"),
        (340, 355,     "dynamic_pos_spike_4x", "pos_spike_4x"),
    ]
    for x, y, cat, mode in dynamic_coords:
        bps.append({"x": x, "y": y, "static_mask": 0, "category": cat, "mode": mode})

    assert len(bps) == 50, f"Expected 50 bad pixels, got {len(bps)}"

    # Verify uniqueness and ensure only the explicit 2-px cluster has Chebyshev distance <= 2
    seen = set()
    for i, bp in enumerate(bps):
        coord = (int(bp["x"]), int(bp["y"]))
        assert coord not in seen, f"Duplicate bad pixel coordinate {coord}"
        seen.add(coord)
        for j in range(i):
            other = (int(bps[j]["x"]), int(bps[j]["y"]))
            cheb = max(abs(coord[0] - other[0]), abs(coord[1] - other[1]))
            if cheb <= 2:
                pair = {coord, other}
                assert pair == {(170, 110), (170, 111)}, (
                    f"Unintended bad pixel proximity between {coord} and {other}"
                )
    return bps


def pack_nuc_word64(gain_q4_12: int, off_low: int, off_high: int, static_mask: int) -> int:
    return (
        (gain_q4_12 & 0xFFFF)
        | ((off_low & 0xFFFF) << 16)
        | ((off_high & 0xFFFF) << 32)
        | ((static_mask & 0x1) << 48)
    )


def generate_vector_set(spec: SensorVectorSpec, base_out_dir: Path) -> Dict[str, object]:
    out_dir = base_out_dir / spec.out_subdir
    out_dir.mkdir(parents=True, exist_ok=True)

    rng = random.Random(spec.seed)
    W, H = spec.width, spec.height

    # 1. Build 2D 16x16 Shading grid and exact interpolated pixel map
    shading_grid = build_shading_16x16(spec)
    s_map = shading_bilinear_row_tables(shading_grid, W, H)

    # 2. Build Ground Truth scene
    gt_scene, regions = build_ground_truth_scene(spec)

    # 3. Prepare 50-pixel bad pixel map
    bad_pixels = build_50_bad_pixels(spec)
    bp_lookup: Dict[Tuple[int, int], Dict[str, object]] = {
        (int(bp["x"]), int(bp["y"])): bp for bp in bad_pixels
    }

    # 4. Generate 1D Gain FPN (Q4.12 in [0.88..1.12]) and Dual-Temp Offset FPN + Inverse RAW
    gain_min_q = int(round(0.88 * 4096))  # 3604
    gain_max_q = int(round(1.12 * 4096))  # 4588
    alpha = spec.alpha_q16
    inv_alpha = 65536 - alpha

    raw_pixels = bytearray(W * H * 2)
    nuc_bin = bytearray(W * H * 8)
    raw_hex_lines: List[str] = []
    nuc_hex_lines: List[str] = []

    bb_x0, bb_y0, bb_x1, bb_y1 = regions["uniform_blackbody_roi"]
    bb_raw_vals: List[int] = []

    for y in range(H):
        row_noise_low = rng.gauss(0.0, spec.row_fpn_std)
        row_noise_high = row_noise_low * 1.08 + rng.gauss(0.0, spec.row_fpn_std * 0.25)

        s_row = s_map[y]
        gt_row = gt_scene[y]

        for x in range(W):
            idx = y * W + x
            gt_val = gt_row[x]

            # Gain FPN in [0.88, 1.12] stored as Q4.12 unsigned
            g_float = max(0.88, min(1.12, rng.gauss(1.0, 0.042)))
            gain_q = max(gain_min_q, min(gain_max_q, int(round(g_float * 4096.0))))

            # Offset_Low and Offset_High with row noise + pixel FPN
            pix_fpn = rng.gauss(0.0, spec.pix_fpn_std)
            drift_fpn = rng.gauss(0.0, spec.pix_fpn_std * 0.18)
            off_low = int(round(spec.off_low_mean + row_noise_low + pix_fpn))
            off_high = int(round(spec.off_high_mean + row_noise_high + pix_fpn * 1.05 + drift_fpn))

            # Clamp offsets safely within positive uint16 / sensor headroom
            off_min_clamp = 400 if spec.bit_depth == 14 else 1500
            off_max_clamp = (spec.max_dn // 2)
            off_low = max(off_min_clamp, min(off_max_clamp, off_low))
            off_high = max(off_min_clamp, min(off_max_clamp, off_high))

            # Exact 1D + 2D forward offset per Bit-Exact Contract Sec 3.1
            off_fpn = (inv_alpha * off_low + alpha * off_high + 32768) >> 16
            off_total = off_fpn + s_row[x]

            # Physical inverse RAW synthesis: RAW = Offset_Total + round(GT * 4096 / Gain_Q4_12)
            ideal_raw = off_total + int(round((gt_val * 4096.0) / float(gain_q)))
            raw_dn = max(0, min(spec.max_dn, ideal_raw))

            static_mask = 0
            bp_entry = bp_lookup.get((x, y))
            if bp_entry is not None:
                static_mask = int(bp_entry["static_mask"])
                mode = str(bp_entry["mode"])
                if mode == "stuck_high":
                    raw_dn = spec.max_dn
                elif mode == "stuck_low":
                    raw_dn = 0
                elif mode == "mid_stuck":
                    # Fixed mid-level offset (subtle enough that Static_Mask=1 is required!)
                    mid_target = gt_val + int(spec.bpr_thresh * 0.55)
                    raw_dn = max(0, min(spec.max_dn, off_total + (mid_target * 4096) // gain_q))
                elif mode == "pos_spike_4x":
                    spike_target = gt_val + 4 * spec.bpr_thresh + (spec.bpr_thresh // 2)
                    raw_dn = max(0, min(spec.max_dn, off_total + (spike_target * 4096) // gain_q))
                elif mode == "neg_spike_4x":
                    spike_target = max(0, gt_val - (4 * spec.bpr_thresh + (spec.bpr_thresh // 2)))
                    raw_dn = max(0, min(spec.max_dn, off_total + (spike_target * 4096) // gain_q))

                bp_entry["injected_raw_dn"] = raw_dn
                bp_entry["ground_truth_dn"] = gt_val

            if bb_x0 <= x <= bb_x1 and bb_y0 <= y <= bb_y1 and bp_entry is None:
                bb_raw_vals.append(raw_dn)

            nuc_word = pack_nuc_word64(gain_q, off_low, off_high, static_mask)
            struct.pack_into("<H", raw_pixels, idx * 2, raw_dn)
            struct.pack_into("<Q", nuc_bin, idx * 8, nuc_word)
            raw_hex_lines.append(f"{raw_dn:04X}\n")
            nuc_hex_lines.append(f"{nuc_word:016X}\n")

    # Write sensor_raw.raw & sensor_raw.hex
    (out_dir / "sensor_raw.raw").write_bytes(raw_pixels)
    (out_dir / "sensor_raw.hex").write_text("".join(raw_hex_lines), encoding="ascii")

    # Write nuc_table_64b.bin & nuc_table_64b.hex
    (out_dir / "nuc_table_64b.bin").write_bytes(nuc_bin)
    (out_dir / "nuc_table_64b.hex").write_text("".join(nuc_hex_lines), encoding="ascii")

    # Write shading_16x16.bin & shading_16x16.hex (two's complement 16-bit hex)
    shad_bin = bytearray(256 * 2)
    shad_hex_lines: List[str] = []
    k = 0
    for gy in range(16):
        for gx in range(16):
            sv = shading_grid[gy][gx]
            struct.pack_into("<h", shad_bin, k * 2, sv)
            shad_hex_lines.append(f"{(sv & 0xFFFF):04X}\n")
            k += 1
    (out_dir / "shading_16x16.bin").write_bytes(shad_bin)
    (out_dir / "shading_16x16.hex").write_text("".join(shad_hex_lines), encoding="ascii")

    # Also save ground_truth.raw for exact quantitative evaluation by golden model
    gt_bytes = bytearray(W * H * 2)
    for y in range(H):
        for x in range(W):
            struct.pack_into("<H", gt_bytes, (y * W + x) * 2, gt_scene[y][x])
    (out_dir / "ground_truth.raw").write_bytes(gt_bytes)

    mean_bb = sum(bb_raw_vals) / len(bb_raw_vals)
    std_bb = math.sqrt(sum((v - mean_bb) ** 2 for v in bb_raw_vals) / len(bb_raw_vals))

    manifest = {
        "sensor_name": spec.name,
        "width": W,
        "height": H,
        "bit_depth": spec.bit_depth,
        "max_dn": spec.max_dn,
        "alpha_q16": spec.alpha_q16,
        "alpha_float": spec.alpha_q16 / 65536.0,
        "bpr_dynamic_thresh": spec.bpr_thresh,
        "uniform_blackbody_roi": {
            "x0": bb_x0,
            "y0": bb_y0,
            "x1": bb_x1,
            "y1": bb_y1,
            "target_dn": spec.bb_dn,
            "raw_non_bad_std_dn": round(std_bb, 4),
        },
        "high_freq_stripe_roi": {
            "x0": regions["high_freq_stripe_roi"][0],
            "y0": regions["high_freq_stripe_roi"][1],
            "x1": regions["high_freq_stripe_roi"][2],
            "y1": regions["high_freq_stripe_roi"][3],
        },
        "bad_pixel_count": len(bad_pixels),
        "bad_pixels": bad_pixels,
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    print(
        f"[VectorGen] Generated {spec.name} ({W}x{H}, {spec.bit_depth}-bit) -> {out_dir}\n"
        f"            alpha_q16={spec.alpha_q16}, bpr_thresh={spec.bpr_thresh} DN, "
        f"bad_pixels={len(bad_pixels)}, Blackbody RAW std={std_bb:.2f} DN"
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate LWIR NUC+BPR synthetic RAW vectors.")
    parser.add_argument(
        "--out-root",
        type=Path,
        default=Path("vectors"),
        help="Output root directory (default: vectors/)",
    )
    args = parser.parse_args()

    generate_vector_set(BOSON_SPEC, args.out_root)
    generate_vector_set(ATTO_SPEC, args.out_root)


if __name__ == "__main__":
    main()

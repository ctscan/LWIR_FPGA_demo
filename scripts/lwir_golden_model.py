#!/usr/bin/env python3
"""
LWIR Dual-Resolution Uncooled Shutterless System — Bit-Exact Fixed-Point Golden Model
Specification: VER-PLAN-LWIR-001 Section 3.1 (Zero Floating-Point in Pipeline Execution)

Implements pure integer equations for:
  1. 1D Dual-Temperature Zone Linear Interpolation (Q0.16 alpha)
  2. 2D 16x16 Grid Integer Bilinear Interpolation (Q8 fractional coordinates via ROM LUT)
  3. NUC Offset Aggregation, Q4.12 Gain Multiply-Round, and clamp_u16
  4. 3x3 BPR Edge Replication ({Static_Mask, Y_nuc}) & Healthy-Neighbor Median Replacement
"""

from __future__ import annotations

import argparse
import json
import math
import struct
from pathlib import Path
from typing import Dict, List, Tuple


def clamp_u16(v: int) -> int:
    if v < 0:
        return 0
    if v > 65535:
        return 65535
    return v


def to_s16(u16: int) -> int:
    u16 &= 0xFFFF
    return u16 - 65536 if (u16 & 0x8000) else u16


def build_coord_roms(width: int, height: int) -> Tuple[List[int], List[int]]:
    """Precomputed Coordinate ROM LUTs matching RTL & C11 u_lut / v_lut (0 dividers)."""
    u_lut = [(x * 15 * 256) // (width - 1) for x in range(width)]
    v_lut = [(y * 15 * 256) // (height - 1) for y in range(height)]
    return u_lut, v_lut


def run_nuc_golden(
    raw_px: List[int],
    nuc_words: List[int],
    shading_256: List[int],
    width: int,
    height: int,
    alpha_q16: int,
    sensor_14bit: bool = False,
    enable_2d_shading: bool = True,
) -> Tuple[List[int], List[int]]:
    """
    Pure integer NUC Golden Model (VER-PLAN-LWIR-001 Sec 3.1.1 - 3.1.3).
    Returns (nuc_out_u16, static_mask_u1).
    """
    u_lut, v_lut = build_coord_roms(width, height)
    x0_lut = [u >> 8 for u in u_lut]
    fx_lut = [u & 255 for u in u_lut]
    x1_lut = [x0 + 1 if (x0 + 1) < 15 else 15 for x0 in x0_lut]

    w_low = 65536 - alpha_q16
    w_high = alpha_q16

    nuc_out = [0] * (width * height)
    static_masks = [0] * (width * height)

    for y in range(height):
        v_fp = v_lut[y]
        y0 = v_fp >> 8
        fy = v_fp & 255
        y1 = y0 + 1 if (y0 + 1) < 15 else 15
        inv_fy = 256 - fy
        row_base_y0 = y0 * 16
        row_base_y1 = y1 * 16
        row_offset = y * width

        for x in range(width):
            idx = row_offset + x
            x_raw = (raw_px[idx] & 0x3FFF) if sensor_14bit else (raw_px[idx] & 0xFFFF)

            w64 = nuc_words[idx]
            gain_q4_12 = w64 & 0xFFFF
            off_low = (w64 >> 16) & 0xFFFF
            off_high = (w64 >> 32) & 0xFFFF
            s_mask = (w64 >> 48) & 0x1
            static_masks[idx] = s_mask

            # 1. 1D dual-temp linear interpolation
            offset_fpn = (w_low * off_low + w_high * off_high + 32768) >> 16

            # 2. 2D 16x16 integer bilinear interpolation
            if enable_2d_shading:
                x0 = x0_lut[x]
                x1 = x1_lut[x]
                fx = fx_lut[x]
                inv_fx = 256 - fx

                s00 = shading_256[row_base_y0 + x0]
                s01 = shading_256[row_base_y0 + x1]
                s10 = shading_256[row_base_y1 + x0]
                s11 = shading_256[row_base_y1 + x1]

                top = (s00 * inv_fx + s01 * fx + 128) >> 8
                bot = (s10 * inv_fx + s11 * fx + 128) >> 8
                s_shading = (top * inv_fy + bot * fy + 128) >> 8
            else:
                s_shading = 0

            # 3. NUC combination, Q4.12 multiply-round, and u16 saturation clamp
            offset_total = offset_fpn + s_shading
            diff = x_raw - offset_total
            scaled = gain_q4_12 * diff
            y_rounded = (scaled + 2048) >> 12
            nuc_out[idx] = clamp_u16(y_rounded)

    return nuc_out, static_masks


def run_bpr_golden(
    nuc_px: List[int],
    static_masks: List[int],
    width: int,
    height: int,
    bpr_dynamic_thresh: int,
) -> Tuple[List[int], Dict[str, int]]:
    """
    Pure integer 3x3 BPR Golden Model (VER-PLAN-LWIR-001 Sec 3.1.4):
      - Edge replication replicates {Static_Mask, Y_nuc}
      - med8 = (sorted[3] + sorted[4]) >> 1
      - Trigger: (Static_Mask == 1) or (abs(center - med8) > bpr_dynamic_thresh)
      - Replacement: exclude Static_Mask == 1 neighbors -> valid_sorted[0..k-1]:
          * k == 0   -> med8
          * k odd    -> valid_sorted[k // 2]
          * k even   -> (valid_sorted[k // 2 - 1] + valid_sorted[k // 2]) >> 1
    """
    bpr_out = [0] * (width * height)
    total_rep = 0
    static_rep = 0
    dynamic_rep = 0

    max_y = height - 1
    max_x = width - 1

    for y in range(height):
        ym1 = 0 if y == 0 else y - 1
        yp1 = max_y if y == max_y else y + 1
        r_m1 = ym1 * width
        r_0 = y * width
        r_p1 = yp1 * width

        for x in range(width):
            xm1 = 0 if x == 0 else x - 1
            xp1 = max_x if x == max_x else x + 1

            c_idx = r_0 + x
            c_val = nuc_px[c_idx]
            c_msk = static_masks[c_idx]

            n_indices = (
                r_m1 + xm1, r_m1 + x, r_m1 + xp1,
                r_0  + xm1,           r_0  + xp1,
                r_p1 + xm1, r_p1 + x, r_p1 + xp1,
            )

            all8 = [nuc_px[ni] for ni in n_indices]
            all8.sort()
            med8 = (all8[3] + all8[4]) >> 1

            diff = c_val - med8
            if diff < 0:
                diff = -diff

            if c_msk == 1 or diff > bpr_dynamic_thresh:
                valid = [nuc_px[ni] for ni in n_indices if static_masks[ni] == 0]
                k = len(valid)
                if k == 0:
                    rep = med8
                else:
                    valid.sort()
                    if (k & 1) == 1:
                        rep = valid[k // 2]
                    else:
                        rep = (valid[k // 2 - 1] + valid[k // 2]) >> 1
                bpr_out[c_idx] = rep
                total_rep += 1
                if c_msk == 1:
                    static_rep += 1
                else:
                    dynamic_rep += 1
            else:
                bpr_out[c_idx] = c_val

    stats = {
        "total_replaced": total_rep,
        "static_replaced": static_rep,
        "dynamic_replaced": dynamic_rep,
    }
    return bpr_out, stats


def load_hex_u16(path: Path) -> List[int]:
    return [int(line.strip(), 16) for line in path.read_text(encoding="ascii").splitlines() if line.strip()]


def load_hex_s16(path: Path) -> List[int]:
    return [to_s16(int(line.strip(), 16)) for line in path.read_text(encoding="ascii").splitlines() if line.strip()]


def load_hex_u64(path: Path) -> List[int]:
    return [int(line.strip(), 16) for line in path.read_text(encoding="ascii").splitlines() if line.strip()]


def write_hex_u16(path: Path, values: List[int]) -> None:
    path.write_text("".join(f"{v:04X}\n" for v in values), encoding="ascii")


def compute_roi_std(img: List[int], width: int, x0: int, y0: int, x1: int, y1: int) -> float:
    vals: List[int] = []
    for y in range(y0, y1 + 1):
        base = y * width
        vals.extend(img[base + x0 : base + x1 + 1])
    mean = sum(vals) / len(vals)
    return math.sqrt(sum((v - mean) ** 2 for v in vals) / len(vals))


def process_vector_directory(vec_dir: Path) -> Dict[str, object]:
    manifest = json.loads((vec_dir / "manifest.json").read_text(encoding="utf-8"))
    width = int(manifest["width"])
    height = int(manifest["height"])
    bit_depth = int(manifest["bit_depth"])
    alpha_q16 = int(manifest["alpha_q16"])
    bpr_thresh = int(manifest["bpr_dynamic_thresh"])

    raw_px = load_hex_u16(vec_dir / "sensor_raw.hex")
    nuc_words = load_hex_u64(vec_dir / "nuc_table_64b.hex")
    shading_256 = load_hex_s16(vec_dir / "shading_16x16.hex")

    nuc_out, static_masks = run_nuc_golden(
        raw_px=raw_px,
        nuc_words=nuc_words,
        shading_256=shading_256,
        width=width,
        height=height,
        alpha_q16=alpha_q16,
        sensor_14bit=(bit_depth == 14),
        enable_2d_shading=True,
    )
    bpr_out, bpr_stats = run_bpr_golden(
        nuc_px=nuc_out,
        static_masks=static_masks,
        width=width,
        height=height,
        bpr_dynamic_thresh=bpr_thresh,
    )

    write_hex_u16(vec_dir / "golden_nuc_out.hex", nuc_out)
    write_hex_u16(vec_dir / "golden_bpr_out.hex", bpr_out)

    # Evaluate physical metrics
    bb = manifest["uniform_blackbody_roi"]
    bb_raw_all_std = compute_roi_std(raw_px, width, bb["x0"], bb["y0"], bb["x1"], bb["y1"])
    bb_bpr_std = compute_roi_std(bpr_out, width, bb["x0"], bb["y0"], bb["x1"], bb["y1"])

    gt_path = vec_dir / "ground_truth.raw"
    gt_px: List[int] = []
    if gt_path.exists():
        gt_bytes = gt_path.read_bytes()
        gt_px = list(struct.unpack(f"<{width * height}H", gt_bytes))

    repaired_count = 0
    max_bp_residual = 0
    for bp in manifest["bad_pixels"]:
        bx = int(bp["x"])
        by = int(bp["y"])
        b_idx = by * width + bx
        gt_val = int(bp["ground_truth_dn"]) if "ground_truth_dn" in bp else gt_px[b_idx]
        rep_val = bpr_out[b_idx]
        res = abs(rep_val - gt_val)
        if res > max_bp_residual:
            max_bp_residual = res
        # A bad pixel was detected & replaced if BPR altered its corrupted NUC value or matched GT closely
        if rep_val != nuc_out[b_idx] or res <= 10:
            repaired_count += 1

    # Check High-Frequency Vertical Stripe ROI for zero false-positive replacements
    st = manifest["high_freq_stripe_roi"]
    stripe_false_positives = 0
    for y in range(st["y0"], st["y1"] + 1):
        base = y * width
        for x in range(st["x0"], st["x1"] + 1):
            if bpr_out[base + x] != nuc_out[base + x]:
                stripe_false_positives += 1

    report = {
        "sensor_name": manifest["sensor_name"],
        "vector_dir": str(vec_dir),
        "resolution": f"{width}x{height}",
        "bit_depth": bit_depth,
        "alpha_q16": alpha_q16,
        "bpr_thresh": bpr_thresh,
        "blackbody_raw_non_bad_std_dn": bb["raw_non_bad_std_dn"],
        "blackbody_raw_all_std_dn": round(bb_raw_all_std, 4),
        "blackbody_post_nuc_bpr_std_dn": round(bb_bpr_std, 4),
        "injected_bad_pixels": int(manifest["bad_pixel_count"]),
        "repaired_bad_pixels": repaired_count,
        "max_bad_pixel_residual_dn": max_bp_residual,
        "stripe_false_positives": stripe_false_positives,
        "total_bpr_replacements": bpr_stats["total_replaced"],
    }

    print(
        f"[GoldenModel] {manifest['sensor_name']} ({width}x{height}):\n"
        f"              Blackbody ROI Std: RAW(clean)={bb['raw_non_bad_std_dn']:.2f} DN -> "
        f"Post-NUC+BPR={bb_bpr_std:.4f} DN\n"
        f"              Bad Pixels Repaired: {repaired_count}/{manifest['bad_pixel_count']} "
        f"(Total frame replacements={bpr_stats['total_replaced']}), "
        f"Max Bad-Pixel Residual={max_bp_residual} DN\n"
        f"              High-Freq Stripe False Positives: {stripe_false_positives}"
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run LWIR Bit-Exact Fixed-Point Golden Model.")
    parser.add_argument(
        "--vectors-root",
        type=Path,
        default=Path("vectors"),
        help="Root directory containing sensor vector subdirectories.",
    )
    args = parser.parse_args()

    for subdir in ("boson_640x512_16b", "atto_640x480_14b"):
        target = args.vectors_root / subdir
        if (target / "manifest.json").exists():
            process_vector_directory(target)


if __name__ == "__main__":
    main()

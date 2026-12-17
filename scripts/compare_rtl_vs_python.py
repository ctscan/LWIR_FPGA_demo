#!/usr/bin/env python3
"""
LWIR Dual-Resolution Uncooled Shutterless System — Bit-Exact Pixel Comparator
Specification: VER-PLAN-LWIR-001 Section 3.2 Step 4

Compares Python Golden Model HEX output against DUT (C11 Fixed-Point / RTL) HEX output.
Passes ONLY when Mismatched pixels == 0 (or Max Absolute Error <= --max-lsb).
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path
from typing import Dict, List, Tuple


def load_hex_words(path: Path) -> List[int]:
    lines = path.read_text(encoding="ascii").splitlines()
    return [int(line.strip(), 16) for line in lines if line.strip()]


def compare_hex_files(
    golden_path: Path,
    dut_path: Path,
    width: int,
    height: int,
    max_lsb: int = 0,
    label: str = "",
) -> Dict[str, object]:
    golden = load_hex_words(golden_path)
    dut = load_hex_words(dut_path)
    expected_len = width * height

    if len(golden) != expected_len or len(dut) != expected_len:
        raise ValueError(
            f"Pixel count mismatch for {width}x{height} (expected {expected_len}): "
            f"golden={len(golden)}, dut={len(dut)}"
        )

    mismatched_count = 0
    exceed_lsb_count = 0
    max_abs_err = 0
    sq_err_sum = 0
    first_mismatches: List[Tuple[int, int, int, int, int]] = []

    for idx in range(expected_len):
        g_val = golden[idx]
        d_val = dut[idx]
        err = abs(g_val - d_val)
        if err != 0:
            mismatched_count += 1
            sq_err_sum += err * err
            if err > max_abs_err:
                max_abs_err = err
            if err > max_lsb:
                exceed_lsb_count += 1
            if len(first_mismatches) < 10:
                y = idx // width
                x = idx % width
                first_mismatches.append((y, x, g_val, d_val, err))

    rmse = math.sqrt(sq_err_sum / expected_len) if expected_len > 0 else 0.0
    passed = (mismatched_count == 0 and max_abs_err == 0) if max_lsb == 0 else (exceed_lsb_count == 0)

    tag = f" [{label}]" if label else ""
    if passed:
        print(
            f"\033[92m[PASS]{tag}\033[0m Compared {expected_len:,} pixels ({width}x{height}): "
            f"Mismatched={mismatched_count}, Max Error={max_abs_err} LSB, RMSE={rmse:.6f} LSB"
        )
    else:
        print(
            f"\033[91m[FAIL]{tag}\033[0m Compared {expected_len:,} pixels ({width}x{height}): "
            f"Mismatched={mismatched_count}, Max Error={max_abs_err} LSB (limit {max_lsb}), "
            f"RMSE={rmse:.6f} LSB"
        )
        print("  First mismatched coordinates (y, x):")
        for y, x, gv, dv, er in first_mismatches:
            print(f"    (y={y:3d}, x={x:3d}): Golden=0x{gv:04X} ({gv:5d}), DUT=0x{dv:04X} ({dv:5d}), |Err|={er} LSB")

    return {
        "label": label,
        "width": width,
        "height": height,
        "total_pixels": expected_len,
        "mismatched_pixels": mismatched_count,
        "max_abs_error_lsb": max_abs_err,
        "rmse_lsb": rmse,
        "passed": passed,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Bit-exact pixel comparator (Golden vs DUT HEX).")
    parser.add_argument("golden_hex", type=Path, help="Path to golden HEX file")
    parser.add_argument("dut_hex", type=Path, help="Path to DUT (C11 / RTL) HEX file")
    parser.add_argument("--width", type=int, required=True, help="Frame active width")
    parser.add_argument("--height", type=int, required=True, help="Frame active height")
    parser.add_argument("--max-lsb", type=int, default=0, help="Maximum allowed LSB error (default: 0)")
    parser.add_argument("--label", type=str, default="", help="Optional test label")
    args = parser.parse_args()

    res = compare_hex_files(
        args.golden_hex,
        args.dut_hex,
        width=args.width,
        height=args.height,
        max_lsb=args.max_lsb,
        label=args.label,
    )
    return 0 if bool(res["passed"]) else 1


if __name__ == "__main__":
    sys.exit(main())

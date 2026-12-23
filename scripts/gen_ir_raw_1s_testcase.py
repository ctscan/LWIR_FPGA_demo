#!/usr/bin/env python3
"""
LWIR Dual-Resolution Uncooled Shutterless System — 1-Second IR RAW Sequence Generator
Specification: SPEC-FPGA-LWIR-001 & VER-PLAN-LWIR-001

Generates a deterministic 1-second continuous IR RAW video sequence (default 60 fps = 60 frames)
for Verilog NUC (1D Dual-Temp + 2D 16x16 Shading) and 3x3 Bad Pixel Replacement verification:
  - FLIR Boson+ 640     (640x512 @ 60 Hz, 16-bit) -> vectors/boson_1s_60fps/
  - Lynred ATTO640D-04+ (640x480 @ 60 Hz, 14-bit) -> vectors/atto_1s_60fps/

Features over the 1.0-second sequence:
  1. Dynamic thermal scene: moving hot circular target + moving cold rectangular target,
     slow ambient thermal drift, 128x128 Uniform Blackbody ROI, and 3-px vertical stripe chart
  2. Shutterless FPA thermal drift: per-frame dynamic alpha_q16 sweep (frame_alpha_q16.hex)
     exercising 1D dual-temperature offset interpolation on every VSYNC
  3. Static 2D 16x16 Narcissus shading grid + pixel/row FPN + Q4.12 Gain non-uniformity
  4. Temporal readout noise (Gaussian, configurable via --temporal-noise)
  5. Full 50 canonical bad pixels (corners, borders, 2-px cluster, static, dynamic)
     PLUS 12 Blinking / RTS (Random Telegraph Signal) dynamic bad pixels toggling across frames
  6. Bit-exact Python Fixed-Point Golden Model output (golden_bpr_1s.raw) for 0-LSB RTL sign-off
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import os
import random
import struct
import time
from pathlib import Path
from typing import Dict, List, Tuple

import gen_nuc_bpr_vectors as base_gen
import lwir_golden_model as gm


def build_blinking_bad_pixels(
    spec: base_gen.SensorVectorSpec,
    existing_bps: List[Dict[str, object]],
    count: int,
    num_frames: int,
    rng: random.Random,
) -> List[Dict[str, object]]:
    """
    Create `count` Blinking / RTS (Random Telegraph Signal) unmarked dynamic bad pixels
    (Static_Mask = 0) that turn ON/OFF across the 1-second sequence.
    Placed safely away from existing bad pixels (Chebyshev dist > 2) and outside the
    high-frequency vertical stripe ROI so stripe 0-false-positive verification stays clean.
    """
    W, H = spec.width, spec.height
    existing_coords = [(int(bp["x"]), int(bp["y"])) for bp in existing_bps]
    blinking: List[Dict[str, object]] = []

    attempts = 0
    while len(blinking) < count and attempts < count * 200:
        attempts += 1
        x = rng.randint(12, W - 13)
        y = rng.randint(12, H - 13)

        # Keep clear of high-frequency vertical stripe bar chart [424..595, 52..195]
        if 424 <= x <= 595 and 52 <= y <= 195:
            continue

        # Keep isolated (Chebyshev distance > 2) from all other bad pixels
        too_close = False
        for ox, oy in existing_coords:
            if max(abs(x - ox), abs(y - oy)) <= 2:
                too_close = True
                break
        if too_close:
            continue

        # Deterministic RTS ON/OFF schedule over the 1-second sequence (bursty telegraph signal)
        active_frames: List[int] = []
        state_on = rng.random() < 0.35
        for f in range(num_frames):
            if rng.random() < 0.22:
                state_on = not state_on
            if state_on:
                active_frames.append(f)
        if not active_frames:
            active_frames.append(rng.randint(0, num_frames - 1))

        mode = "pos_spike_4x" if (len(blinking) % 2 == 0) else "neg_spike_4x"
        bp = {
            "x": x,
            "y": y,
            "static_mask": 0,
            "category": "blinking_rts_dynamic",
            "mode": mode,
            "active_frames": active_frames,
        }
        blinking.append(bp)
        existing_coords.append((x, y))

    return blinking


def build_static_scene_base(
    spec: base_gen.SensorVectorSpec,
) -> Tuple[List[int], Dict[str, Tuple[int, int, int, int]]]:
    """
    Precompute static background components (flat list length W*H):
      - Smooth horizontal thermal gradient
      - 128x128 Uniform Blackbody ROI [64..191, 64..191]
      - 3-px vertical stripe bar chart [432..587, 60..187]
    Moving hot & cold targets are composited per-frame in the lower half of the FOV so
    they never overlap the Blackbody ROI or the high-frequency stripe ROI.
    """
    W, H = spec.width, spec.height
    bb_roi = (64, 64, 191, 191)
    stripe_roi = (432, 68, 587, 179)

    base = [0] * (W * H)
    apron = 6.0

    for y in range(H):
        row_off = y * W
        for x in range(W):
            val = float(spec.grad_left_dn) + (float(spec.grad_span_dn) * x) / float(W - 1)

            # 128x128 Uniform Blackbody ROI with smooth apron
            dx_bb = max(64 - x, 0, x - 191)
            dy_bb = max(64 - y, 0, y - 191)
            d_bb = math.hypot(dx_bb, dy_bb)
            if d_bb == 0.0:
                val = float(spec.bb_dn)
            elif d_bb < apron:
                w_bb = 1.0 - base_gen.smooth_step(d_bb / apron)
                val = (1.0 - w_bb) * val + w_bb * float(spec.bb_dn)

            # High-frequency 3-px vertical stripe bar chart
            if 432 <= x <= 587 and 60 <= y <= 187:
                bar_idx = (x - 432) // 3
                if (bar_idx % 2) == 1:
                    if y < 68:
                        v_env = base_gen.smooth_step((y - 60) / 8.0)
                    elif y > 179:
                        v_env = base_gen.smooth_step((187 - y) / 8.0)
                    else:
                        v_env = 1.0
                    val += v_env * float(spec.stripe_amp_dn)

            base[row_off + x] = max(0, min(spec.max_dn, int(round(val))))

    regions = {
        "uniform_blackbody_roi": bb_roi,
        "high_freq_stripe_roi": stripe_roi,
    }
    return base, regions


def render_dynamic_gt_frame(
    spec: base_gen.SensorVectorSpec,
    static_base: List[int],
    frame_idx: int,
    num_frames: int,
) -> List[int]:
    """Composite slow ambient drift + moving hot & cold targets for frame `frame_idx`."""
    W, H = spec.width, spec.height
    max_dn = spec.max_dn
    t = frame_idx / float(max(1, num_frames - 1))  # 0.0 -> 1.0 over 1 second

    # Slow ambient thermal drift over 1.0 second (~400 DN for 16-bit Boson+, ~100 DN for 14-bit ATTO)
    drift_amp = 400.0 if spec.bit_depth == 16 else 100.0
    drift = int(round(drift_amp * math.sin(math.pi * t)))

    if drift == 0:
        gt = list(static_base)
    else:
        gt = [
            0 if (v + drift) < 0 else (max_dn if (v + drift) > max_dn else (v + drift))
            for v in static_base
        ]

    # Moving hot circular target sweeping left-to-right across middle-lower band (y ~ 260..325)
    hot_cx = 96.0 + 448.0 * t
    hot_cy = 275.0 + 35.0 * math.sin(2.0 * math.pi * t)
    hot_r_inner = 22.0
    hot_r_outer = 34.0
    hot_target = float(spec.hot_circle_dn) + drift

    y0 = max(202, int(hot_cy - hot_r_outer - 1))
    y1 = min(H - 1, int(hot_cy + hot_r_outer + 1))
    x0 = max(0, int(hot_cx - hot_r_outer - 1))
    x1 = min(W - 1, int(hot_cx + hot_r_outer + 1))

    for y in range(y0, y1 + 1):
        dy = y - hot_cy
        row_off = y * W
        for x in range(x0, x1 + 1):
            r = math.hypot(x - hot_cx, dy)
            if r <= hot_r_inner:
                val = hot_target
            elif r < hot_r_outer:
                w = 1.0 - base_gen.smooth_step((r - hot_r_inner) / (hot_r_outer - hot_r_inner))
                val = (1.0 - w) * gt[row_off + x] + w * hot_target
            else:
                continue
            gt[row_off + x] = max(0, min(max_dn, int(round(val))))

    # Moving cold rectangular target sweeping right-to-left across bottom band
    cold_w_half = 42.0
    cold_h_half = 26.0
    cold_cx = 540.0 - 440.0 * t
    cold_cy = (H - 72.0) + 14.0 * math.cos(2.0 * math.pi * t)
    rx0 = cold_cx - cold_w_half
    rx1 = cold_cx + cold_w_half
    ry0 = cold_cy - cold_h_half
    ry1 = cold_cy + cold_h_half
    bevel = 8.0
    cold_target = float(spec.cold_rect_dn) + drift

    by0 = max(202, int(ry0 - bevel - 1))
    by1 = min(H - 1, int(ry1 + bevel + 1))
    bx0 = max(0, int(rx0 - bevel - 1))
    bx1 = min(W - 1, int(rx1 + bevel + 1))

    for y in range(by0, by1 + 1):
        dy = max(ry0 - y, 0.0, y - ry1)
        row_off = y * W
        for x in range(bx0, bx1 + 1):
            dx = max(rx0 - x, 0.0, x - rx1)
            d = math.hypot(dx, dy)
            if d == 0.0:
                val = cold_target
            elif d < bevel:
                w = 1.0 - base_gen.smooth_step(d / bevel)
                val = (1.0 - w) * gt[row_off + x] + w * cold_target
            else:
                continue
            gt[row_off + x] = max(0, min(max_dn, int(round(val))))

    return gt


# Shared read-only worker context (initialized once per worker process via ProcessPoolExecutor)
_WORKER_CTX: Dict[str, object] = {}


def _init_worker(ctx: Dict[str, object]) -> None:
    global _WORKER_CTX
    _WORKER_CTX = ctx


def _process_single_frame(task_arg: Tuple[int, int]) -> Tuple[int, bytes, bytes, bytes, Dict[str, object]]:
    """Synthesize RAW frame `fidx`, inject bad pixels + noise, and run bit-exact Python Golden Model."""
    fidx, alpha_q16 = task_arg
    spec: base_gen.SensorVectorSpec = _WORKER_CTX["spec"]  # type: ignore[assignment]
    static_base: List[int] = _WORKER_CTX["static_base"]  # type: ignore[assignment]
    nuc_words: List[int] = _WORKER_CTX["nuc_words"]  # type: ignore[assignment]
    gain_q_arr: List[int] = _WORKER_CTX["gain_q_arr"]  # type: ignore[assignment]
    off_low_arr: List[int] = _WORKER_CTX["off_low_arr"]  # type: ignore[assignment]
    off_high_arr: List[int] = _WORKER_CTX["off_high_arr"]  # type: ignore[assignment]
    s_map_flat: List[int] = _WORKER_CTX["s_map_flat"]  # type: ignore[assignment]
    shading_256: List[int] = _WORKER_CTX["shading_256"]  # type: ignore[assignment]
    canonical_bps: List[Dict[str, object]] = _WORKER_CTX["canonical_bps"]  # type: ignore[assignment]
    blinking_bps: List[Dict[str, object]] = _WORKER_CTX["blinking_bps"]  # type: ignore[assignment]
    regions: Dict[str, Tuple[int, int, int, int]] = _WORKER_CTX["regions"]  # type: ignore[assignment]
    num_frames: int = _WORKER_CTX["num_frames"]  # type: ignore[assignment]
    temporal_noise: float = _WORKER_CTX["temporal_noise"]  # type: ignore[assignment]
    noise_lut: List[int] = _WORKER_CTX["noise_lut"]  # type: ignore[assignment]
    seed: int = _WORKER_CTX["seed"]  # type: ignore[assignment]

    W, H = spec.width, spec.height
    npix = W * H
    max_dn = spec.max_dn
    inv_alpha = 65536 - alpha_q16
    noise_mask = len(noise_lut) - 1

    # 1. Render dynamic Ground Truth thermal scene for this frame
    gt = render_dynamic_gt_frame(spec, static_base, fidx, num_frames)

    # 2. Synthesize inverse physical RAW + optional temporal readout noise
    raw_px = [0] * npix
    n_idx = (fidx * 7919 + seed * 104729) & noise_mask

    if temporal_noise > 0.0:
        for i in range(npix):
            off_fpn = (inv_alpha * off_low_arr[i] + alpha_q16 * off_high_arr[i] + 32768) >> 16
            off_total = off_fpn + s_map_flat[i]
            ideal = off_total + int(round((gt[i] * 4096.0) / float(gain_q_arr[i]))) + noise_lut[n_idx]
            n_idx = (n_idx + 17) & noise_mask
            raw_px[i] = 0 if ideal < 0 else (max_dn if ideal > max_dn else ideal)
    else:
        for i in range(npix):
            off_fpn = (inv_alpha * off_low_arr[i] + alpha_q16 * off_high_arr[i] + 32768) >> 16
            off_total = off_fpn + s_map_flat[i]
            ideal = off_total + int(round((gt[i] * 4096.0) / float(gain_q_arr[i])))
            raw_px[i] = 0 if ideal < 0 else (max_dn if ideal > max_dn else ideal)

    # 3. Inject 50 canonical bad pixels + active Blinking (RTS) bad pixels for this frame
    def apply_bp(bp: Dict[str, object]) -> None:
        bx = int(bp["x"])
        by = int(bp["y"])
        idx = by * W + bx
        mode = str(bp["mode"])
        off_fpn = (inv_alpha * off_low_arr[idx] + alpha_q16 * off_high_arr[idx] + 32768) >> 16
        off_total = off_fpn + s_map_flat[idx]
        g_q = gain_q_arr[idx]
        gt_val = gt[idx]

        if mode == "stuck_high":
            raw_dn = max_dn
        elif mode == "stuck_low":
            raw_dn = 0
        elif mode == "mid_stuck":
            mid_target = gt_val + int(spec.bpr_thresh * 0.55)
            raw_dn = max(0, min(max_dn, off_total + (mid_target * 4096) // g_q))
        elif mode == "pos_spike_4x":
            spike_target = gt_val + 4 * spec.bpr_thresh + (spec.bpr_thresh // 2)
            raw_dn = max(0, min(max_dn, off_total + (spike_target * 4096) // g_q))
        elif mode == "neg_spike_4x":
            spike_target = max(0, gt_val - (4 * spec.bpr_thresh + (spec.bpr_thresh // 2)))
            raw_dn = max(0, min(max_dn, off_total + (spike_target * 4096) // g_q))
        else:
            raw_dn = raw_px[idx]
        raw_px[idx] = raw_dn

    for bp in canonical_bps:
        apply_bp(bp)

    active_blinking = 0
    for bp in blinking_bps:
        if fidx in bp["active_frames"]:  # type: ignore[operator]
            apply_bp(bp)
            active_blinking += 1

    # 4. Run Bit-Exact Fixed-Point Golden Model (NUC -> 3x3 BPR)
    nuc_out, static_masks = gm.run_nuc_golden(
        raw_px=raw_px,
        nuc_words=nuc_words,
        shading_256=shading_256,
        width=W,
        height=H,
        alpha_q16=alpha_q16,
        sensor_14bit=(spec.bit_depth == 14),
        enable_2d_shading=True,
    )
    bpr_out, bpr_stats = gm.run_bpr_golden(
        nuc_px=nuc_out,
        static_masks=static_masks,
        width=W,
        height=H,
        bpr_dynamic_thresh=spec.bpr_thresh,
    )

    # 5. Per-frame verification metrics (Blackbody uniformity + stripe 0-FP check)
    bb_x0, bb_y0, bb_x1, bb_y1 = regions["uniform_blackbody_roi"]
    st_x0, st_y0, st_x1, st_y1 = regions["high_freq_stripe_roi"]

    bb_raw_std = gm.compute_roi_std(raw_px, W, bb_x0, bb_y0, bb_x1, bb_y1)
    bb_nuc_std = gm.compute_roi_std(nuc_out, W, bb_x0, bb_y0, bb_x1, bb_y1)
    bb_bpr_std = gm.compute_roi_std(bpr_out, W, bb_x0, bb_y0, bb_x1, bb_y1)

    stripe_fp = 0
    for y in range(st_y0, st_y1 + 1):
        base_r = y * W
        for x in range(st_x0, st_x1 + 1):
            if bpr_out[base_r + x] != nuc_out[base_r + x]:
                stripe_fp += 1

    raw_bytes = struct.pack(f"<{npix}H", *raw_px)
    nuc_bytes = struct.pack(f"<{npix}H", *nuc_out)
    bpr_bytes = struct.pack(f"<{npix}H", *bpr_out)

    metrics = {
        "frame": fidx,
        "alpha_q16": alpha_q16,
        "active_blinking_bp": active_blinking,
        "bpr_total_replaced": bpr_stats["total_replaced"],
        "bpr_static_replaced": bpr_stats["static_replaced"],
        "bpr_dynamic_replaced": bpr_stats["dynamic_replaced"],
        "bb_raw_std_dn": round(bb_raw_std, 2),
        "bb_post_nuc_only_std_dn": round(bb_nuc_std, 2),
        "bb_post_nuc_bpr_std_dn": round(bb_bpr_std, 3),
        "stripe_false_positives": stripe_fp,
    }
    return fidx, raw_bytes, nuc_bytes, bpr_bytes, metrics


def generate_1s_sequence(
    spec: base_gen.SensorVectorSpec,
    out_root: Path,
    fps: int,
    duration_sec: float,
    temporal_noise: float,
    blinking_count: int,
    workers: int,
    write_frame_hex: bool,
) -> Path:
    t0 = time.perf_counter()
    W, H = spec.width, spec.height
    npix = W * H
    num_frames = max(1, int(round(fps * duration_sec)))

    sensor_tag = "boson" if spec.bit_depth == 16 else "atto"
    out_dir = out_root / f"{sensor_tag}_1s_{fps}fps"
    out_dir.mkdir(parents=True, exist_ok=True)

    print(
        f"[1s-Gen] Generating {duration_sec:.2f}s IR RAW sequence for {spec.name}\n"
        f"            Geometry={W}x{H} @ {fps}fps ({num_frames} frames), {spec.bit_depth}-bit, "
        f"temporal_noise={temporal_noise:.2f} DN -> {out_dir}"
    )

    rng = random.Random(spec.seed + 1010)

    # 1. Static sensor model: 2D Shading + 1D Gain/Offset FPN + 50 canonical + 12 blinking BPs
    shading_grid = base_gen.build_shading_16x16(spec)
    s_map_2d = base_gen.shading_bilinear_row_tables(shading_grid, W, H)
    s_map_flat = [v for row in s_map_2d for v in row]
    shading_256 = [v for row in shading_grid for v in row]

    static_base, regions = build_static_scene_base(spec)
    canonical_bps = base_gen.build_50_bad_pixels(spec)
    blinking_bps = build_blinking_bad_pixels(spec, canonical_bps, blinking_count, num_frames, rng)

    static_bp_set = {
        (int(bp["x"]), int(bp["y"])) for bp in canonical_bps if int(bp["static_mask"]) == 1
    }

    gain_min_q = int(round(0.88 * 4096))
    gain_max_q = int(round(1.12 * 4096))
    off_min_clamp = 400 if spec.bit_depth == 14 else 1500
    off_max_clamp = spec.max_dn // 2

    gain_q_arr = [0] * npix
    off_low_arr = [0] * npix
    off_high_arr = [0] * npix
    nuc_words = [0] * npix
    nuc_bin = bytearray(npix * 8)

    for y in range(H):
        row_noise_low = rng.gauss(0.0, spec.row_fpn_std)
        row_noise_high = row_noise_low * 1.08 + rng.gauss(0.0, spec.row_fpn_std * 0.25)
        row_off = y * W
        for x in range(W):
            idx = row_off + x
            g_float = max(0.88, min(1.12, rng.gauss(1.0, 0.042)))
            gain_q = max(gain_min_q, min(gain_max_q, int(round(g_float * 4096.0))))

            pix_fpn = rng.gauss(0.0, spec.pix_fpn_std)
            drift_fpn = rng.gauss(0.0, spec.pix_fpn_std * 0.18)
            off_low = max(off_min_clamp, min(off_max_clamp, int(round(spec.off_low_mean + row_noise_low + pix_fpn))))
            off_high = max(
                off_min_clamp,
                min(off_max_clamp, int(round(spec.off_high_mean + row_noise_high + pix_fpn * 1.05 + drift_fpn))),
            )

            s_mask = 1 if (x, y) in static_bp_set else 0
            w64 = base_gen.pack_nuc_word64(gain_q, off_low, off_high, s_mask)

            gain_q_arr[idx] = gain_q
            off_low_arr[idx] = off_low
            off_high_arr[idx] = off_high
            nuc_words[idx] = w64
            struct.pack_into("<Q", nuc_bin, idx * 8, w64)

    # Write static calibration tables (same format as existing vectors/ directories)
    (out_dir / "nuc_table_64b.bin").write_bytes(nuc_bin)
    (out_dir / "nuc_table_64b.hex").write_text(
        "".join(f"{w:016X}\n" for w in nuc_words), encoding="ascii"
    )

    shad_bin = bytearray(256 * 2)
    for k, sv in enumerate(shading_256):
        struct.pack_into("<h", shad_bin, k * 2, sv)
    (out_dir / "shading_16x16.bin").write_bytes(shad_bin)
    (out_dir / "shading_16x16.hex").write_text(
        "".join(f"{(sv & 0xFFFF):04X}\n" for sv in shading_256), encoding="ascii"
    )

    # 2. Per-frame shutterless FPA thermal drift trajectory (alpha_q16 sweep across 1.0 second)
    alpha_start = 16384 if spec.bit_depth == 16 else 20480
    alpha_end = 49152 if spec.bit_depth == 16 else 53248
    frame_alphas = [
        int(round(alpha_start + (alpha_end - alpha_start) * (f / float(max(1, num_frames - 1)))))
        for f in range(num_frames)
    ]
    (out_dir / "frame_alpha_q16.hex").write_text(
        "".join(f"{a:04X}\n" for a in frame_alphas), encoding="ascii"
    )

    # 3. Precompute fast Gaussian temporal noise LUT
    lut_size = 65536
    if temporal_noise > 0.0:
        noise_lut = [int(round(rng.gauss(0.0, temporal_noise))) for _ in range(lut_size)]
    else:
        noise_lut = [0] * lut_size

    worker_ctx = {
        "spec": spec,
        "static_base": static_base,
        "nuc_words": nuc_words,
        "gain_q_arr": gain_q_arr,
        "off_low_arr": off_low_arr,
        "off_high_arr": off_high_arr,
        "s_map_flat": s_map_flat,
        "shading_256": shading_256,
        "canonical_bps": canonical_bps,
        "blinking_bps": blinking_bps,
        "regions": regions,
        "num_frames": num_frames,
        "temporal_noise": temporal_noise,
        "noise_lut": noise_lut,
        "seed": spec.seed + 1010,
    }

    tasks = [(f, frame_alphas[f]) for f in range(num_frames)]
    frame_metrics: List[Dict[str, object]] = []
    snap_indices = {0, num_frames // 2, num_frames - 1}

    raw_seq_path = out_dir / "sensor_raw_1s.raw"
    nuc_seq_path = out_dir / "golden_nuc_only_1s.raw"
    bpr_seq_path = out_dir / "golden_bpr_1s.raw"
    hex_dir = out_dir / "frames_hex"
    if write_frame_hex:
        hex_dir.mkdir(parents=True, exist_ok=True)

    with raw_seq_path.open("wb") as f_raw, nuc_seq_path.open("wb") as f_nuc, bpr_seq_path.open("wb") as f_bpr:
        if workers <= 1:
            _init_worker(worker_ctx)
            results_iter = map(_process_single_frame, tasks)
            for fidx, raw_b, nuc_b, bpr_b, met in results_iter:
                f_raw.write(raw_b)
                f_nuc.write(nuc_b)
                f_bpr.write(bpr_b)
                frame_metrics.append(met)
                if fidx in snap_indices:
                    (out_dir / f"frame_{fidx:03d}_raw.raw").write_bytes(raw_b)
                    (out_dir / f"frame_{fidx:03d}_golden_bpr.raw").write_bytes(bpr_b)
                if write_frame_hex:
                    px = struct.unpack(f"<{npix}H", raw_b)
                    (hex_dir / f"frame_{fidx:03d}.hex").write_text(
                        "".join(f"{v:04X}\n" for v in px), encoding="ascii"
                    )
        else:
            with concurrent.futures.ProcessPoolExecutor(
                max_workers=workers, initializer=_init_worker, initargs=(worker_ctx,)
            ) as pool:
                for fidx, raw_b, nuc_b, bpr_b, met in pool.map(_process_single_frame, tasks):
                    f_raw.write(raw_b)
                    f_nuc.write(nuc_b)
                    f_bpr.write(bpr_b)
                    frame_metrics.append(met)
                    if fidx in snap_indices:
                        (out_dir / f"frame_{fidx:03d}_raw.raw").write_bytes(raw_b)
                        (out_dir / f"frame_{fidx:03d}_golden_bpr.raw").write_bytes(bpr_b)
                    if write_frame_hex:
                        px = struct.unpack(f"<{npix}H", raw_b)
                        (hex_dir / f"frame_{fidx:03d}.hex").write_text(
                            "".join(f"{v:04X}\n" for v in px), encoding="ascii"
                        )

    total_stripe_fp = sum(int(m["stripe_false_positives"]) for m in frame_metrics)
    avg_raw_std = sum(float(m["bb_raw_std_dn"]) for m in frame_metrics) / len(frame_metrics)
    avg_bpr_std = sum(float(m["bb_post_nuc_bpr_std_dn"]) for m in frame_metrics) / len(frame_metrics)

    manifest = {
        "testcase": "1s_continuous_ir_raw_nuc_bpr",
        "sensor_name": spec.name,
        "width": W,
        "height": H,
        "bit_depth": spec.bit_depth,
        "max_dn": spec.max_dn,
        "fps": fps,
        "duration_sec": duration_sec,
        "num_frames": num_frames,
        "bpr_dynamic_thresh": spec.bpr_thresh,
        "temporal_noise_sigma_dn": temporal_noise,
        "alpha_q16_range": [alpha_start, alpha_end],
        "canonical_bad_pixel_count": len(canonical_bps),
        "blinking_bad_pixel_count": len(blinking_bps),
        "summary_metrics": {
            "avg_blackbody_raw_std_dn": round(avg_raw_std, 2),
            "avg_blackbody_post_nuc_bpr_std_dn": round(avg_bpr_std, 3),
            "total_stripe_false_positives_across_1s": total_stripe_fp,
        },
        "files": {
            "sensor_raw_1s": "sensor_raw_1s.raw",
            "golden_bpr_1s": "golden_bpr_1s.raw",
            "nuc_table_64b_bin": "nuc_table_64b.bin",
            "nuc_table_64b_hex": "nuc_table_64b.hex",
            "shading_16x16_bin": "shading_16x16.bin",
            "shading_16x16_hex": "shading_16x16.hex",
            "frame_alpha_q16_hex": "frame_alpha_q16.hex",
        },
        "canonical_bad_pixels": canonical_bps,
        "blinking_bad_pixels": blinking_bps,
        "per_frame_metrics": frame_metrics,
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    elapsed = time.perf_counter() - t0
    print(
        f"[1s-Gen] Done in {elapsed:.2f}s ({num_frames} frames, {num_frames * npix:,} pixels)\n"
        f"         Avg Blackbody Std: RAW={avg_raw_std:.2f} DN -> Post-NUC+BPR={avg_bpr_std:.3f} DN\n"
        f"         Bad Pixels: {len(canonical_bps)} canonical + {len(blinking_bps)} blinking RTS | "
        f"Stripe False Positives (all {num_frames} frames): {total_stripe_fp}"
    )
    return out_dir


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate 1-second continuous IR RAW sequence for Verilog NUC & BPR verification."
    )
    parser.add_argument(
        "--sensor",
        choices=("boson", "atto", "both"),
        default="boson",
        help="Target IR sensor preset: boson (640x512 16b), atto (640x480 14b), or both (default: boson)",
    )
    parser.add_argument("--fps", type=int, default=60, help="Frame rate in Hz (default: 60)")
    parser.add_argument("--duration", type=float, default=1.0, help="Sequence duration in seconds (default: 1.0)")
    parser.add_argument(
        "--temporal-noise",
        type=float,
        default=-1.0,
        help="Temporal readout noise std dev in DN (-1 = auto: 4.0 DN for Boson+, 1.0 DN for ATTO; 0 = noiseless)",
    )
    parser.add_argument(
        "--blinking-count",
        type=int,
        default=12,
        help="Number of extra Blinking/RTS dynamic bad pixels (default: 12)",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=min(6, os.cpu_count() or 1),
        help="Parallel worker processes (default: up to 6)",
    )
    parser.add_argument(
        "--write-frame-hex",
        action="store_true",
        help="Also write per-frame ASCII HEX files under frames_hex/ (in addition to sensor_raw_1s.raw)",
    )
    parser.add_argument(
        "--out-root",
        type=Path,
        default=Path("vectors"),
        help="Output root directory (default: vectors/)",
    )
    args = parser.parse_args()

    specs = []
    if args.sensor in ("boson", "both"):
        specs.append(base_gen.BOSON_SPEC)
    if args.sensor in ("atto", "both"):
        specs.append(base_gen.ATTO_SPEC)

    for spec in specs:
        tnoise = (
            (4.0 if spec.bit_depth == 16 else 1.0)
            if args.temporal_noise < 0.0
            else args.temporal_noise
        )
        generate_1s_sequence(
            spec=spec,
            out_root=args.out_root,
            fps=args.fps,
            duration_sec=args.duration,
            temporal_noise=tnoise,
            blinking_count=args.blinking_count,
            workers=args.workers,
            write_frame_hex=args.write_frame_hex,
        )


if __name__ == "__main__":
    main()

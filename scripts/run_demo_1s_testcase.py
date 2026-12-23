#!/usr/bin/env python3
"""
LWIR Shutterless FPGA (Demo / Compiled-Core) — 1-Second Continuous IR RAW Testcase Runner

Runs a continuous 1.0-second multi-frame IR RAW sequence (default 60 frames @ 60 Hz) directly
through the full-chip IP-protected compiled `lwir_fpga_top` + `lib/liblwir_fpga_core_lib.{a,so}`
(Sensor RX async FIFO -> DDR3 MIG Port 0 NUC fetch -> 1D+2D NUC -> 3x3 BPR), exercising live
per-frame STM32 QSPI `NUC_ALPHA_Q16` shadow updates and optional hardware `BPR_EN` bypass.

Supports Verilator (default), Synopsys VCS (with FSDB), and Cadence NC-Verilog.

Examples:
  # Default: Boson+ 640 (640x512 @ 60fps, 16-bit, BPR=ON) via Verilator
  python3 scripts/run_demo_1s_testcase.py

  # Both Boson+ & ATTO, BPR=ON, render Ironbow + Grayscale animations (Clean + 62 BP Markers + 6x Zoom)
  python3 scripts/run_demo_1s_testcase.py --sensor both --render-anim --colormap both

  # Hardware BPR=OFF (NUC-Only bypass via reg 0x000200[0]=0) comparison test
  python3 scripts/run_demo_1s_testcase.py --sensor both --bpr-off --skip-gen --render-anim --colormap both
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import run_demo_verify as dv

DEMO_ROOT = dv.DEMO_ROOT
SIM_OUT = dv.SIM_OUT

SENSOR_CONFIGS = {
    "boson": {
        "label": "FLIR Boson+ 640 (640x512, 16b)",
        "height": 512,
        "sensor_14b": 0,
        "bpr_thresh": 1500,
    },
    "atto": {
        "label": "Lynred ATTO640D-04+ (640x480, 14b)",
        "height": 480,
        "sensor_14b": 1,
        "bpr_thresh": 500,
    },
}


def build_demo_1s_compile_cmd(
    sim: str,
    build_root: Path,
    dump_wave: bool = False,
    wave_format: str = "fst",
    verdi_home: str | None = None,
) -> tuple[list[str], list[str], dict[str, str] | None]:
    """Reuse run_demo_verify's compiled-core linking flags for tb_lwir_fpga_top_1s_sequence."""
    compile_cmd, run_prefix, sim_env = dv.build_compile_cmd(
        sim=sim,
        build_root=build_root,
        target_name="obj_demo_fpga_top_1s",
        dump_wave=dump_wave,
        wave_format=wave_format,
        verdi_home=verdi_home,
    )
    # Swap testbench file & top-module name cleanly while preserving all DPI/lib/VCS/NC flags
    compile_cmd = [
        tok.replace("tb_lwir_fpga_top_verify.v", "tb_lwir_fpga_top_1s_sequence.v")
           .replace("tb_lwir_fpga_top_verify", "tb_lwir_fpga_top_1s_sequence")
        for tok in compile_cmd
    ]
    run_prefix = [
        tok.replace("tb_lwir_fpga_top_verify", "tb_lwir_fpga_top_1s_sequence")
        for tok in run_prefix
    ]
    return compile_cmd, run_prefix, sim_env


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="LWIR Demo — Full-Chip Compiled-Core 1-Second IR RAW Testcase Runner"
    )
    parser.add_argument(
        "--sim",
        "--simulator",
        dest="sim",
        choices=dv.SIM_CHOICES,
        default="verilator",
        help="RTL simulator backend: verilator (default), ncverilog, or vcs",
    )
    parser.add_argument(
        "--sensor",
        choices=("boson", "atto", "both"),
        default="boson",
        help="Sensor preset: boson (640x512 16b), atto (640x480 14b), or both (default: boson)",
    )
    parser.add_argument("--fps", type=int, default=60, help="Frame rate in Hz (default: 60)")
    parser.add_argument("--duration", type=float, default=1.0, help="Duration in seconds (default: 1.0)")
    parser.add_argument(
        "--temporal-noise",
        type=float,
        default=-1.0,
        help="Temporal noise std dev in DN (-1 = auto: 4.0 DN Boson+, 1.0 DN ATTO; 0 = noiseless)",
    )
    parser.add_argument(
        "--bpr-off",
        action="store_true",
        help="Disable hardware 3x3 BPR (reg 0x000200[0]=0, NUC-only bypass) & verify vs golden_nuc_only_1s.raw",
    )
    parser.add_argument(
        "--skip-gen",
        action="store_true",
        help="Skip vector generation if vectors/*_1s_* already exists",
    )
    parser.add_argument(
        "--save-out-raw",
        action="store_true",
        help="Save full 1-second compiled-core output .raw to sim_out/",
    )
    parser.add_argument(
        "--render-anim",
        action="store_true",
        help="Render 1-second side-by-side animations (Clean + 62 BP Markers + 6x Zoom Sheet) into sim_out/",
    )
    parser.add_argument(
        "--colormap",
        choices=("ironbow", "gray", "both"),
        default="ironbow",
        help="Animation colormap when --render-anim is set (default: ironbow)",
    )
    parser.add_argument(
        "--dump-wave",
        action="store_true",
        help="Dump lwir_fpga_top waveforms (top/core boundary signals; internal core is protected)",
    )
    parser.add_argument(
        "--wave-format",
        choices=("fst", "vcd", "fsdb"),
        default=None,
        help="Waveform format when --dump-wave is set",
    )
    parser.add_argument(
        "--verdi-home",
        default=None,
        help="Optional Verdi/Novas installation path for VCS FSDB PLI",
    )
    args = parser.parse_args(argv)

    if args.wave_format is None:
        args.wave_format = dv.DEFAULT_WAVE_FORMAT[args.sim]
    elif args.wave_format not in dv.SUPPORTED_WAVE_FORMATS[args.sim]:
        supported = ", ".join(dv.SUPPORTED_WAVE_FORMATS[args.sim])
        parser.error(f"--wave-format {args.wave_format} is not supported with --sim {args.sim} (supported: {supported})")

    if shutil.which(args.sim) is None:
        print(f"[ERROR] Simulator '{args.sim}' not found in PATH.")
        sys.exit(127)

    required_artifacts = [dv.CORE_LIB_SV, dv.CORE_LIB_A if args.sim == "verilator" else dv.CORE_LIB_SO]
    for art in required_artifacts:
        if not (DEMO_ROOT / art).is_file():
            print(f"[ERROR] Missing compiled core artifact: {DEMO_ROOT / art}")
            sys.exit(1)

    SIM_OUT.mkdir(parents=True, exist_ok=True)
    num_frames = max(1, int(round(args.fps * args.duration)))

    # 1. Generate 1-second IR RAW vector sequence & bit-exact Python Golden
    if not args.skip_gen:
        dv.run_cmd(
            [
                "python3",
                "scripts/gen_ir_raw_1s_testcase.py",
                "--sensor",
                args.sensor,
                "--fps",
                str(args.fps),
                "--duration",
                str(args.duration),
                "--temporal-noise",
                str(args.temporal_noise),
                "--out-root",
                "vectors",
            ],
            f"1. Generate Demo 1-Second IR RAW Vectors ({args.sensor}, {num_frames} frames)",
        )

    # 2. Compile Full-Chip 1-Second Testbench against Pre-Compiled lwir_fpga_core_lib
    build_root = Path(f"/tmp/lwir_demo_{args.sim}_build")
    compile_cmd, run_prefix, sim_env = build_demo_1s_compile_cmd(
        sim=args.sim,
        build_root=build_root,
        dump_wave=args.dump_wave,
        wave_format=args.wave_format,
        verdi_home=args.verdi_home,
    )
    dv.run_cmd(
        compile_cmd,
        f"2. Compile Demo Full-Chip 1-Second Testbench ({args.sim}, Compiled lwir_fpga_core_lib)",
        env=sim_env,
    )

    sensors = ["boson", "atto"] if args.sensor == "both" else [args.sensor]
    bpr_en = 0 if args.bpr_off else 1
    mode_tag = "bpr_off_" if args.bpr_off else ""
    mode_desc = "NUC-ONLY (BPR=OFF)" if args.bpr_off else "NUC+BPR"

    # 3. Execute Full-Chip 1-Second Simulation & Optional Side-by-Side Animation Export
    for s in sensors:
        cfg = SENSOR_CONFIGS[s]
        vec_rel = f"vectors/{s}_1s_{args.fps}fps"
        snap_rel = f"sim_out/{s}_1s_{mode_tag}rtl"
        out_raw_rel = f"sim_out/{s}_1s_{mode_tag}rtl_{'nuc_only' if args.bpr_off else 'bpr'}.raw"

        sim_cmd = run_prefix + [
            f"+VEC_DIR={vec_rel}",
            f"+HEIGHT={cfg['height']}",
            f"+SENSOR_14B={cfg['sensor_14b']}",
            f"+NUM_FRAMES={num_frames}",
            f"+BPR_EN={bpr_en}",
            f"+BPR_THRESH={cfg['bpr_thresh']}",
            "+CHECK_GOLDEN=1",
            f"+OUT_SNAP_PREFIX={snap_rel}",
        ]
        if args.save_out_raw or args.render_anim:
            sim_cmd.append(f"+OUT_RAW={out_raw_rel}")
        if args.dump_wave:
            sim_cmd.append(f"+WAVE_FILE=sim_out/{s}_1s_{mode_tag}demo.{args.wave_format}")

        dv.run_cmd(
            sim_cmd,
            f"3. Run Demo Full-Chip 1-Second Sim ({args.sim}, {mode_desc}): {cfg['label']} x {num_frames} frames",
            env=sim_env,
            check_sim_output=True,
        )

        if args.render_anim:
            bpr_flag = ["--bpr-off"] if args.bpr_off else []
            cmaps = ["ironbow", "gray"] if args.colormap == "both" else [args.colormap]
            for cmap in cmaps:
                dv.run_cmd(
                    [
                        "python3",
                        "scripts/render_1s_comparison.py",
                        "--vec-dir",
                        vec_rel,
                        "--rtl-raw",
                        out_raw_rel,
                        "--colormap",
                        cmap,
                        "--out-prefix",
                        f"sim_out/{s}_1s_{mode_tag}compare_{cmap}_clean",
                        "--no-mark-bp",
                    ]
                    + bpr_flag,
                    f"4. Render 1-Second Side-by-Side Animation ({mode_desc}, {cmap}, Clean): {cfg['label']}",
                )
                dv.run_cmd(
                    [
                        "python3",
                        "scripts/render_1s_comparison.py",
                        "--vec-dir",
                        vec_rel,
                        "--rtl-raw",
                        out_raw_rel,
                        "--colormap",
                        cmap,
                        "--out-prefix",
                        f"sim_out/{s}_1s_{mode_tag}compare_{cmap}",
                    ]
                    + bpr_flag,
                    f"4. Render 1-Second Side-by-Side Animation ({mode_desc}, {cmap}, 62 BP Markers + Zoom): {cfg['label']}",
                )

    print("\n======================================================================")
    print(f"  DEMO FULL-CHIP 1-SECOND VERIFICATION PASSED ({args.sim}, 0 ERRORS, 0 LSB)!")
    print("======================================================================")


if __name__ == "__main__":
    main()

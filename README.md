# LWIR Shutterless FPGA — Verilator Compiled-Core Demo

Standalone evaluation & full-chip verification repository for the **LWIR Dual-Resolution Uncooled Shutterless FPGA** (`lwir_fpga_top`, targeting Xilinx Artix-7 `XC7A50T-2FGG484I`), supporting both **FLIR Boson+ 640** (`640×512 @ 60 Hz, 16-bit`) and **Lynred ATTO640D-04+** (`640×480 @ 60 Hz, 14-bit`).

In this demo package, **`lwir_fpga_core` and all 21 RTL submodules beneath it (22 Verilog files)** are pre-compiled into an IP-protected **Verilator DPI-C Compiled Module** (`lib/liblwir_fpga_core_lib.{a,so}`), while the Artix-7 top-level wrappers, full-chip testbenches, bit-exact golden model, 1-second IR RAW sequence generator, and visualization/animation scripts remain open for standalone evaluation.

![FLIR Boson+ 640 Raw vs NUC vs RTL BPR (Ironbow)](docs/images/boson_raw_nuc_bpr_ironbow.png)

## Visual Comparison: Raw vs. Compiled-Core Processed Outputs

### 1. Single-Frame Full-Chip Pipeline (`scripts/run_demo_verify.py`)

Running `python3 scripts/run_demo_verify.py` automatically exports labeled **Raw vs. Processed** side-by-side comparison PNGs into `sim_out/` for both sensors (`--no-vis` to skip):

#### FLIR Boson+ 640 (`640×512`, 16-bit) — Sensor Raw → Compiled-Core NUC+BPR → Full-Chip Display Out
![Boson+ 640 Compiled-Core Full-Chip Pipeline Comparison](docs/images/boson_compiled_core_pipeline_ironbow.png)

#### Lynred ATTO640D-04+ (`640×480`, 14-bit) — Sensor Raw → Compiled-Core NUC+BPR → Full-Chip Display Out
![ATTO640D-04+ Compiled-Core Full-Chip Pipeline Comparison](docs/images/atto_full_chip_pipeline_ironbow.png)

### 2. 1-Second Continuous IR RAW Sequence (`scripts/run_demo_1s_testcase.py`)

Evaluates continuous **1.0-second real-time streaming (60 frames @ 60 Hz)** directly through the full-chip compiled-core `lwir_fpga_top` (5 async clocks, DDR3 MIG Port 0 NUC fetch, live mid-frame STM32 Quad-SPI `NUC_ALPHA_Q16` shutterless drift updates, and hardware `BPR_EN` control):

- **Dynamic thermal scene**: moving hot circular target + moving cold rectangular target + slow ambient drift + 128×128 Uniform Blackbody ROI + 3-px vertical stripe bar chart (0 false-positive check) + Gaussian temporal readout noise (4.0 DN Boson+ / 1.0 DN ATTO).
- **62 Bad Pixels**: 50 canonical bad pixels (4 corners, 8 borders, adjacent 2-px cluster `(170,110)–(170,111)`, 18 static, 18 dynamic) + **12 Blinking / RTS dynamic bad pixels** toggling ON/OFF across the 60 frames.
- **Hardware `BPR=ON` vs. `BPR=OFF` ablation** (`reg 0x00_0200[0]`): directly compares 1D+2D NUC-only bypass vs. full NUC + 3×3 BPR across the exact same 1-second input stream.

#### Full-Chip 1-Second Side-by-Side Comparison (Ironbow & Grayscale, 62 Bad Pixels Annotated)
![Boson+ 640 1s Side-by-Side Ironbow with 62 BP Markers](docs/images/boson_1s_bp_annotated_f30.png)

![Boson+ 640 1s Side-by-Side Grayscale with 62 BP Markers](docs/images/boson_1s_compare_gray_bp_annotated_f30.png)

#### Live Lossless Animated Comparisons (Grayscale, 1.0 s, 4×4 Bayer Dithered)
- **BPR=ON (62 Bad Pixel Markers, Lossless WebP)**: ![Boson+ 1s Grayscale BPR=ON Animation](docs/images/boson_1s_compare_gray.webp)
- **BPR=ON (Clean / No Markers)**: [`docs/images/boson_1s_compare_gray_clean.webp`](docs/images/boson_1s_compare_gray_clean.webp)
- **BPR=OFF (NUC-Only Hardware Bypass, 62 Bad Pixel Markers)**: [`docs/images/boson_1s_bpr_off_compare_gray.webp`](docs/images/boson_1s_bpr_off_compare_gray.webp)

#### 6× Pixel-Level Bad Pixel Verification: Hardware `BPR=ON` vs. `BPR=OFF`

| `BPR=ON` (`reg 0x00_0200[0] = 1`: NUC + 3×3 BPR) | `BPR=OFF` (`reg 0x00_0200[0] = 0`: NUC-Only Bypass) |
| :---: | :---: |
| ![6x Zoom BPR ON](docs/images/boson_1s_bp_zoom6x.png) | ![6x Zoom BPR OFF](docs/images/boson_1s_bpr_off_bp_zoom6x.png) |

#### Quantitative 1-Second Full-Chip Compiled-Core Results (60 Frames @ 60 Hz)

| Sensor Preset | Mode (`0x00_0200[0]`) | Total Pixels Verified | Avg Blackbody ROI Std (RAW → Out) | Stripe False Positives (60 Frames) | DDR3 Row-Cross / FIFO Errors | RTL vs. Golden |
| :--- | :--- | ---: | :--- | ---: | :--- | :--- |
| **FLIR Boson+ 640** (`640×512`, 16b) | `BPR=ON` (`1`) | 19,660,800 | 2,382.03 DN → **4.030 DN** | 0 | 0 (`739,525` bursts) | **PASS (0 LSB)** |
| **FLIR Boson+ 640** (`640×512`, 16b) | `BPR=OFF` (`0`) | 19,660,800 | 2,382.03 DN → **547.44 DN** | — (bypassed) | 0 (`739,525` bursts) | **PASS (0 LSB)** |
| **Lynred ATTO640D-04+** (`640×480`, 14b) | `BPR=ON` (`1`) | 18,432,000 | 628.99 DN → **1.069 DN** | 0 | 0 | **PASS (0 LSB)** |
| **Lynred ATTO640D-04+** (`640×480`, 14b) | `BPR=OFF` (`0`) | 18,432,000 | 628.99 DN → **136.98 DN** | — (bypassed) | 0 | **PASS (0 LSB)** |

See [`docs/Simulation_Visual_Showcase.md`](docs/Simulation_Visual_Showcase.md) for additional single-frame grayscale comparisons, 3× pixel-level ROI zoom, and full quantitative metrics (**0 Mismatched Pixels / 0 LSB / 0.000000 RMSE**).

## Directory Layout

- `lib/` — Pre-compiled Verilator `--protect-lib` module encapsulating `lwir_fpga_core` + all 21 submodules (Linux x86_64, Verilator `5.032`):
  - `lwir_fpga_core_lib.sv` — SystemVerilog DPI-C wrapper exposing only the `lwir_fpga_core` boundary ports.
  - `liblwir_fpga_core_lib.a` — Static compiled library (for Verilator static linking).
  - `liblwir_fpga_core_lib.so` — Shared compiled library (for VCS / NC-Verilog / Xcelium `-sv_lib` DPI loading).
- `rtl/` — Open Artix-7 top-level wrapper RTL only (0 warnings under `verilator --lint-only -Wall`):
  - `lwir_fpga_top.v`, `lwir_clk_gen.v`, `lwir_mig_ddr3_wrap.v`, `lwir_iobuf_quad.v`
  - `lwir_fpga_core.v` — Thin parameter-preserving Verilog adapter instantiating `lwir_fpga_core_lib`.
- `tb/` — Full-chip self-checking testbenches exercising `lwir_fpga_top` + compiled `lwir_fpga_core`:
  - `tb_lwir_fpga_top_verify.v` — 11-point full-chip regression (5 async clocks, DDR3 MIG, QSPI Flash DMA/Proxy, STM32 QSPI/SPI, Boson+ & ATTO640D, 3DNR, DDE, Histogram, AGC, Display, Soft Reset).
  - `tb_lwir_fpga_top_1s_sequence.v` — 1-second continuous multi-frame streaming testbench (60 frames @ 60 Hz, mid-frame shadow `NUC_ALPHA_Q16` updates, runtime `+BPR_EN=0|1`, 0-LSB check across all frames + DDR3/FIFO telemetry assertions).
- `scripts/` — Standalone verification, sequence generation & animation toolchain:
  - `run_demo_verify.py` — One-command full-chip verification runner (supports `--include-1s` to chain the 1-second sequence suite).
  - `run_demo_1s_testcase.py` — Standalone 1-second continuous IR RAW evaluation runner (`--sensor boson|atto|both`, `--bpr-off`, `--render-anim`, `--colormap ironbow|gray|both`, `--sim verilator|vcs|ncverilog`).
  - `gen_nuc_bpr_vectors.py`, `gen_ir_raw_1s_testcase.py`, `lwir_golden_model.py`, `compare_rtl_vs_python.py`, `view_hex_image.py`, `render_1s_comparison.py`.
- `docs/` — Architecture, simulation visual showcase, and FPGA synthesis/P&R reference reports:
  - [`docs/FPGA_RTL_Architecture.md`](docs/FPGA_RTL_Architecture.md) — Compiled-core DPI-C boundary, clock domains, CDC, DDR3 6-port arbiter, and register map.
  - [`docs/Simulation_Visual_Showcase.md`](docs/Simulation_Visual_Showcase.md) — Raw vs. NUC vs. BPR visual comparisons, 3× ROI zoom, and 0-LSB metrics.
  - [`docs/FPGA_Synth_PnR_Report.md`](docs/FPGA_Synth_PnR_Report.md) — Xilinx Vivado Artix-7 `xc7a50tfgg484-2` Post-Synthesis & Post-Route P&R timing, resource utilization, and power report.

## Quick Start

### Prerequisites
- Linux x86_64 with `python3`, `g++`, `make`, and **Verilator 5.x** (tested on Verilator `5.032`; Synopsys VCS and Cadence NC-Verilog are also supported via `-sv_lib` DPI-C).
- For 1-second side-by-side animations (`--render-anim`): Python `Pillow` (`PIL`). Optional `ffmpeg` enables `--mp4` H.264 output in `scripts/render_1s_comparison.py`.

### 1. Run Base Full-Chip Verification & Single-Frame Visual Comparisons

Test vectors (`vectors/`), simulation outputs (`sim_out/*.hex`), and **Raw vs. Processed comparison PNGs** (`sim_out/*.png`) are automatically generated on run:

```bash
# Default (Verilator static linking + Stage 4 Raw vs. Processed PNG export)
python3 scripts/run_demo_verify.py

# Skip PNG export if only running regression checks
python3 scripts/run_demo_verify.py --no-vis

# With FST waveform dump (top-level & core boundary signals; internal core is protected)
python3 scripts/run_demo_verify.py --dump-wave

# Synopsys VCS / Cadence NC-Verilog (dynamic DPI-C loading of lib/liblwir_fpga_core_lib.so)
python3 scripts/run_demo_verify.py --sim vcs --dump-wave --wave-format fsdb
python3 scripts/run_demo_verify.py --sim ncverilog
```

Auto-generated single-frame comparison PNGs in `sim_out/`:
- `boson_raw_bpr_disp_ironbow.png` — 3-panel Boson+ 640 Raw → Compiled-Core NUC+BPR → Full-Chip Display (Ironbow)
- `boson_raw_vs_bpr_gray.png` — 2-panel Boson+ 640 Raw vs. Compiled-Core NUC+BPR (Grayscale)
- `atto_raw_bpr_disp_ironbow.png` — 3-panel ATTO640D-04+ Raw → Compiled-Core NUC+BPR → Full-Chip Display (Ironbow)
- `atto_raw_vs_bpr_gray.png` — 2-panel ATTO640D-04+ Raw vs. Compiled-Core NUC+BPR (Grayscale)

### 2. Run 1-Second Continuous IR RAW Evaluation (`BPR=ON` & `BPR=OFF` + Animations)

> **Runtime note**: Full 1.0-second (60 frames @ 60 Hz) full-chip 5-clock compiled-core simulation takes ~5 min per sensor/mode in Verilator (`~19.66M` pixels + `~740k` DDR3 MIG bursts). Pass `--duration 0.1` (6 frames, ~30 s) for a quick smoke check.

```bash
# Full 1.0s (60 frames) Boson+ 640 with BPR=ON + Ironbow & Grayscale animations (Clean + 62 BP Markers + 6x Zoom)
python3 scripts/run_demo_1s_testcase.py --sensor boson --render-anim --colormap both

# Hardware BPR=OFF (NUC-Only bypass via reg 0x000200[0]=0) on the exact same 1s dataset
python3 scripts/run_demo_1s_testcase.py --sensor boson --bpr-off --skip-gen --render-anim --colormap both

# Evaluate both Boson+ 640 (16-bit) and ATTO640D-04+ (14-bit) together
python3 scripts/run_demo_1s_testcase.py --sensor both --render-anim --colormap both

# Quick 6-frame (0.1s) smoke evaluation
python3 scripts/run_demo_1s_testcase.py --sensor boson --duration 0.1 --render-anim --colormap both

# Run the entire suite (Base Full-Chip + 1-Second Continuous Sequence BPR=ON & BPR=OFF) in one command
python3 scripts/run_demo_verify.py --include-1s

# Synopsys VCS / Cadence NC-Verilog support (dynamic DPI-C loading)
python3 scripts/run_demo_1s_testcase.py --sim vcs --sensor boson --duration 0.1 --dump-wave
python3 scripts/run_demo_1s_testcase.py --sim ncverilog --sensor boson --duration 0.1
```

Auto-generated 1-second outputs in `sim_out/` (for `<sensor>` in `boson|atto`, `<cmap>` in `ironbow|gray`, and optional `bpr_off_` prefix):
- `<sensor>_1s_[bpr_off_]compare_<cmap>_clean.{webp,gif}` — 60 fps WebP & 30 fps GIF side-by-side animations (clean, unobstructed)
- `<sensor>_1s_[bpr_off_]compare_<cmap>.{webp,gif}` — 60 fps WebP & 30 fps GIF with 62 color-coded hollow Bad Pixel reticles (Green = Static, Cyan = Dynamic, Yellow = Active Blinking RTS)
- `<sensor>_1s_[bpr_off_]compare_<cmap>_bp_annotated_f30.png` — Mid-frame annotated side-by-side still PNG
- `<sensor>_1s_[bpr_off_]compare_<cmap>_bp_zoom6x.png` — 6× pixel-level zoom sheet (Corner, 2-px Cluster, Hot Target Center, Active Blinking RTS)

### 3. Custom Multi-Panel Visualization (`scripts/view_hex_image.py`)

```bash
# 3-panel Raw vs. BPR vs. Display comparison (zero external dependencies)
python3 scripts/view_hex_image.py vectors/boson_640x512_16b/sensor_raw.hex \
    --compare sim_out/top_boson_bpr.hex sim_out/top_boson_disp.hex \
    --labels "1. SENSOR RAW" "2. COMPILED-CORE BPR" "3. DISPLAY OUT" \
    --colormap ironbow --out sim_out/custom_compare.png --open
```

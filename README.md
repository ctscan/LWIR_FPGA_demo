# LWIR Shutterless FPGA — Verilator Compiled-Core Demo

Standalone evaluation & full-chip verification repository for the **LWIR Dual-Resolution Uncooled Shutterless FPGA** (`lwir_fpga_top`, targeting Xilinx Artix-7 `XC7A50T-2FGG484I`), supporting both **FLIR Boson+ 640** (`640×512 @ 60 Hz, 16-bit`) and **Lynred ATTO640D-04+** (`640×480 @ 60 Hz, 14-bit`).

In this demo package, **`lwir_fpga_core` and all 21 RTL submodules beneath it (22 Verilog files)** are pre-compiled into an IP-protected **Verilator DPI-C Compiled Module** (`lib/liblwir_fpga_core_lib.{a,so}`), while the Artix-7 top-level wrappers, full-chip testbench, bit-exact golden model, and verification scripts remain open for standalone simulation.

![FLIR Boson+ 640 Raw vs NUC vs RTL BPR (Ironbow)](docs/images/boson_raw_nuc_bpr_ironbow.png)

## Visual Comparison: Raw vs. Compiled-Core Processed Outputs

Running `python3 scripts/run_demo_verify.py` automatically exports labeled **Raw vs. Processed** side-by-side comparison PNGs into `sim_out/` for both sensors (`--no-vis` to skip):

### FLIR Boson+ 640 (`640×512`, 16-bit) — Sensor Raw → Compiled-Core NUC+BPR → Full-Chip Display Out
![Boson+ 640 Compiled-Core Full-Chip Pipeline Comparison](docs/images/boson_compiled_core_pipeline_ironbow.png)

### Lynred ATTO640D-04+ (`640×480`, 14-bit) — Sensor Raw → Compiled-Core NUC+BPR → Full-Chip Display Out
![ATTO640D-04+ Compiled-Core Full-Chip Pipeline Comparison](docs/images/atto_full_chip_pipeline_ironbow.png)

See [`docs/Simulation_Visual_Showcase.md`](docs/Simulation_Visual_Showcase.md) for grayscale comparisons, 3× pixel-level ROI bad-pixel zoom, and full quantitative metrics (**0 Mismatched Pixels / 0 LSB / 0.000000 RMSE**).

## Directory Layout

- `lib/` — Pre-compiled Verilator `--protect-lib` module encapsulating `lwir_fpga_core` + all 21 submodules (Linux x86_64, Verilator `5.032`):
  - `lwir_fpga_core_lib.sv` — SystemVerilog DPI-C wrapper exposing only the `lwir_fpga_core` boundary ports.
  - `liblwir_fpga_core_lib.a` — Static compiled library (for Verilator static linking).
  - `liblwir_fpga_core_lib.so` — Shared compiled library (for VCS / NC-Verilog / Xcelium `-sv_lib` DPI loading).
- `rtl/` — Open Artix-7 top-level wrapper RTL only (0 warnings under `verilator --lint-only -Wall`):
  - `lwir_fpga_top.v`, `lwir_clk_gen.v`, `lwir_mig_ddr3_wrap.v`, `lwir_iobuf_quad.v`
  - `lwir_fpga_core.v` — Thin parameter-preserving Verilog adapter instantiating `lwir_fpga_core_lib`.
- `tb/` — Full-chip self-checking testbench (`tb_lwir_fpga_top_verify.v`) exercising `lwir_fpga_top` + compiled `lwir_fpga_core` across 5 asynchronous clocks, DDR3 MIG, QSPI Flash, STM32 QSPI/SPI, Boson+ 640 / ATTO640D-04+ sensors, and Display output.
- `scripts/` — Standalone verification & visualization toolchain:
  - `run_demo_verify.py` — One-command verification runner (Lint + Auto-generate Vectors & Golden Model + Full-Chip Compiled-Core Simulation + 0-LSB Comparator).
  - `gen_nuc_bpr_vectors.py`, `lwir_golden_model.py`, `compare_rtl_vs_python.py`, `view_hex_image.py`.
- `docs/` — Architecture, simulation visual showcase, and FPGA synthesis/P&R reference reports:
  - [`docs/FPGA_RTL_Architecture.md`](docs/FPGA_RTL_Architecture.md) — Compiled-core DPI-C boundary, clock domains, CDC, DDR3 6-port arbiter, and register map.
  - [`docs/Simulation_Visual_Showcase.md`](docs/Simulation_Visual_Showcase.md) — Raw vs. NUC vs. BPR visual comparisons, 3× ROI zoom, and 0-LSB metrics.
  - [`docs/FPGA_Synth_PnR_Report.md`](docs/FPGA_Synth_PnR_Report.md) — Xilinx Vivado Artix-7 `xc7a50tfgg484-2` Post-Synthesis & Post-Route P&R timing, resource utilization, and power report.

## Quick Start

### Prerequisites
- Linux x86_64 with `python3`, `g++`, `make`, and **Verilator 5.x** (tested on Verilator `5.032`; Synopsys VCS and Cadence NC-Verilog are also supported via `-sv_lib` DPI-C).

### 1. Run Full-Chip Verification & Auto-Export Visual Comparisons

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

Auto-generated comparison PNGs in `sim_out/`:
- `boson_raw_bpr_disp_ironbow.png` — 3-panel Boson+ 640 Raw → Compiled-Core NUC+BPR → Full-Chip Display (Ironbow)
- `boson_raw_vs_bpr_gray.png` — 2-panel Boson+ 640 Raw vs. Compiled-Core NUC+BPR (Grayscale)
- `atto_raw_bpr_disp_ironbow.png` — 3-panel ATTO640D-04+ Raw → Compiled-Core NUC+BPR → Full-Chip Display (Ironbow)
- `atto_raw_vs_bpr_gray.png` — 2-panel ATTO640D-04+ Raw vs. Compiled-Core NUC+BPR (Grayscale)

### 2. Custom Multi-Panel Visualization (`scripts/view_hex_image.py`)

```bash
# 3-panel Raw vs. BPR vs. Display comparison (zero external dependencies)
python3 scripts/view_hex_image.py vectors/boson_640x512_16b/sensor_raw.hex \
    --compare sim_out/top_boson_bpr.hex sim_out/top_boson_disp.hex \
    --labels "1. SENSOR RAW" "2. COMPILED-CORE BPR" "3. DISPLAY OUT" \
    --colormap ironbow --out sim_out/custom_compare.png --open
```

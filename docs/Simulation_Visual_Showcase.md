# LWIR Shutterless FPGA (Demo Package) — Compiled-Core Simulation Visual Showcase

This document presents the visual comparisons and quantitative verification metrics of the **LWIR Dual-Resolution Uncooled Shutterless FPGA — Demo Package** (Target Device: Xilinx Artix-7 `XC7A50T-2FGG484I`) under the **Verilator Compiled Module** simulation flow (`lwir_fpga_core` and all 21 submodules—22 RTL files in total—pre-compiled into the protected DPI-C library `demo/lib/liblwir_fpga_core_lib.{a,so}`). The progression covers **raw sensor input (Raw Data)** through **2D Lens Shading Correction + Dual-Table Non-Uniformity Correction (2D Shading + Dual-Table NUC)**, **3×3 Static + Dynamic Bad Pixel Replacement (BPR)**, and **full-chip display output (Full-Chip `lwir_fpga_top` + Compiled `lwir_fpga_core`)**.

All full-chip simulation outputs are executed via the standalone verification script [`scripts/run_demo_verify.py`](../scripts/run_demo_verify.py) linked directly against the pre-compiled core module (**without exposing the internal Verilog source code of `lwir_fpga_core`**), achieving **0 Mismatched Pixels / 0 LSB Error / 0.000000 RMSE** against the Python bit-exact golden model (supporting Verilator static linking as well as Synopsys VCS and Cadence NC-Verilog dynamic DPI-C loading).

---

## Processing Pipeline & Compiled-Core Boundary Overview

```mermaid
flowchart LR
    RAW["1. Sensor Raw<br/>(FPN + 2D Shading + 50 Bad Px)"]
    subgraph CORE["Verilator Compiled Module (liblwir_fpga_core_lib.{a,so})"]
        SHD["2D Bilinear Shading<br/>(16x16)"]
        NUC["Dual-Table Shutterless NUC<br/>(Q0.16 alpha)"]
        BPR["3x3 Static + Dynamic BPR"]
        ISP["3DNR → 5x5 DDE →<br/>Histogram AGC → OSD"]
        SHD --> NUC --> BPR --> ISP
    end
    DISP["Full-Chip Display Out<br/>(lwir_fpga_top disp_px)"]

    RAW --> SHD
    ISP --> DISP
```

The test image incorporates five purpose-built thermal feature regions to jointly evaluate uniformity correction accuracy and edge preservation:
- **Horizontal Background Temperature Gradient**: A smooth left-to-right gradient verifying NUC precision and bad-pixel interpolation accuracy at all four corners.
- **Top-Left Uniform Blackbody ROI (`128×128`)**: Constant theoretical value (Boson+ `23,000 DN` / ATTO640D `5,800 DN`), containing **12 injected bad pixels** (including an adjacent bad-pixel pair, `mid_stuck` static bad pixels, and dynamic spike bad pixels).
- **Top-Right High-Frequency Vertical Stripe ROI (`156×112`)**: High-contrast vertical stripes (amplitude at `2.5×–3×` the BPR dynamic threshold) verifying that 3×3 dynamic BPR **does not false-trigger on or blur real thermal edges**.
- **Center High-Temperature Circular Target** and **Bottom-Right Low-Temperature Rectangular Target**: Verify NUC linearity and saturation handling across a wide dynamic range.

---

## 1. FLIR Boson+ 640 (`640×512`, 16-bit) — Raw vs. NUC vs. Compiled-Core BPR

> Configuration: `alpha = 0.375` (`Q0.16 = 24576`), `BPR Dynamic Threshold = 1500 DN`, full frame `327,680 pixels`, `50` injected bad pixels (`28` Static + `22` Dynamic, including corners and borders).

### Ironbow False-Color Comparison

![FLIR Boson+ 640 Raw vs NUC vs RTL BPR (Ironbow)](images/boson_raw_nuc_bpr_ironbow.png)

### Grayscale (White-Hot) Comparison

![FLIR Boson+ 640 Raw vs NUC vs RTL BPR (Grayscale)](images/boson_raw_nuc_bpr_gray.png)

> **Key Visual Takeaways**:
> 1. **Raw → NUC**: Severe pixel fixed-pattern noise (FPN), horizontal row FPN, and 2D lens vignetting (Narcissus shading) are completely eliminated. The non-bad-pixel standard deviation in the top-left blackbody ROI drops sharply from **`2,240.76 DN`** to **`0.12 DN`** (**> 18,600× / 85.4 dB** noise suppression).
> 2. **NUC → Compiled-Core BPR**: Processed through the pre-compiled `liblwir_fpga_core_lib`, all 50 static and dynamic bad pixels across the frame are 100% accurately repaired with **0 LSB difference** compared to full-source RTL simulation. The total blackbody ROI standard deviation drops to **`0.12 DN`**, while the top-right high-frequency stripes remain sharp and undistorted.

---

## 2. Pixel-Level 3× ROI Zoom Comparison

The figure below zooms into two critical ROIs using **3× Nearest-Neighbor interpolation (without smoothing filters)**:

![Boson+ 640 3x Zoom ROI Comparison](images/boson_roi_zoom_comparison.png)

- **ROI A — Uniform Blackbody (`128×128 @ x=64..191, y=64..191`)**:
  - Marks all 12 bad pixels (**Cyan circles = Static Mask bad pixels**, **Yellow circles = Dynamic detected bad pixels**), including the adjacent bad-pixel pair `(170,110)` + `(170,111)` and sub-threshold `mid_stuck` bad pixels `(140,140)` and `(160,175)`.
  - After Compiled-Core BPR, **all 12/12 bad pixels are accurately restored to `23,000 DN`**.
- **ROI B — High-Frequency Vertical Stripes (`128×128 @ x=446..573, y=60..187`)**:
  - Stripe contrast is `4,500 DN` (3× the `1,500 DN` BPR dynamic threshold), with **`0 pixels`** of false triggering on valid pixels.

### Detailed Repair Results for All 12 Bad Pixels in the Uniform Blackbody ROI (Boson+ 640)

| Coordinate `(x, y)` | Type (Static Mask) | Injection Mode | Raw Input (DN) | NUC Output (DN) | Compiled-Core BPR (DN) | Ground Truth (DN) |
| :---: | :---: | :--- | :---: | :---: | :---: | :---: |
| `(170, 110)` | Static (`1`) *(adjacent)* | `stuck_high` | `65535` | `48956` | **`23000`** | `23000` |
| `(170, 111)` | Static (`1`) *(adjacent)* | `stuck_low` | `0` | `0` | **`23000`** | `23000` |
| `(85, 85)` | Static (`1`) | `stuck_high` | `65535` | `51964` | **`23000`** | `23000` |
| `(110, 95)` | Static (`1`) | `stuck_low` | `0` | `0` | **`23000`** | `23000` |
| `(140, 140)` | Static (`1`) *(below dyn. thresh.)* | `mid_stuck` | `37849` | `23825` | **`23000`** | `23000` |
| `(160, 175)` | Static (`1`) *(below dyn. thresh.)* | `mid_stuck` | `38017` | `23824` | **`23000`** | `23000` |
| `(95, 165)` | Static (`1`) | `stuck_high` | `65535` | `47495` | **`23000`** | `23000` |
| `(78, 120)` | Dynamic (`0`) | `pos_spike_4x` | `45091` | `29750` | **`23000`** | `23000` |
| `(125, 120)` | Dynamic (`0`) | `neg_spike_4x` | `31575` | `16249` | **`23000`** | `23000` |
| `(150, 80)` | Dynamic (`0`) | `stuck_high` | `65535` | `46840` | **`23000`** | `23000` |
| `(180, 155)` | Dynamic (`0`) | `stuck_low` | `0` | `0` | **`23000`** | `23000` |
| `(105, 180)` | Dynamic (`0`) | `pos_spike_4x` | `39905` | `29750` | **`23000`** | `23000` |

---

## 3. Lynred ATTO640D-04+ (`640×480`, 14-bit) — Dual-Resolution & Dual-Bit-Depth Verification

The same pre-compiled `liblwir_fpga_core_lib` seamlessly supports **Lynred ATTO640D-04+ (`640×480`, 14-bit zero-extended)** by reconfiguring `V_ACTIVE_CFG` and `SENSOR_SEL` via STM32 QSPI registers:

> Configuration: `alpha = 0.625` (`Q0.16 = 40960`), `BPR Dynamic Threshold = 500 DN`, full frame `307,200 pixels`, `50` injected bad pixels (`28` Static + `22` Dynamic).

![Lynred ATTO640D-04+ Raw vs NUC vs RTL BPR (Ironbow)](images/atto_raw_nuc_bpr_ironbow.png)

---

## 4. Full-Chip End-to-End Pipeline Comparison (`lwir_fpga_top` + Compiled `lwir_fpga_core`)

Under 5 asynchronous clock domains (`25 / 27 / 100 / 50 / 40 MHz` + `mcu_sck`), the demo testbench [`tb/tb_lwir_fpga_top_verify.v`](../tb/tb_lwir_fpga_top_verify.v) runs 11 end-to-end hardware integrity checks across the open-source `lwir_fpga_top` and pre-compiled `lwir_fpga_core_lib`, and automatically generates **Stage 4 three-panel visual comparisons (Raw → Compiled-Core NUC+BPR → Full-Chip Display Out)**:

### FLIR Boson+ 640 (`640×512`, 16-bit) — Full-Chip Compiled-Core 3-Stage Comparison
![Boson+ 640 Compiled-Core Full-Chip Pipeline Comparison](images/boson_compiled_core_pipeline_ironbow.png)

### Lynred ATTO640D-04+ (`640×480`, 14-bit) — Full-Chip Compiled-Core 3-Stage Comparison
![ATTO640D-04+ Compiled-Core Full-Chip Pipeline Comparison](images/atto_full_chip_pipeline_ironbow.png)

### Full-Chip End-to-End Pipeline Analysis (Raw vs. BPR vs. Display Out)
![Full-Chip lwir_fpga_top Pipeline Comparison](images/boson_full_chip_pipeline_ironbow.png)

---

## 5. Quantitative Verification Metrics

| Verification Metric | FLIR Boson+ 640 (`640×512`, 16-bit) | Lynred ATTO640D-04+ (`640×480`, 14-bit) |
| :--- | :---: | :---: |
| **DUT Core Type** | Verilator Compiled Module (`liblwir_fpga_core_lib`) | Verilator Compiled Module (`liblwir_fpga_core_lib`) |
| **Total Active Pixels (Active Frame)** | `327,680 px` | `307,200 px` |
| **NUC Dual-Table Interpolation Weight (`alpha`)** | `0.375` (`Q0.16 = 24576`) | `0.625` (`Q0.16 = 40960`) |
| **BPR Dynamic Detection Threshold** | `1,500 DN` | `500 DN` |
| **Blackbody ROI Std Dev — Raw (All / Non-Bad)** | `2,339.37 DN` / `2,240.76 DN` | `628.44 DN` / `605.07 DN` |
| **Blackbody ROI Std Dev — After NUC (All / Non-Bad)** | `518.57 DN` / `0.12 DN` | `138.28 DN` / `0.08 DN` |
| **Blackbody ROI Std Dev — After Compiled-Core BPR (All)** | **`0.12 DN`** (`22,999..23,001 DN`) | **`0.08 DN`** (`5,799..5,801 DN`) |
| **FPN Suppression Ratio (Raw Non-Bad → BPR)** | **18,673× (`85.4 dB`)** | **7,563× (`77.6 dB`)** |
| **50 Bad Pixels Residual Error vs. GT (NUC → BPR)** | Max `34,149 DN` → **`5 DN`** (Mean `0.58 DN`) | Max `8,705 DN` → **`1 DN`** (Mean `0.14 DN`) |
| **High-Frequency Stripe ROI False-Trigger Count** | **`0 px`** | **`0 px`** |
| **Full-Chip Compiled-Core vs. Python Golden** | **0 Mismatch / 0 LSB / 0.000000 RMSE** | **0 Mismatch / 0 LSB / 0.000000 RMSE** |
| **Full-Chip 11 Hardware Integrity Self-Checks (incl. DDR3 / 3DNR / Disp)** | **11/11 PASS (0 Errors, 0 Row-Cross)** | **11/11 PASS (0 Errors, 0 Row-Cross)** |

---

## 6. Reproducibility

From the project root directory, run the complete end-to-end Compiled-Core simulation, bit-exact verification, and **automatic Stage 4 Raw vs. Processed visual comparison generation** (automatically creates `vectors/` and `sim_out/`, without requiring the 22 internal core RTL source files):

```bash
# Run with Verilator (default: automatically exports sim_out/{boson,atto}_raw_*.png comparisons)
python3 scripts/run_demo_verify.py

# Run verification only, skipping PNG visualization export
python3 scripts/run_demo_verify.py --no-vis

# Dump top-level and core-boundary FST waveforms (internal core signals remain protected)
python3 scripts/run_demo_verify.py --dump-wave

# Run with Synopsys VCS (dynamic DPI-C loading of lib/liblwir_fpga_core_lib.so, FSDB supported)
python3 scripts/run_demo_verify.py --sim vcs --dump-wave --wave-format fsdb

# Run with Cadence NC-Verilog (dynamic DPI-C loading of lib/liblwir_fpga_core_lib.so)
python3 scripts/run_demo_verify.py --sim ncverilog
```

Use the built-in zero-dependency utility `scripts/view_hex_image.py` to generate custom two-panel or three-panel comparisons (with titles and DN range labels):

```bash
# Two-panel side-by-side comparison (Raw vs. Compiled-Core BPR, Grayscale)
python3 scripts/view_hex_image.py vectors/boson_640x512_16b/sensor_raw.hex \
    --compare sim_out/top_boson_bpr.hex \
    --labels "1. SENSOR RAW" "2. COMPILED-CORE NUC+BPR" \
    --colormap gray --out sim_out/boson_raw_vs_bpr_gray.png

# Three-panel side-by-side comparison (Raw → Compiled-Core BPR → Full-Chip Display, Ironbow false color)
python3 scripts/view_hex_image.py vectors/boson_640x512_16b/sensor_raw.hex \
    --compare sim_out/top_boson_bpr.hex sim_out/top_boson_disp.hex \
    --labels "1. SENSOR RAW" "2. COMPILED-CORE NUC+BPR" "3. FULL-CHIP DISPLAY OUT" \
    --colormap ironbow --out sim_out/boson_raw_bpr_disp_ironbow.png --open
```

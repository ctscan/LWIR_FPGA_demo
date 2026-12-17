# LWIR Shutterless FPGA (Demo Package) — Compiled-Core Simulation Visual Showcase

本文件展示 **LWIR Dual-Resolution Uncooled Shutterless FPGA — Demo 封裝版**（目標晶片：Xilinx Artix-7 `XC7A50T-2FGG484I`）在 **Verilator Compiled Module（`lwir_fpga_core` 與底下全部 21 顆子模組共 22 支 RTL 預先編譯為 DPI-C 保護函式庫 `demo/lib/liblwir_fpga_core_lib.{a,so}`）** 模擬流程中，影像從 **原始感測器輸入（Raw Data）** 依序經過 **2D 鏡頭陰影校正 + 雙表非均勻性校正（2D Shading + Dual-Table NUC）**、**3×3 靜態＋動態壞點補償（BPR）**，乃至 **全晶片顯示輸出（Full-Chip `lwir_fpga_top` + Compiled `lwir_fpga_core`）** 的視覺化對照結果與量化驗證數據。

所有全晶片模擬輸出皆透過獨立驗證腳本 [`scripts/run_demo_verify.py`](../scripts/run_demo_verify.py) 直接連結預編譯核心模組執行（**無需暴露 `lwir_fpga_core` 內部 Verilog 原始碼**），並與 Python Bit-Exact Golden Model 比對達成 **0 Mismatched Pixels / 0 LSB Error / 0.000000 RMSE**（支援 Verilator 靜態連結以及 Synopsys VCS、Cadence NC-Verilog 動態 DPI-C 載入）。

---

## 處理管線與預編譯核心邊界總覽（Compiled-Core Pipeline）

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

測試影像包含五個設計好的熱像特徵區域，用以同時考驗均勻性校正與邊緣保留能力：
- **背景水平溫度梯度**：平緩的左右漸層，驗證 NUC 精度與四角落壞點插補誤差。
- **左上角均勻黑體區（Uniform Blackbody ROI, `128×128`）**：理論值恆定（Boson+ `23,000 DN` / ATTO640D `5,800 DN`），內含 **12 顆壞點**（含相鄰壞點對、`mid_stuck` 靜態壞點、動態突波壞點）。
- **右上角高頻垂直條紋區（High-Frequency Stripe ROI, `156×112`）**：高對比垂直條紋（振幅達 BPR 動態門檻的 `2.5×~3×`），驗證 3×3 動態 BPR **不會誤判或模糊真實熱像邊緣**。
- **中央高溫圓形目標** 與 **右下角低溫矩形目標**：驗證大動態範圍下的 NUC 線性度與飽和處理。

---

## 1. FLIR Boson+ 640 (`640×512`, 16-bit) — Raw vs. NUC vs. Compiled-Core BPR

> 參數設定：`alpha = 0.375` (`Q0.16 = 24576`)、`BPR Dynamic Threshold = 1500 DN`、全幅 `327,680 pixels`、注入 `50` 顆壞點（`28` Static + `22` Dynamic，含四角與四邊）。

### Ironbow 偽彩對照

![FLIR Boson+ 640 Raw vs NUC vs RTL BPR (Ironbow)](images/boson_raw_nuc_bpr_ironbow.png)

### Grayscale（White-Hot 灰階）對照

![FLIR Boson+ 640 Raw vs NUC vs RTL BPR (Grayscale)](images/boson_raw_nuc_bpr_gray.png)

> **視覺重點**：
> 1. **Raw → NUC**：強烈的像素固定圖案雜訊（FPN）、水平條紋雜訊（Row FPN）與 2D 鏡頭漸暈（Narcissus Shading）被完全消除，左上黑體區非壞點標準差從 **`2,240.76 DN`** 驟降至 **`0.12 DN`**（**> 18,600× / 85.4 dB** 抑噪能力）。
> 2. **NUC → Compiled-Core BPR**：經由預編譯核心 `liblwir_fpga_core_lib` 處理後，全幅 50 顆靜態與動態壞點 100% 精準修補，與原始 RTL 模擬結果 **0 LSB 完全一致**，黑體區總標準差降至 **`0.12 DN`**，右上高頻條紋邊緣維持銳利無失真。

---

## 2. 像素級 3× 局部放大檢視（Pixel-Level ROI Zoom）

下圖以 **3× 最近鄰插值（Nearest-Neighbor，不經過平滑濾波）** 放大檢視兩個關鍵 ROI：

![Boson+ 640 3x Zoom ROI Comparison](images/boson_roi_zoom_comparison.png)

- **ROI A — Uniform Blackbody（`128×128 @ x=64..191, y=64..191`）**：
  - 標示全部 12 顆壞點（**青色圓圈 = Static Mask 壞點**，**黃色圓圈 = Dynamic 偵測壞點**），含相鄰壞點對 `(170,110)` + `(170,111)` 及低於動態門檻的 `mid_stuck` 壞點 `(140,140)`、`(160,175)`。
  - 經 Compiled-Core BPR 後 **12/12 顆壞點全部精準修復為 `23,000 DN`**。
- **ROI B — High-Frequency Vertical Stripes（`128×128 @ x=446..573, y=60..187`）**：
  - 條紋對比度 `4,500 DN`（BPR 動態門檻 `1,500 DN` 的 3 倍），非壞點誤觸發數量為 **`0 pixels`**。

### Uniform Blackbody ROI 內 12 顆壞點修復明細（Boson+ 640）

| 座標 `(x, y)` | 類型（Static Mask） | 壞點注入模式 | Raw 輸入 (DN) | NUC 輸出 (DN) | Compiled-Core BPR (DN) | Ground Truth (DN) |
| :---: | :---: | :--- | :---: | :---: | :---: | :---: |
| `(170, 110)` | Static (`1`) *(相鄰壞點)* | `stuck_high` | `65535` | `48956` | **`23000`** | `23000` |
| `(170, 111)` | Static (`1`) *(相鄰壞點)* | `stuck_low` | `0` | `0` | **`23000`** | `23000` |
| `(85, 85)` | Static (`1`) | `stuck_high` | `65535` | `51964` | **`23000`** | `23000` |
| `(110, 95)` | Static (`1`) | `stuck_low` | `0` | `0` | **`23000`** | `23000` |
| `(140, 140)` | Static (`1`) *(低於動態門檻)* | `mid_stuck` | `37849` | `23825` | **`23000`** | `23000` |
| `(160, 175)` | Static (`1`) *(低於動態門檻)* | `mid_stuck` | `38017` | `23824` | **`23000`** | `23000` |
| `(95, 165)` | Static (`1`) | `stuck_high` | `65535` | `47495` | **`23000`** | `23000` |
| `(78, 120)` | Dynamic (`0`) | `pos_spike_4x` | `45091` | `29750` | **`23000`** | `23000` |
| `(125, 120)` | Dynamic (`0`) | `neg_spike_4x` | `31575` | `16249` | **`23000`** | `23000` |
| `(150, 80)` | Dynamic (`0`) | `stuck_high` | `65535` | `46840` | **`23000`** | `23000` |
| `(180, 155)` | Dynamic (`0`) | `stuck_low` | `0` | `0` | **`23000`** | `23000` |
| `(105, 180)` | Dynamic (`0`) | `pos_spike_4x` | `39905` | `29750` | **`23000`** | `23000` |

---

## 3. Lynred ATTO640D-04+ (`640×480`, 14-bit) — 雙解析度與雙位元深度驗證

同一份預編譯 `liblwir_fpga_core_lib` 透過 STM32 QSPI 暫存器切換 `V_ACTIVE_CFG` 與 `SENSOR_SEL`，無縫支援 **Lynred ATTO640D-04+ (`640×480`, 14-bit zero-extended)**：

> 參數設定：`alpha = 0.625` (`Q0.16 = 40960`)、`BPR Dynamic Threshold = 500 DN`、全幅 `307,200 pixels`、注入 `50` 顆壞點（`28` Static + `22` Dynamic）。

![Lynred ATTO640D-04+ Raw vs NUC vs RTL BPR (Ironbow)](images/atto_raw_nuc_bpr_ironbow.png)

---

## 4. Full-Chip 全晶片端到端管線對照（`lwir_fpga_top` + Compiled `lwir_fpga_core`）

Demo 驗證平台 [`tb/tb_lwir_fpga_top_verify.v`](../tb/tb_lwir_fpga_top_verify.v) 在 5 組非同步時脈域（`25 / 27 / 100 / 50 / 40 MHz` + `mcu_sck`）下，針對開放式 `lwir_fpga_top` 與預編譯 `lwir_fpga_core_lib` 完整執行 11 項端到端檢查，並於 **Stage 4 自動輸出 Raw → Compiled-Core NUC+BPR → Full-Chip Display Out 三欄視覺化對照圖**：

### FLIR Boson+ 640 (`640×512`, 16-bit) — Full-Chip Compiled-Core 三階段對照
![Boson+ 640 Compiled-Core Full-Chip Pipeline Comparison](images/boson_compiled_core_pipeline_ironbow.png)

### Lynred ATTO640D-04+ (`640×480`, 14-bit) — Full-Chip Compiled-Core 三階段對照
![ATTO640D-04+ Compiled-Core Full-Chip Pipeline Comparison](images/atto_full_chip_pipeline_ironbow.png)

### Full-Chip 完整管線分析圖（Raw vs. BPR vs. Display Out）
![Full-Chip lwir_fpga_top Pipeline Comparison](images/boson_full_chip_pipeline_ironbow.png)

---

## 5. 量化驗證指標總表（Quantitative Verification Metrics）

| 驗證指標 | FLIR Boson+ 640 (`640×512`, 16-bit) | Lynred ATTO640D-04+ (`640×480`, 14-bit) |
| :--- | :---: | :---: |
| **DUT 核心型態** | Verilator Compiled Module (`liblwir_fpga_core_lib`) | Verilator Compiled Module (`liblwir_fpga_core_lib`) |
| **總像素數（Active Frame）** | `327,680 px` | `307,200 px` |
| **NUC 雙表插值權重 (`alpha`)** | `0.375` (`Q0.16 = 24576`) | `0.625` (`Q0.16 = 40960`) |
| **BPR 動態偵測門檻** | `1,500 DN` | `500 DN` |
| **黑體 ROI 標準差 — Raw（全區 / 非壞點）** | `2,339.37 DN` / `2,240.76 DN` | `628.44 DN` / `605.07 DN` |
| **黑體 ROI 標準差 — After NUC（全區 / 非壞點）** | `518.57 DN` / `0.12 DN` | `138.28 DN` / `0.08 DN` |
| **黑體 ROI 標準差 — After Compiled-Core BPR（全區）** | **`0.12 DN`** (`22,999..23,001 DN`) | **`0.08 DN`** (`5,799..5,801 DN`) |
| **FPN 抑制比（Raw Non-Bad → BPR）** | **18,673× (`85.4 dB`)** | **7,563× (`77.6 dB`)** |
| **50 顆壞點殘餘誤差 vs GT（NUC → BPR）** | Max `34,149 DN` → **`5 DN`** (Mean `0.58 DN`) | Max `8,705 DN` → **`1 DN`** (Mean `0.14 DN`) |
| **高頻條紋 ROI 誤觸發壞點數** | **`0 px`** | **`0 px`** |
| **Full-Chip Compiled-Core vs Python Golden 比對** | **0 Mismatch / 0 LSB / 0.000000 RMSE** | **0 Mismatch / 0 LSB / 0.000000 RMSE** |
| **Full-Chip 11 項硬體完整性自檢（含 DDR3 / 3DNR / Disp）** | **11/11 PASS (0 Errors, 0 Row-Cross)** | **11/11 PASS (0 Errors, 0 Row-Cross)** |

---

## 6. 如何重現 Demo 模擬與視覺化結果（Reproducibility）

於專案根目錄執行完整端到端 Compiled-Core 模擬、Bit-Exact 驗證與 **Stage 4 Raw vs. Processed 視覺化比較圖自動輸出**（自動產生 `vectors/` 與 `sim_out/`，無需內部 22 支核心 RTL 原始碼）：

```bash
# 使用 Verilator（預設：自動輸出 sim_out/{boson,atto}_raw_*.png 對照圖）
python3 scripts/run_demo_verify.py

# 僅執行驗證、略過 PNG 輸出
python3 scripts/run_demo_verify.py --no-vis

# 輸出頂層與核心邊界 FST 波形（核心內部訊號受保護不外洩）
python3 scripts/run_demo_verify.py --dump-wave

# 使用 Synopsys VCS（動態 DPI-C 載入 lib/liblwir_fpga_core_lib.so，支援 FSDB）
python3 scripts/run_demo_verify.py --sim vcs --dump-wave --wave-format fsdb

# 使用 Cadence NC-Verilog（動態 DPI-C 載入 lib/liblwir_fpga_core_lib.so）
python3 scripts/run_demo_verify.py --sim ncverilog
```

使用內建零相依工具 `scripts/view_hex_image.py` 自訂雙欄或三欄對照圖（含標題與 DN 範圍標示）：

```bash
# 雙欄並排對照（Raw vs. Compiled-Core BPR，灰階）
python3 scripts/view_hex_image.py vectors/boson_640x512_16b/sensor_raw.hex \
    --compare sim_out/top_boson_bpr.hex \
    --labels "1. SENSOR RAW" "2. COMPILED-CORE NUC+BPR" \
    --colormap gray --out sim_out/boson_raw_vs_bpr_gray.png

# 三欄並排對照（Raw → Compiled-Core BPR → Full-Chip Display，Ironbow 偽彩）
python3 scripts/view_hex_image.py vectors/boson_640x512_16b/sensor_raw.hex \
    --compare sim_out/top_boson_bpr.hex sim_out/top_boson_disp.hex \
    --labels "1. SENSOR RAW" "2. COMPILED-CORE NUC+BPR" "3. FULL-CHIP DISPLAY OUT" \
    --colormap ironbow --out sim_out/boson_raw_bpr_disp_ironbow.png --open
```

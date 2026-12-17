# LWIR Shutterless FPGA — Vivado Synthesis & P&R Timing / Utilization Report

本文件整理 **LWIR Dual-Resolution Uncooled Shutterless FPGA**（`lwir_fpga_top`，包含完整 `lwir_fpga_core` 數位影像管線與 Xilinx `mig_7series_0` DDR3-800 實體控制器）在 **Xilinx Artix-7 (`xc7a50tfgg484-2`)** 上完成 **Vivado Synthesis（合成）** 與 **Place & Route（P&R 佈局繞線）** 後的實測時序（Timing）、資源使用率（Utilization）與功耗（Power）參考報告。

> **編譯環境與建置資訊**
> - **EDA Tool**: AMD / Xilinx Vivado `v2026.2 (lin64)` Build `6713330`
> - **Target Device**: `xc7a50tfgg484-2`（Artix-7 XC7A50T-2FGG484I, Speed Grade `-2`, Production 1.23）
> - **Top Module**: `lwir_fpga_top`（含 `lwir_fpga_core` 22 支核心 RTL + `mig_7series_0` DDR3-800 4:1 IP + `MMCME2_ADV` + `IOBUF` + `ODDR` + `STARTUPE2`）
> - **Build Flow**: Non-Project Full Implementation（`synth_design → opt_design → place_design → phys_opt_design → route_design → write_bitstream / write_cfgmem`）
> - **Timing Closure Gate**: **PASS — All user specified timing constraints are met（WNS = `+0.656 ns`, WHS = `+0.045 ns`, 0 Failing Endpoints）**
> - **DRC Errors**: **0 Errors**（僅剩標準提醒型 Warning，已成功產出 Golden/Update `.bit` 與 64 MB MultiBoot SPIx4 `.mcs`）

---

## 1. Timing Summary（合成後 vs. P&R 繞線後對照）

### 1.1 全晶片時序總覽（Design Timing Summary）

| 指標 | Post-Synthesis（合成後） | Post-Route P&R（佈局繞線後） | 狀態 |
| :--- | :---: | :---: | :---: |
| **WNS — Worst Negative Slack (Setup)** | `+0.964 ns` | **`+0.656 ns`** | **MET** |
| **TNS — Total Negative Slack** | `0.000 ns` (`0 / 28,203`) | **`0.000 ns`** (`0 / 27,931`) | **0 Failing** |
| **WHS — Worst Hold Slack (Hold)** | `-0.741 ns` *(pre-route)* | **`+0.045 ns`** | **MET** |
| **THS — Total Hold Slack** | `-15.715 ns` (`55 / 28,200`) | **`0.000 ns`** (`0 / 27,928`) | **0 Failing** |
| **WPWS — Worst Pulse Width Slack** | `0.000 ns` | **`0.000 ns`** | **MET** |
| **TPWS — Total Pulse Width Slack** | `0.000 ns` (`0 / 10,998`) | **`0.000 ns`** (`0 / 10,845`) | **0 Failing** |
| **Check Timing 結構檢查** | `no_clock=0`, `loops=0`, `unconstrained_internal=0` | **`no_clock=0`, `loops=0`, `unconstrained_internal=0`** | **CLEAN** |

> **說明**：Post-Synthesis 階段出現的 55 筆負 Hold Slack（`WHS = -0.741 ns`）屬於佈局繞線前尚未進行實體時脈樹平衡與 Hold 修復的 MIG `oserdes` / `sys_clk_200m → clk_pll_i` 內部路徑；進入 P&R（`place_design → route_design`）後已 **100% 自動收斂至 `WHS = +0.045 ns` / `0 Failing Endpoints`**。

### 1.2 各主要時脈域 Intra-Clock 時序明細（Post-Synth vs. Post-Route）

| 時脈域（Vivado Clock） | 對應系統時脈 | 目標頻率 (週期) | Post-Synth WNS | Post-Route WNS | Post-Route WHS | Post-Route WPWS | Endpoints | 估計可達 $F_{\max}$ |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `clk_pll_i` | `ui_clk` (MIG 4:1 UI & Core Reg/Arbiter) | `100.000 MHz` (`10.000 ns`) | `+1.871 ns` | **`+0.656 ns`** | `+0.046 ns` | `+2.850 ns` | `15,141` | `~107.0 MHz` |
| `pix_unbuf` | `pix_clk` (NUC/BPR/3DNR/DDE/AGC 管線) | `27.027 MHz` (`37.000 ns`) | `+22.090 ns` | **`+18.286 ns`** | `+0.045 ns` | `+17.646 ns` | `5,526` | `~53.4 MHz` |
| `disp_unbuf` | `disp_clk` (Display Timing Gen + OSD) | `40.000 MHz` (`25.000 ns`) | `+16.467 ns` | **`+14.146 ns`** | `+0.118 ns` | `+12.000 ns` | `258` | `~92.1 MHz` |
| `qspi_unbuf` | `qspi_clk` (QSPI NOR Flash DMA/Proxy) | `50.000 MHz` (`20.000 ns`) | `+14.871 ns` | **`+9.871 ns`** | `+0.076 ns` | `+9.500 ns` | `913` | `~98.7 MHz` |
| `mcu_sck` | `mcu_sck` (STM32 QSPI/SPI Slave) | `50.000 MHz` (`20.000 ns`*) | `+8.452 ns` | **`+6.874 ns`** | `+0.163 ns` | `+9.500 ns` | `373` | *(半週期餘裕 6.87 ns)* |
| `sensor_pclk` | `sensor_pclk` (CMOS Sensor RX Front) | `27.000 MHz` (`37.037 ns`) | `+32.543 ns` | **`+31.988 ns`** | `+0.118 ns` | `+18.018 ns` | `197` | `~198.1 MHz` |
| `sys_clk_200m` | 板載 `200 MHz` 差動參考時脈 | `200.000 MHz` (`5.000 ns`) | `+2.713 ns` | **`+2.864 ns`** | `+0.121 ns` | `+0.264 ns` | `126` | `~468.2 MHz` |
| `mem_refclk` | MIG DDR3-800 PHY (`400 MHz`) | `400.000 MHz` (`2.500 ns`) | `+1.390 ns` | **`+1.403 ns`** | `+0.283 ns` | `+0.715 ns` | `2` | *(MIG PHY)* |

*\*註：`mcu_sck` 最嚴格 Setup 路徑為上升緣取樣至下降緣輸出（半週期 `10.000 ns` 限制），Post-Route 仍保有 `+6.874 ns` 充裕餘裕。*

### 1.3 非同步重設 Recovery / Removal 檢查（Post-Route `**async_default**`）

| Path Group | 時脈域 | Recovery WNS | Removal WHS | Endpoints | 狀態 |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `**async_default**` | `clk_pll_i` (`ui_clk`) | `+3.415 ns` | `+0.482 ns` | `1,182` | **MET** |
| `**async_default**` | `pix_unbuf` (`pix_clk`) | `+23.192 ns` | `+0.617 ns` | `3,208` | **MET** |
| `**async_default**` | `disp_unbuf` (`disp_clk`) | `+20.292 ns` | `+0.789 ns` | `153` | **MET** |
| `**async_default**` | `qspi_unbuf` (`qspi_clk`) | `+12.968 ns` | `+0.577 ns` | `405` | **MET** |
| `**async_default**` | `sensor_pclk` | `+31.659 ns` | `+0.592 ns` | `120` | **MET** |

### 1.4 各使用者時脈域關鍵路徑摘要（Post-Route Worst Setup Paths）

| 時脈域 | Worst Slack | Data Path Delay (Logic / Route) | Logic Levels | 關鍵路徑起點 → 終點 |
| :--- | :---: | :---: | :---: | :--- |
| **`clk_pll_i` (`ui_clk`)** | **`+0.656 ns`** | `9.281 ns` (`29.9% / 70.1%`) | `12` | `u_fpga_core/u_mig_arbiter/u_fifo_p5/wr_gray_r2_reg[6]/C` → `u_fpga_core/u_mig_arbiter/cur_burst_base_reg[12]/D` |
| **`pix_unbuf` (`pix_clk`)** | **`+18.286 ns`** | `18.535 ns` (`33.4% / 66.6%`) | `28` | `u_fpga_core/u_bpr_3x3/a_s3_reg[0][1]/C` → `u_fpga_core/u_bpr_3x3/out_bpr_px_reg[14]/D` |
| **`disp_unbuf` (`disp_clk`)** | **`+14.146 ns`** | `10.713 ns` (`45.3% / 54.7%`) | `12` | `u_fpga_core/u_osd_disp/osd_ram_reg/CLKBWRCLK` → `u_fpga_core/u_osd_disp/out_disp_px_reg[15]/D` |
| **`qspi_unbuf` (`qspi_clk`)** | **`+9.871 ns`** | `9.800 ns` (`14.4% / 85.6%`) | `4` | `u_fpga_core/u_mig_arbiter/u_fifo_p5/wr_gray_reg[2]/C` → `u_fpga_core/u_qspi_flash/ddr_wr_data_reg[75]/CE` |
| **`mcu_sck`** | **`+6.874 ns`** | `2.932 ns` (`16.5% / 83.5%`) | `1` | `u_fpga_core/u_mcu_slave/FSM_sequential_s_state_reg[2]/C` → `u_fpga_core/u_mcu_slave/mcu_io_o_reg[3]/D` |
| **`sensor_pclk`** | **`+31.988 ns`** | `4.472 ns` (`25.7% / 74.3%`) | `3` | `u_fpga_core/u_sensor_rx_fifo/u_rx_elastic_fifo/wr_gray_reg[3]/C` → `u_fpga_core/u_sensor_rx_fifo/u_rx_elastic_fifo/mem_reg/WEA[0]` |

---

## 2. Resource Utilization（Artix-7 `xc7a50tfgg484-2` 資源使用率）

### 2.1 全晶片資源使用總表（Post-Synth vs. Post-Route）

| 資源類型 | Artix-7 XC7A50T 總量 | Post-Synthesis 使用量 (%) | Post-Route P&R 使用量 (%) | `lwir_fpga_core` 佔比（Post-Route） | `mig_7series_0` 佔比（Post-Route） |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Total Slice LUTs** | `32,600` | `13,566` (`41.61%`) | **`12,804` (`39.28%`)** | `8,144` (`24.98%`) | `4,661` (`14.30%`) |
| ↳ *LUT as Logic* | `32,600` | `12,982` (`39.82%`) | **`12,236` (`37.53%`)** | `8,046` (`24.68%`) | `4,191` (`12.86%`) |
| ↳ *LUT as Distributed RAM (LUTRAM)* | `9,600` | `452` (`4.71%`) | **`452` (`4.71%`)** | `0` (`0.00%`) | `452` (`4.71%`) |
| ↳ *LUT as Shift Register (SRL)* | `9,600` | `132` (`1.38%`) | **`116` (`1.21%`)** | `98` (`1.02%`) | `18` (`0.19%`) |
| **Slice Registers (FFs)** | `65,200` | `9,646` (`14.79%`) | **`9,499` (`14.57%`)** | `5,394` (`8.27%`) | `4,098` (`6.29%`) |
| **Block RAM Tile (36Kb 等效)** | `75` | `27.0` (`36.00%`) | **`27.0` (`36.00%`)** | `27.0` (`36.00%`) | `0.0` (`0.00%`) |
| ↳ *RAMB36E1 / RAMB18E1* | `75 / 150` | `20` RAMB36 + `14` RAMB18 | **`20` RAMB36 + `14` RAMB18** | `20` RAMB36 + `14` RAMB18 | `0` / `0` |
| **DSP48E1 Blocks** | `120` | `14` (`11.67%`) | **`14` (`11.67%`)** | `14` (`11.67%`) | `0` (`0.00%`) |
| **MMCM (`MMCME2_ADV`)** | `5` | `2` (`40.00%`) | **`2` (`40.00%`)** | `0` *(1 in `u_clk_gen`)* | `1` |
| **PLL (`PLLE2_ADV`)** | `5` | `1` (`20.00%`) | **`1` (`20.00%`)** | `0` | `1` |
| **Bonded I/O Pins** | `250` | `105` (`42.00%`) | **`105` (`42.00%`)** | — | *(含 DDR3 實體腳位)* |

> **資源餘裕評估**：即使包含完整 DDR3-800 MIG 控制器與全部 22 支影像處理/控制核心，在低成本的 **XC7A50T** 上 LUT 僅使用 **39.28%**、FF **14.57%**、BRAM **36.00%**、DSP **11.67%**，保留超過 **60% LUT / 64% BRAM / 88% DSP** 的充裕擴充空間。

### 2.2 模組層級資源明細（Post-Route Hierarchical Utilization）

| 實例（Instance） | 模組（Module） | Total LUTs (Synth → Route) | Logic LUTs | LUTRAM / SRL | FFs | RAMB36 | RAMB18 | DSP48E1 | 主要用途說明 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **`lwir_fpga_top`** | **(Top-Level Full Chip)** | `13,566` → **`12,804`** | `12,236` | `452 / 116` | `9,499` | **`20`** | **`14`** | **`14`** | 全晶片（Digital Core + MIG DDR3-800） |
| ├─ **`u_fpga_core`** | **`lwir_fpga_core`** | `8,348` → **`8,144`** | `8,046` | `0 / 98` | `5,394` | **`20`** | **`14`** | **`14`** | 完整純數位影像與控制核心（Demo 預編譯範圍） |
| │  ├─ `u_dde_5x5` | `lwir_dde_5x5` | `3,352` → **`3,310`** | `3,281` | `0 / 29` | `1,292` | `0` | `4` | `2` | 5×5 雙邊濾波 + 16 級管線除法器 + 4-Line Buffer |
| │  ├─ `u_bpr_3x3` | `lwir_bpr_3x3` | `1,537` → **`1,507`** | `1,507` | `0 / 0` | `524` | `0` | `2` | `0` | 雙 8-Element Batcher 排序網路 + 2-Line Buffer |
| │  ├─ `u_mig_arbiter` | `lwir_mig_arbiter_6port` | `809` → **`801`** | `801` | `0 / 0` | `633` | `12` | `0` | `0` | 6-Port 雙階水位仲裁器 + 6 × (`128b×512`) Async FIFO |
| │  ├─ `u_3dnr` | `lwir_3dnr` | `512` → **`507`** | `458` | `0 / 49` | `353` | `0` | `0` | `3` | 動態自適應 IIR + 8 級管線除法器 |
| │  ├─ `u_nuc_engine` | `lwir_nuc_engine` | `456` → **`433`** | `414` | `0 / 19` | `352` | `0` | `4` | `9` | 1D 雙溫插值 NUC (`3 DSP`) + `u_shading_2d` (`4 RAMB18, 6 DSP`) |
| │  ├─ `u_mcu_slave` | `lwir_mcu_qspi_slave` | `380` → **`376`** | `376` | `0 / 0` | `289` | `0` | `0` | `0` | STM32 Quad/Single SPI Slave + CDC 橋接 |
| │  ├─ `u_osd_disp` | `lwir_osd_disp` | `239` → **`233`** | `233` | `0 / 0` | `51` | `1` | `0` | `0` | 4 KB OSD RAM + 準心 + Alpha 混合 + Ironbow/RGB565/YUV422 |
| │  ├─ `u_agc_lut` | `lwir_agc_lut` | `186` → **`185`** | `184` | `0 / 1` | `43` | `2` | `0` | `0` | 奇偶交錯雙 Bank Ping-Pong 4096/1024-Interp LUT |
| │  ├─ `u_reg_bank` | `lwir_reg_bank` | `178` → **`172`** | `172` | `0 / 0` | `538` | `0` | `0` | `0` | 24-bit 位址空間暫存器組 + VSYNC 原子 Shadow Latch |
| │  ├─ `u_histogram` | `lwir_histogram` | `214` → **`168`** | `168` | `0 / 0` | `126` | `4` | `3` | `0` | Ping-Pong 4096×20b 真雙埠直方圖 + 100 MHz 自動清除 |
| │  ├─ `u_sensor_rx_fifo` | `lwir_sensor_rx_fifo` | `164` → **`157`** | `157` | `0 / 0` | `258` | `1` | `0` | `0` | 雙解析度感測器接收 + `2048×17b` 彈性非同步 FIFO |
| │  ├─ `u_qspi_flash` | `lwir_qspi_flash_ctrl` | `135` → **`132`** | `132` | `0 / 0` | `346` | `0` | `0` | `0` | `STARTUPE2` + UG470 8-Dummy + Port A DMA / Port B Proxy |
| │  ├─ `u_disp_timing_gen` | `lwir_disp_timing_gen` | `53` → **`53`** | `53` | `0 / 0` | `43` | `0` | `0` | `0` | 640×512 / 640×480 顯示時序產生器 |
| │  ├─ `u_pack_3dnr` / `u_pack_disp` | `lwir_ddr_pack_16b` (×2) | `77` → **`70`** | `70` | `0 / 0` | `394` | `0` | `0` | `0` | 16b → 128b DDR3 32-beat 打包器（含行尾補齊） |
| └─ **`u_mig_ddr3`** | **`lwir_mig_ddr3_wrap` (`mig_7series_0`)** | `5,218` → **`4,661`** | `4,191` | `452 / 18` | `4,098` | **`0`** | **`0`** | **`0`** | Xilinx MIG 7-Series DDR3-800 16-bit 4:1 控制器與 PHY |

*(註：Vivado 跨層級 LUT Combining 可能使子模組 LUT 總和與上層總計相差 1~2 LUTs，上表均直接取自 `utilization_synth.rpt` 與 `utilization_impl.rpt`。)*

---

## 3. Post-Route Power & Build Artifacts Summary（功耗與建置產出摘要）

### 3.1 晶片功耗估算（`power_impl.rpt`, Typical Process, 25 °C Ambient, 250 LFM）

| 項目 | 功耗 (W) | 備註 |
| :--- | :---: | :--- |
| **Total On-Chip Power** | **`0.978 W`** | **Junction Temp ($T_j$) = `27.8 °C`**（$\Theta_{JA} = 2.8\ ^\circ\text{C/W}$, Max Ambient `82.2 °C`） |
| ↳ *Dynamic Power* | `0.903 W` | `u_mig_ddr3` (`0.712 W`) + `u_clk_gen` (`0.106 W`) + **`u_fpga_core` (`0.078 W`)** |
| ↳ *Device Static Power* | `0.076 W` | Artix-7 XC7A50T 靜態漏電功耗 |

主要電源軌估算電流（Total）：`Vccint (1.0 V) = 0.193 A`、`Vccaux (1.8 V) = 0.319 A`、`Vcco135 (1.35 V DDR3L) = 0.119 A`、`Vcco33 (3.3 V) = 0.003 A`、`Vccbram (1.0 V) = 0.003 A`。

### 3.2 Full P&R 建置產出物（參考）

| 產出檔名 | 大小 | 說明 |
| :--- | :---: | :--- |
| `lwir_fpga_golden.bit` | `1.2 MB` | Artix-7 XC7A50T Golden Bitstream（壓縮啟用，SPIx4 MultiBoot Fallback） |
| `lwir_fpga_update.bit` | `1.2 MB` | Artix-7 XC7A50T Update Bitstream（供 STM32 OTA 遠端更新） |
| `lwir_fpga_multiboot_64MB.mcs` | `6.5 MB` | 64 MB QSPI NOR Flash Dual-Image MultiBoot 燒錄檔 |

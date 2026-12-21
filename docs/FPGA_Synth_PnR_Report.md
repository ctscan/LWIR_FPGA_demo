# LWIR Shutterless FPGA — Vivado Synthesis & P&R Timing / Utilization Report

This document summarizes the measured post-synthesis and post-route (Place & Route, P&R) timing, resource utilization, and power reference reports for the **LWIR Dual-Resolution Uncooled Shutterless FPGA** (`lwir_fpga_top`, comprising the complete `lwir_fpga_core` digital image processing pipeline and the Xilinx `mig_7series_0` DDR3-800 physical memory controller) targeting **Xilinx Artix-7 (`xc7a50tfgg484-2`)**.

> **Build Environment & Implementation Summary**
> - **EDA Tool**: AMD / Xilinx Vivado `v2026.2 (lin64)` Build `6713330`
> - **Target Device**: `xc7a50tfgg484-2` (Artix-7 XC7A50T-2FGG484I, Speed Grade `-2`, Production 1.23)
> - **Top Module**: `lwir_fpga_top` (22 core RTL files in `lwir_fpga_core` + `mig_7series_0` DDR3-800 4:1 IP + `MMCME2_ADV` + `IOBUF` + `ODDR` + `STARTUPE2`)
> - **Build Flow**: Non-Project Full Implementation (`synth_design → opt_design → place_design → phys_opt_design → route_design → write_bitstream / write_cfgmem`)
> - **Timing Closure Gate**: **PASS — All user-specified timing constraints are met (WNS = `+0.656 ns`, WHS = `+0.045 ns`, 0 Failing Endpoints)**
> - **DRC Errors**: **0 Errors** (only standard advisory warnings remain; Golden/Update `.bit` bitstreams and 64 MB MultiBoot SPIx4 `.mcs` image generated successfully)

---

## 1. Timing Summary (Post-Synthesis vs. Post-Route P&R)

### 1.1 Full-Chip Design Timing Summary

| Metric | Post-Synthesis | Post-Route P&R | Status |
| :--- | :---: | :---: | :---: |
| **WNS — Worst Negative Slack (Setup)** | `+0.964 ns` | **`+0.656 ns`** | **MET** |
| **TNS — Total Negative Slack** | `0.000 ns` (`0 / 28,203`) | **`0.000 ns`** (`0 / 27,931`) | **0 Failing** |
| **WHS — Worst Hold Slack (Hold)** | `-0.741 ns` *(pre-route)* | **`+0.045 ns`** | **MET** |
| **THS — Total Hold Slack** | `-15.715 ns` (`55 / 28,200`) | **`0.000 ns`** (`0 / 27,928`) | **0 Failing** |
| **WPWS — Worst Pulse Width Slack** | `0.000 ns` | **`0.000 ns`** | **MET** |
| **TPWS — Total Pulse Width Slack** | `0.000 ns` (`0 / 10,998`) | **`0.000 ns`** (`0 / 10,845`) | **0 Failing** |
| **Check Timing Structural Checks** | `no_clock=0`, `loops=0`, `unconstrained_internal=0` | **`no_clock=0`, `loops=0`, `unconstrained_internal=0`** | **CLEAN** |

> **Note**: The 55 negative hold slack paths observed post-synthesis (`WHS = -0.741 ns`) belong to pre-route internal MIG `oserdes` / `sys_clk_200m → clk_pll_i` paths prior to physical clock-tree balancing and hold fixing. After P&R (`place_design → route_design`), all paths converge **100% automatically to `WHS = +0.045 ns` / `0 Failing Endpoints`**.

### 1.2 Intra-Clock Timing Breakdown by Clock Domain (Post-Synth vs. Post-Route)

| Clock Domain (Vivado Clock) | System Clock | Target Frequency (Period) | Post-Synth WNS | Post-Route WNS | Post-Route WHS | Post-Route WPWS | Endpoints | Estimated $F_{\max}$ |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `clk_pll_i` | `ui_clk` (MIG 4:1 UI & Core Reg/Arbiter) | `100.000 MHz` (`10.000 ns`) | `+1.871 ns` | **`+0.656 ns`** | `+0.046 ns` | `+2.850 ns` | `15,141` | `~107.0 MHz` |
| `pix_unbuf` | `pix_clk` (NUC/BPR/3DNR/DDE/AGC Pipeline) | `27.027 MHz` (`37.000 ns`) | `+22.090 ns` | **`+18.286 ns`** | `+0.045 ns` | `+17.646 ns` | `5,526` | `~53.4 MHz` |
| `disp_unbuf` | `disp_clk` (Display Timing Gen + OSD) | `40.000 MHz` (`25.000 ns`) | `+16.467 ns` | **`+14.146 ns`** | `+0.118 ns` | `+12.000 ns` | `258` | `~92.1 MHz` |
| `qspi_unbuf` | `qspi_clk` (QSPI NOR Flash DMA/Proxy) | `50.000 MHz` (`20.000 ns`) | `+14.871 ns` | **`+9.871 ns`** | `+0.076 ns` | `+9.500 ns` | `913` | `~98.7 MHz` |
| `mcu_sck` | `mcu_sck` (STM32 QSPI/SPI Slave) | `50.000 MHz` (`20.000 ns`*) | `+8.452 ns` | **`+6.874 ns`** | `+0.163 ns` | `+9.500 ns` | `373` | *(Half-cycle margin 6.87 ns)* |
| `sensor_pclk` | `sensor_pclk` (CMOS Sensor RX Front-End) | `27.000 MHz` (`37.037 ns`) | `+32.543 ns` | **`+31.988 ns`** | `+0.118 ns` | `+18.018 ns` | `197` | `~198.1 MHz` |
| `sys_clk_200m` | On-board `200 MHz` Differential Reference Clock | `200.000 MHz` (`5.000 ns`) | `+2.713 ns` | **`+2.864 ns`** | `+0.121 ns` | `+0.264 ns` | `126` | `~468.2 MHz` |
| `mem_refclk` | MIG DDR3-800 PHY (`400 MHz`) | `400.000 MHz` (`2.500 ns`) | `+1.390 ns` | **`+1.403 ns`** | `+0.283 ns` | `+0.715 ns` | `2` | *(MIG PHY)* |

*\*Note: The tightest setup path on `mcu_sck` is from rising-edge sampling to falling-edge output (half-cycle `10.000 ns` constraint), still retaining a comfortable `+6.874 ns` post-route margin.*

### 1.3 Asynchronous Reset Recovery / Removal Checks (Post-Route `**async_default**`)

| Path Group | Clock Domain | Recovery WNS | Removal WHS | Endpoints | Status |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `**async_default**` | `clk_pll_i` (`ui_clk`) | `+3.415 ns` | `+0.482 ns` | `1,182` | **MET** |
| `**async_default**` | `pix_unbuf` (`pix_clk`) | `+23.192 ns` | `+0.617 ns` | `3,208` | **MET** |
| `**async_default**` | `disp_unbuf` (`disp_clk`) | `+20.292 ns` | `+0.789 ns` | `153` | **MET** |
| `**async_default**` | `qspi_unbuf` (`qspi_clk`) | `+12.968 ns` | `+0.577 ns` | `405` | **MET** |
| `**async_default**` | `sensor_pclk` | `+31.659 ns` | `+0.592 ns` | `120` | **MET** |

### 1.4 Critical Path Summary per User Clock Domain (Post-Route Worst Setup Paths)

| Clock Domain | Worst Slack | Data Path Delay (Logic / Route) | Logic Levels | Critical Path Startpoint → Endpoint |
| :--- | :---: | :---: | :---: | :--- |
| **`clk_pll_i` (`ui_clk`)** | **`+0.656 ns`** | `9.281 ns` (`29.9% / 70.1%`) | `12` | `u_fpga_core/u_mig_arbiter/u_fifo_p5/wr_gray_r2_reg[6]/C` → `u_fpga_core/u_mig_arbiter/cur_burst_base_reg[12]/D` |
| **`pix_unbuf` (`pix_clk`)** | **`+18.286 ns`** | `18.535 ns` (`33.4% / 66.6%`) | `28` | `u_fpga_core/u_bpr_3x3/a_s3_reg[0][1]/C` → `u_fpga_core/u_bpr_3x3/out_bpr_px_reg[14]/D` |
| **`disp_unbuf` (`disp_clk`)** | **`+14.146 ns`** | `10.713 ns` (`45.3% / 54.7%`) | `12` | `u_fpga_core/u_osd_disp/osd_ram_reg/CLKBWRCLK` → `u_fpga_core/u_osd_disp/out_disp_px_reg[15]/D` |
| **`qspi_unbuf` (`qspi_clk`)** | **`+9.871 ns`** | `9.800 ns` (`14.4% / 85.6%`) | `4` | `u_fpga_core/u_mig_arbiter/u_fifo_p5/wr_gray_reg[2]/C` → `u_fpga_core/u_qspi_flash/ddr_wr_data_reg[75]/CE` |
| **`mcu_sck`** | **`+6.874 ns`** | `2.932 ns` (`16.5% / 83.5%`) | `1` | `u_fpga_core/u_mcu_slave/FSM_sequential_s_state_reg[2]/C` → `u_fpga_core/u_mcu_slave/mcu_io_o_reg[3]/D` |
| **`sensor_pclk`** | **`+31.988 ns`** | `4.472 ns` (`25.7% / 74.3%`) | `3` | `u_fpga_core/u_sensor_rx_fifo/u_rx_elastic_fifo/wr_gray_reg[3]/C` → `u_fpga_core/u_sensor_rx_fifo/u_rx_elastic_fifo/mem_reg/WEA[0]` |

---

## 2. Resource Utilization (Artix-7 `xc7a50tfgg484-2`)

### 2.1 Full-Chip Resource Utilization Summary (Post-Synth vs. Post-Route)

| Resource Type | Artix-7 XC7A50T Available | Post-Synthesis Used (%) | Post-Route P&R Used (%) | `lwir_fpga_core` Share (Post-Route) | `mig_7series_0` Share (Post-Route) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Total Slice LUTs** | `32,600` | `13,566` (`41.61%`) | **`12,804` (`39.28%`)** | `8,144` (`24.98%`) | `4,661` (`14.30%`) |
| ↳ *LUT as Logic* | `32,600` | `12,982` (`39.82%`) | **`12,236` (`37.53%`)** | `8,046` (`24.68%`) | `4,191` (`12.86%`) |
| ↳ *LUT as Distributed RAM (LUTRAM)* | `9,600` | `452` (`4.71%`) | **`452` (`4.71%`)** | `0` (`0.00%`) | `452` (`4.71%`) |
| ↳ *LUT as Shift Register (SRL)* | `9,600` | `132` (`1.38%`) | **`116` (`1.21%`)** | `98` (`1.02%`) | `18` (`0.19%`) |
| **Slice Registers (FFs)** | `65,200` | `9,646` (`14.79%`) | **`9,499` (`14.57%`)** | `5,394` (`8.27%`) | `4,098` (`6.29%`) |
| **Block RAM Tile (36Kb Equivalent)** | `75` | `27.0` (`36.00%`) | **`27.0` (`36.00%`)** | `27.0` (`36.00%`) | `0.0` (`0.00%`) |
| ↳ *RAMB36E1 / RAMB18E1* | `75 / 150` | `20` RAMB36 + `14` RAMB18 | **`20` RAMB36 + `14` RAMB18** | `20` RAMB36 + `14` RAMB18 | `0` / `0` |
| **DSP48E1 Blocks** | `120` | `14` (`11.67%`) | **`14` (`11.67%`)** | `14` (`11.67%`) | `0` (`0.00%`) |
| **MMCM (`MMCME2_ADV`)** | `5` | `2` (`40.00%`) | **`2` (`40.00%`)** | `0` *(1 in `u_clk_gen`)* | `1` |
| **PLL (`PLLE2_ADV`)** | `5` | `1` (`20.00%`) | **`1` (`20.00%`)** | `0` | `1` |
| **Bonded I/O Pins** | `250` | `105` (`42.00%`) | **`105` (`42.00%`)** | — | *(incl. DDR3 physical pins)* |

> **Resource Headroom Assessment**: Even with the full DDR3-800 MIG controller and all 22 image-processing and control RTL modules integrated, utilization on the low-cost **XC7A50T** is only **39.28% LUTs**, **14.57% FFs**, **36.00% BRAM**, and **11.67% DSP**, leaving over **60% LUT / 64% BRAM / 88% DSP** headroom for future expansion.

### 2.2 Module-Level Hierarchical Utilization (Post-Route)

| Instance | Module | Total LUTs (Synth → Route) | Logic LUTs | LUTRAM / SRL | FFs | RAMB36 | RAMB18 | DSP48E1 | Primary Function |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **`lwir_fpga_top`** | **(Top-Level Full Chip)** | `13,566` → **`12,804`** | `12,236` | `452 / 116` | `9,499` | **`20`** | **`14`** | **`14`** | Full chip (Digital Core + MIG DDR3-800) |
| ├─ **`u_fpga_core`** | **`lwir_fpga_core`** | `8,348` → **`8,144`** | `8,046` | `0 / 98` | `5,394` | **`20`** | **`14`** | **`14`** | Complete pure-digital imaging and control core (Demo pre-compiled scope) |
| │  ├─ `u_dde_5x5` | `lwir_dde_5x5` | `3,352` → **`3,310`** | `3,281` | `0 / 29` | `1,292` | `0` | `4` | `2` | 5×5 bilateral filter + 16-stage pipelined divider + 4-line buffer |
| │  ├─ `u_bpr_3x3` | `lwir_bpr_3x3` | `1,537` → **`1,507`** | `1,507` | `0 / 0` | `524` | `0` | `2` | `0` | Dual 8-element Batcher sorting network + 2-line buffer |
| │  ├─ `u_mig_arbiter` | `lwir_mig_arbiter_6port` | `809` → **`801`** | `801` | `0 / 0` | `633` | `12` | `0` | `0` | 6-port dual-watermark arbiter + 6 × (`128b×512`) async FIFOs |
| │  ├─ `u_3dnr` | `lwir_3dnr` | `512` → **`507`** | `458` | `0 / 49` | `353` | `0` | `0` | `3` | Motion-adaptive IIR filter + 8-stage pipelined divider |
| │  ├─ `u_nuc_engine` | `lwir_nuc_engine` | `456` → **`433`** | `414` | `0 / 19` | `352` | `0` | `4` | `9` | 1D dual-temperature interpolated NUC (`3 DSP`) + `u_shading_2d` (`4 RAMB18, 6 DSP`) |
| │  ├─ `u_mcu_slave` | `lwir_mcu_qspi_slave` | `380` → **`376`** | `376` | `0 / 0` | `289` | `0` | `0` | `0` | STM32 Quad/Single SPI Slave + CDC bridge |
| │  ├─ `u_osd_disp` | `lwir_osd_disp` | `239` → **`233`** | `233` | `0 / 0` | `51` | `1` | `0` | `0` | 4 KB OSD RAM + reticle + alpha blending + Ironbow/RGB565/YUV422 |
| │  ├─ `u_agc_lut` | `lwir_agc_lut` | `186` → **`185`** | `184` | `0 / 1` | `43` | `2` | `0` | `0` | Even/odd interleaved dual-bank ping-pong 4096/1024-interp LUT |
| │  ├─ `u_reg_bank` | `lwir_reg_bank` | `178` → **`172`** | `172` | `0 / 0` | `538` | `0` | `0` | `0` | 24-bit address-space register bank + VSYNC atomic shadow latch |
| │  ├─ `u_histogram` | `lwir_histogram` | `214` → **`168`** | `168` | `0 / 0` | `126` | `4` | `3` | `0` | Ping-pong 4096×20b true dual-port histogram + 100 MHz auto-clear |
| │  ├─ `u_sensor_rx_fifo` | `lwir_sensor_rx_fifo` | `164` → **`157`** | `157` | `0 / 0` | `258` | `1` | `0` | `0` | Dual-resolution sensor receiver + `2048×17b` elastic async FIFO |
| │  ├─ `u_qspi_flash` | `lwir_qspi_flash_ctrl` | `135` → **`132`** | `132` | `0 / 0` | `346` | `0` | `0` | `0` | `STARTUPE2` + UG470 8-dummy + Port A DMA / Port B Proxy |
| │  ├─ `u_disp_timing_gen` | `lwir_disp_timing_gen` | `53` → **`53`** | `53` | `0 / 0` | `43` | `0` | `0` | `0` | 640×512 / 640×480 display timing generator |
| │  ├─ `u_pack_3dnr` / `u_pack_disp` | `lwir_ddr_pack_16b` (×2) | `77` → **`70`** | `70` | `0 / 0` | `394` | `0` | `0` | `0` | 16b → 128b DDR3 32-beat packer (with end-of-line padding) |
| └─ **`u_mig_ddr3`** | **`lwir_mig_ddr3_wrap` (`mig_7series_0`)** | `5,218` → **`4,661`** | `4,191` | `452 / 18` | `4,098` | **`0`** | **`0`** | **`0`** | Xilinx MIG 7-Series DDR3-800 16-bit 4:1 controller & PHY |

*(Note: Cross-hierarchy LUT combining in Vivado may cause the sum of submodule LUTs to differ from the parent total by 1–2 LUTs. All figures above are taken directly from `utilization_synth.rpt` and `utilization_impl.rpt`.)*

---

## 3. Post-Route Power & Build Artifacts Summary

### 3.1 On-Chip Power Estimation (`power_impl.rpt`, Typical Process, 25 °C Ambient, 250 LFM)

| Item | Power (W) | Notes |
| :--- | :---: | :--- |
| **Total On-Chip Power** | **`0.978 W`** | **Junction Temp ($T_j$) = `27.8 °C`** ($\Theta_{JA} = 2.8\ ^\circ\text{C/W}$, Max Ambient `82.2 °C`) |
| ↳ *Dynamic Power* | `0.903 W` | `u_mig_ddr3` (`0.712 W`) + `u_clk_gen` (`0.106 W`) + **`u_fpga_core` (`0.078 W`)** |
| ↳ *Device Static Power* | `0.076 W` | Artix-7 XC7A50T static leakage power |

Estimated total current on primary power rails: `Vccint (1.0 V) = 0.193 A`, `Vccaux (1.8 V) = 0.319 A`, `Vcco135 (1.35 V DDR3L) = 0.119 A`, `Vcco33 (3.3 V) = 0.003 A`, and `Vccbram (1.0 V) = 0.003 A`.

### 3.2 Full P&R Build Artifacts (Reference)

| Output Filename | Size | Description |
| :--- | :---: | :--- |
| `lwir_fpga_golden.bit` | `1.2 MB` | Artix-7 XC7A50T Golden Bitstream (compression enabled, SPIx4 MultiBoot fallback) |
| `lwir_fpga_update.bit` | `1.2 MB` | Artix-7 XC7A50T Update Bitstream (for STM32 OTA remote update) |
| `lwir_fpga_multiboot_64MB.mcs` | `6.5 MB` | 64 MB QSPI NOR Flash Dual-Image MultiBoot programming file |

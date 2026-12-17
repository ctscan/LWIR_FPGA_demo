# LWIR Shutterless FPGA (Demo Package) — Compiled-Core Architecture & Interconnect Guide

This document describes the **Demo / Compiled-Core** architecture of the LWIR Dual-Resolution Uncooled Shutterless FPGA (`lwir_fpga_top.v` targeting Xilinx Artix-7 `XC7A50T-2FGG484I`), where **`lwir_fpga_core` and all 21 RTL submodules beneath it (22 Verilog files total)** are pre-compiled into a **Verilator DPI-C Protected Compiled Module** (`demo/lib/liblwir_fpga_core_lib.{a,so}` + `demo/lib/lwir_fpga_core_lib.sv`), while the Artix-7 board-level wrappers and full-chip testbench remain open Verilog for standalone evaluation and integration.

---

## 1. High-Level System & Compiled-Core Architecture

### 1.1 Open Top-Level Layer vs. Pre-Compiled Digital Core

The demo package partitions the FPGA cleanly at the `lwir_fpga_top` ↔ `lwir_fpga_core` boundary:

- **Open Artix-7 Physical IP & I/O Wrapper Layer (`demo/rtl/`)** — 0 warnings under `verilator --lint-only -Wall`:
  - `lwir_fpga_top.v` — Complete chip-level interconnect connecting external pins, clocking/DDR3/IOBUF wrappers, status LEDs, and `lwir_fpga_core`.
  - `lwir_mig_ddr3_wrap.v` — Xilinx `mig_7series_0` DDR3-800 16-bit controller wrapper (`ui_clk = 100 MHz`, simulation Native UI pass-through).
  - `lwir_clk_gen.v` — Xilinx `MMCME2_ADV` + 4× `BUFG` wrapper (`pix_clk = 27 MHz`, `qspi_clk = 50 MHz`, `disp_clk = 40 MHz`).
  - `lwir_iobuf_quad.v` — 4-bit bidirectional `IOBUF` pad wrapper for `mcu_io[3:0]` and `flash_io[3:0]`.
  - `lwir_fpga_core.v` — Thin parameter-preserving Verilog adapter (`H_ACTIVE=640`, `H_BLANK_RX=32`, `H_BLANK_DISP=48`, `V_BLANK_DISP=12`) instantiating `lwir_fpga_core_lib`.
- **Pre-Compiled Verilator Protected Core (`demo/lib/`)** — compiled from all 22 core RTL files (`lwir_fpga_core` + 21 internal submodules) via `verilator --protect-lib lwir_fpga_core_lib`:
  - `lwir_fpga_core_lib.sv` — Auto-generated SystemVerilog DPI-C wrapper exposing only the `lwir_fpga_core` boundary ports.
  - `liblwir_fpga_core_lib.a` — Compiled static C++ library (for direct Verilator static linking).
  - `liblwir_fpga_core_lib.so` — Compiled shared library (for dynamic IEEE 1800 DPI-C loading in Synopsys VCS, Cadence NC-Verilog/Xcelium, etc.).

### 1.2 Compiled-Core Boundary & DPI-C Execution Model

```mermaid
flowchart TB
    subgraph TB["Open Full-Chip Testbench (demo/tb/tb_lwir_fpga_top_verify.v)"]
        SENS_M["Sensor RAW Driver (25 MHz)"]
        MCU_M["STM32 QSPI/SPI Master BFM"]
        DDR_M["MIG Native UI + 16MB DDR3 Model"]
        FLASH_M["QSPI NOR Flash Model (UG470 + 0xEB/0x9F)"]
        DISP_M["Display Output Monitor (40 MHz)"]
    end

    subgraph TOP["Open Top-Level RTL (demo/rtl/lwir_fpga_top.v)"]
        MIGW["lwir_mig_ddr3_wrap.v"]
        CLKG["lwir_clk_gen.v"]
        IOB["lwir_iobuf_quad.v (x2 in SYNTHESIS)"]
        COREW["lwir_fpga_core.v<br/>(Parameter-Preserving Wrapper)"]
    end

    subgraph LIB["Verilator Compiled Module (demo/lib/)"]
        SVW["lwir_fpga_core_lib.sv<br/>(DPI-C combo_update / seq_update)"]
        BIN["liblwir_fpga_core_lib.a / .so<br/>(22 Compiled & Obfuscated Core Modules:<br/>RX FIFO, 2D Shading, NUC, BPR, Hist, 3DNR,<br/>5x5 DDE, AGC, DTG, OSD, 6-Port MIG, QSPI, RegBank)"]
    end

    TB <--> TOP
    MIGW <--> COREW
    CLKG --> COREW
    COREW <--> SVW
    SVW <== "DPI-C Calls" ==> BIN
```

Key properties of the compiled module:
- **Multi-Clock & Async-Reset Fidelity**: Verilator automatically classifies all 8 clock/async-reset inputs (`sensor_pclk`, `pix_clk`, `ui_clk`, `ui_rst_n`, `qspi_clk`, `disp_clk`, `mcu_sck`, `mcu_cs_n`) into `lwir_fpga_core_lib_protectlib_seq_update`, and all data/control ports into `lwir_fpga_core_lib_protectlib_combo_update`, achieving **0-LSB bit-exact equivalence** to full-source RTL simulation across all 5 asynchronous clock domains.
- **IP Protection**: Built with `--protect-lib` and `--protect-key`, all internal module hierarchy, signal names, and C++ class identifiers are hashed/obfuscated. No internal core RTL source files exist inside `demo/`.
- **Fixed Elaboration Parameters**: Core parameters (`H_ACTIVE=640`, `H_BLANK_RX=32`, `H_BLANK_DISP=48`, `V_BLANK_DISP=12`) are elaborated into the binary at build time; `demo/rtl/lwir_fpga_core.v` verifies at `initial` time that instantiating parameters match the compiled library.
- **Waveform Dumping (`--dump-wave`)**: Running simulation with `--dump-wave` dumps all `lwir_fpga_top` pins, wrapper interconnects, and `lwir_fpga_core` boundary/tap ports (`tap_bpr_*`, `tap_nr3d_*`, `tap_dde_*`, `tap_agc_*`, `stat_*`) into FST/VCD/FSDB while keeping internal core nodes opaque.

### 1.3 Internal Digital Core Dataflow (Encapsulated Inside `liblwir_fpga_core_lib`)

```mermaid
flowchart LR
    subgraph EXT_IN["External Sensor (sensor_pclk: 25-27 MHz)"]
        SENS["Boson+ 640 (16b, 640x512)<br/>or ATTO640D (14b, 640x480)"]
    end

    subgraph PIX["Pixel-Rate Pipeline (pix_clk: 27 MHz)"]
        RXF["lwir_sensor_rx_fifo<br/>(14b Zero-Ext + 2048x17b Async FIFO)"]
        UNP0["lwir_ddr_unpack_64b<br/>(128b -> 64b NUC)"]
        SHAD["lwir_shading_2d<br/>(16x16 Ping-Pong + Coord ROM)"]
        NUC["lwir_nuc_engine<br/>(1D Interp + 2D Shading + Q4.12)"]
        BPR["lwir_bpr_3x3<br/>(2-LB + Dual Batcher Sort)"]
        HIST["lwir_histogram<br/>(Ping-Pong 4096/1024-bin)"]
        UNP1["lwir_ddr_unpack_16b<br/>(128b -> 16b Ref)"]
        NR3D["lwir_3dnr<br/>(Motion IIR + 8-st Div)"]
        PCK2["lwir_ddr_pack_16b<br/>(16b -> 128b + 16 pad)"]
        DDE["lwir_dde_5x5<br/>(4-LB Bilateral + 16-st Div)"]
        AGC["lwir_agc_lut<br/>(Ping-Pong 4096 / 1024-Interp)"]
        PCK3["lwir_ddr_pack_16b<br/>(8b->16b -> 128b + 16 pad)"]
    end

    subgraph UI["DDR3 Memory Subsystem (ui_clk: 100 MHz)"]
        MIG["lwir_mig_arbiter_6port<br/>6x Async FIFO (128b x 512)<br/>Two-Level Watermark RR<br/>32-Beat Zero-Row-Cross FSM"]
        DDR["External MIG 7-Series<br/>Native UI (4:1, 128b)<br/>& DDR3-800 SDRAM"]
    end

    subgraph DISP["Display Pipeline (disp_clk: 25-65 MHz)"]
        DTG["lwir_disp_timing_gen<br/>(640x512 / 640x480 Timing)"]
        UNP4["lwir_ddr_unpack_16b<br/>(128b -> 16b Disp)"]
        OSD["lwir_osd_disp<br/>(Gray8 / YUV422 / RGB565<br/>Ironbow + 4KB OSD + Alpha)"]
    end

    subgraph CTRL["STM32 Control & QSPI Flash"]
        MCU["lwir_mcu_qspi_slave<br/>(mcu_sck: Quad & Single SPI)"]
        REG["lwir_reg_bank<br/>(24b Map + Shadow Regs<br/>VSYNC Atomic Latch)"]
        QSPI["lwir_qspi_flash_ctrl<br/>(qspi_clk: STARTUPE2 + UG470<br/>Port A DMA / Port B Proxy)"]
    end

    SENS --> RXF
    RXF --> NUC
    MIG -- "Port 0: NUC_RD (64b/px)" --> UNP0 --> NUC
    SHAD --> NUC
    NUC --> BPR
    BPR --> HIST
    BPR --> NR3D
    MIG -- "Port 1: 3DNR_RD (Slot 0/1)" --> UNP1 --> NR3D
    NR3D --> PCK2 -- "Port 2: 3DNR_WR (Slot 0/1)" --> MIG
    NR3D --> DDE --> AGC --> PCK3 -- "Port 3: DISP_WR (Slot 2/3/4)" --> MIG
    MIG -- "Port 4: DISP_RD (Slot 2/3/4)" --> UNP4 --> OSD
    DTG --> UNP4
    DTG --> OSD
    MIG <--> DDR

    MCU <--> REG
    REG -. "Shadow -> Active @ VSYNC Fall" .-> PIX
    REG -. "Shading / AGC / OSD Writes" .-> SHAD
    REG -. "AGC LUT Write" .-> AGC
    REG -. "OSD RAM Write" .-> OSD
    HIST -. "Histogram Read (ui_clk)" .-> REG
    REG <--> QSPI
    QSPI -- "Port 5: QSPI_WR (BG DMA)" --> MIG
```

---

## 2. Clock Domains, Reset Strategy & CDC Boundaries

### 2.1 Clock Domains (`demo/rtl/lwir_clk_gen.v`)

| Clock | Frequency | Source | Modules Driven (Inside Compiled Core) |
| :--- | :---: | :--- | :--- |
| `sensor_pclk` | 25–27 MHz | External CMOS sensor | Front half of `lwir_sensor_rx_fifo` (`lwir_sensor_rx` + write port of elasticity FIFO) |
| `pix_clk` | 27 MHz | `MMCME2_ADV` (`CLKOUT0`) | Read side of `lwir_sensor_rx_fifo`, `lwir_ddr_unpack_64b`, `lwir_nuc_engine`, `lwir_shading_2d`, `lwir_bpr_3x3`, `lwir_histogram` (Port A), `lwir_ddr_unpack_16b` (3DNR), `lwir_3dnr`, `lwir_ddr_pack_16b` (3DNR & DISP), `lwir_dde_5x5`, `lwir_agc_lut` (read) |
| `ui_clk` | 100 MHz | MIG 7-Series (4:1 UI) | `lwir_mig_arbiter_6port`, `lwir_reg_bank`, `lwir_histogram` (Port B clear/read), `lwir_agc_lut` (write), `lwir_osd_disp` (write), 3DNR Ping-Pong & Display Triple-Buffer controllers |
| `qspi_clk` | ≤ 50 MHz | `MMCME2_ADV` (`CLKOUT1`) | `lwir_qspi_flash_ctrl` (`STARTUPE2` `USRCCLKO`), Port 5 FIFO write side |
| `disp_clk` | 25–65 MHz | `MMCME2_ADV` (`CLKOUT2`) | `lwir_disp_timing_gen`, `lwir_ddr_unpack_16b` (Display), `lwir_osd_disp` (read & output), Port 4 FIFO read side |
| `mcu_sck` | 25–50 MHz | External STM32 Master | Shift-register front-end of `lwir_mcu_qspi_slave` |

### 2.2 Reset Architecture

- **Hard Reset (`sys_rst_n`)**: Resets all logic including `lwir_mcu_qspi_slave` and `lwir_reg_bank`.
- **Soft Reset (`SYS_SOFT_RESET`, reg `0x00_0008` = `0x55AA`)**:
  - `lwir_reg_bank` emits `soft_reset_pulse`, stretched to 8 `ui_clk` cycles (`80 ns`) inside `lwir_fpga_core`.
  - Five dedicated `lwir_rst_sync` bridges generate `pipe_rst_n_ui`, `pipe_rst_n_pix`, `pipe_rst_n_disp`, `pipe_rst_n_qspi`, and `pipe_rst_n_sens`.
  - Resets the video pipeline, MIG arbiter, QSPI Flash controller, and all Async FIFOs while keeping `lwir_mcu_qspi_slave` and `lwir_reg_bank` alive.

### 2.3 Clock Domain Crossing (CDC) Inventory

| Crossing | Signals | Protection Mechanism |
| :--- | :--- | :--- |
| `sensor_pclk → pix_clk` | Raw sensor video pixels | `lwir_async_fifo` (`17b × 2048` Gray-code FIFO inside `lwir_sensor_rx_fifo`) |
| `ui_clk ↔ pix_clk` (DDR3) | Ports 0, 1, 2, 3 video/NUC streams | 4 × `lwir_async_fifo` (`128b × 512`) inside `lwir_mig_arbiter_6port` |
| `ui_clk → disp_clk` (DDR3) | Port 4 display stream | `lwir_async_fifo` (`128b × 512`) inside `lwir_mig_arbiter_6port` |
| `qspi_clk → ui_clk` (DDR3) | Port 5 QSPI DMA stream | `lwir_async_fifo` (`128b × 512`) inside `lwir_mig_arbiter_6port` |
| `ui_clk → pix_clk` (Shading) | 16×16 Shading Grid writes | `lwir_async_fifo` (`24b × 16`, `u_shading_wr_cdc`) |
| `mcu_sck ↔ ui_clk` | Register bus writes/reads | Toggle-handshake + 2 × `lwir_sync_2ff` inside `lwir_mcu_qspi_slave` |
| `pix_clk → ui_clk` | `rx_vsync` falling edge | `lwir_sync_2ff` in `lwir_reg_bank` → triggers atomic Shadow → Active latch |
| `ui_clk → pix_clk/disp_clk` | Active control registers | Quasi-static during active frame; updated only during V-blanking |
| `ui_clk ↔ qspi_clk` | DMA start, Proxy TX/RX, Status | Toggle-handshakes + `lwir_sync_2ff` bridges inside `lwir_fpga_core` |
| `ui_clk ↔ disp_clk` | `disp_has_frame`, `p4_frame_sync` | `lwir_sync_2ff` bridges inside `lwir_fpga_core` & `lwir_mig_arbiter_6port` |

---

## 3. Pixel-Rate Image Processing Pipeline (Compiled Inside `lwir_fpga_core_lib`)

Every stage operates at **1 pixel/clock** continuous throughput (`pix_clk = 27 MHz`, covering 640×512 @ 60 Hz = 19.66 Mpix/s):

1. **Sensor RX + Elasticity FIFO**: Supports FLIR Boson+ 640 (`640×512`, 16-bit) and Lynred ATTO640D-04+ (`640×480`, 14-bit zero-extended), monitors frame geometry (`stat_rx_err_frame_cnt`), and outputs bubble-free 640-cycle active lines.
2. **DDR3 Port 0 Unpacker (`64b/px`)**: Zero-latency 128b → 64b NUC word unpacker armed by `act_latch_pulse` / V-blank prefetch.
3. **2D Separable Shading Engine (`16×16`)**: Zero-divider coordinate ROMs + 4-parity BRAM sub-banks enabling conflict-free single-cycle 2×2 bilinear fetch (4-cycle pipeline, 0 MB/s DDR3 bandwidth).
4. **Dual-Temperature NUC Engine**: 7-cycle pipeline performing Q0.16 linear FPN interpolation, 2D shading addition, Q4.12 signed DSP48E1 gain multiply, rounding, and `uint16` saturation.
5. **3×3 Bad Pixel Replacement (BPR)**: 2-line buffer with exact edge replication, 24-cycle auto-flush H-blank, and dual pipelined 8-element Batcher Odd-Even Mergesort networks (handling both static mask and dynamic threshold triggers).
6. **Ping-Pong Histogram (`4096 / 1024-bin`)**: Dual-bank True Dual-Port BRAM with 1-cycle RMW hazard forwarding on `pix_clk` and 100 MHz `ui_clk` hardware auto-clear + MCU readback (`0x02_0000..0x02_3FFF`).
7. **3DNR Temporal IIR + DDR3 Ping-Pong (Slots 0 ↔ 1)**: 11-cycle motion-adaptive IIR with 8-stage pipelined restoring divider reading previous frame via MIG Port 1 and writing filtered output via Port 2.
8. **5×5 Spatial Bilateral DDE**: 4-line buffer with shift-only spatial/range weights, 16-stage pipelined restoring divider, soft-coring deadzone, and halo clip.
9. **Ping-Pong AGC Tone Mapping LUT**: Interleaved even/odd BRAM supporting 4096-entry direct lookup or 1024-entry hardware linear interpolation, packed to MIG Port 3 (`DISP_WR`).
10. **Triple-Buffered Display Output & OSD**: Tear-free Slots 2/3/4 arbitration (`pix_clk` ↔ `disp_clk`), Display Timing Gen, 4 KB OSD RAM + crosshair + 4-level alpha + Ironbow/Gray8/YUV422/RGB565 formatting.

---

## 4. DDR3 MIG Native 6-Port Memory Subsystem

MIG 7-Series runs in **4:1 mode** (`ui_clk = 100 MHz`, `128-bit = 16 bytes` per beat, `app_addr` increments by `8` per beat). Every transaction is a fixed **32-beat burst (`512 bytes`)** guaranteeing **zero 2 KB DDR3 row crossings**:

| Port | Name | Dir | Priority | Pixel Width | Bursts / 640-px Line | Active + Pad Beats | `app_addr[27:0]` Bit-Slicing Formula |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **0** | `NUC_RD` | Read | Level 1 (RR) | 64-bit | 10 bursts (5120 B) | 320 active + 0 pad | `{slot[8:2], line_y[8:0], burst_x[3:0], beat[4:0], 3'b000}` (4 MB slot) |
| **1** | `3DNR_RD` | Read | Level 1 (RR) | 16-bit | 3 bursts (1536 B) | 80 active + 16 pad | `{slot[8:0], line_y[8:0], burst_x[1:0], beat[4:0], 3'b000}` (1 MB slot) |
| **2** | `3DNR_WR` | Write | Level 1 (RR) | 16-bit | 3 bursts (1536 B) | 80 active + 16 pad | `{slot[8:0], line_y[8:0], burst_x[1:0], beat[4:0], 3'b000}` (1 MB slot) |
| **3** | `DISP_WR` | Write | Level 1 (RR) | 16-bit | 3 bursts (1536 B) | 80 active + 16 pad | `{slot[8:0], line_y[8:0], burst_x[1:0], beat[4:0], 3'b000}` (1 MB slot) |
| **4** | `DISP_RD` | Read | Level 1 (RR) | 16-bit | 3 bursts (1536 B) | 80 active + 16 pad | `{slot[8:0], line_y[8:0], burst_x[1:0], beat[4:0], 3'b000}` (1 MB slot) |
| **5** | `QSPI_WR` | Write | Level 2 (BG) | 128-bit | Linear 512 B blocks | 32 beats / block | `{dma_base[27:8] + burst_cnt, beat[4:0], 3'b000}` |

---

## 5. QSPI NOR Flash & STM32 Control Interface

- **QSPI Flash Controller**: Models UG470 `STARTUPE2` 3-clock absorption + 8 dummy clocks with `flash_cs_n = 1` after `EOS`, Port A Quad Fast Read (`0xEB`) DMA into MIG Port 5, and Port B Maintenance Proxy (`0x55AA_A55A` unlock) for byte-level SPI access.
- **STM32 QSPI/SPI Slave**: Quad SPI (`0x32` write / `0x6B` read) and Single-SPI fallback (`0x02` write / `0x03` read) with tear-free Shadow → Active VSYNC atomic latching.

| Address Range | Access | Target Block |
| :--- | :---: | :--- |
| `0x00_0000 – 0x00_001C` | RO / RW / RW1C | `SYS_BUILD_ID` (`0x20261207`), `SYS_HW_STATUS`, `SYS_SOFT_RESET` (`0x55AA`), `SENSOR_SEL`, `V_ACTIVE_CFG`, `INT_STATUS_ACK`, `STAT_RX_GEOM`, `STAT_FIFO_FLAGS` |
| `0x00_0100 – 0x00_0114` | RW / WO | `NUC_CTRL`, `NUC_ACTIVE0_ADDR`, `NUC_ACTIVE1_ADDR`, `NUC_ALPHA_Q16`, `NUC_SHADING_CFG`, `SHADOW_COMMIT` |
| `0x00_0200 – 0x00_0210` | RW | `BPR_CTRL_THRES`, `NR3D_CTRL_PARAM`, `DDE_CTRL_GAIN`, `DISP_OUT_FORMAT`, `AGC_LUT_BANK_SEL` |
| `0x00_0300 – 0x00_0314` | RW | `DMA_SRC_FLASH_ADDR`, `DMA_DST_DDR_ADDR`, `DMA_TRANS_LEN`, `DMA_START_STATUS`, `MAINT_MODE_KEY`, `PROXY_SPI_DATA` |
| `0x01_0000 – 0x01_03FF` | WO | `SHADING_GRID_BUF` (256 × 16-bit Inactive Bank) |
| `0x02_0000 – 0x02_3FFF` | RO | `HISTOGRAM_PINGPONG` (4096 × 20-bit Completed Bank) |
| `0x03_0000 – 0x03_3FFF` | WO | `AGC_LUT_INACTIVE` (4096 × 8-bit Inactive Bank) |
| `0x04_0000 – 0x04_0FFF` | WO | `OSD_CHAR_BUFFER` (4 KB OSD RAM) |

---

## 6. Simulation & Verification Integration Guide

Run the standalone full-chip verification directly from the repository root (no internal core RTL source needed; `vectors/` and `sim_out/` are generated automatically):

```bash
# Default (Verilator static linking against lib/liblwir_fpga_core_lib.a)
python3 scripts/run_demo_verify.py

# With FST waveform dump of lwir_fpga_top & core boundary signals
python3 scripts/run_demo_verify.py --dump-wave

# Synopsys VCS (dynamic DPI-C loading via -sv_lib lib/liblwir_fpga_core_lib)
python3 scripts/run_demo_verify.py --sim vcs --dump-wave --wave-format fsdb

# Cadence NC-Verilog (dynamic DPI-C loading via -sv_lib lib/liblwir_fpga_core_lib.so)
python3 scripts/run_demo_verify.py --sim ncverilog
```

---

## 7. Package File-to-Module Quick Reference

| Directory / File | Role |
| :--- | :--- |
| `lib/lwir_fpga_core_lib.sv` | Verilator-generated SystemVerilog DPI-C wrapper for `lwir_fpga_core` |
| `lib/liblwir_fpga_core_lib.a` | Pre-compiled static library encapsulating all 22 digital core RTL modules (Verilator linking) |
| `lib/liblwir_fpga_core_lib.so` | Pre-compiled shared library encapsulating all 22 digital core RTL modules (VCS / NC-Verilog / DPI) |
| `rtl/lwir_fpga_top.v` | Open Artix-7 XC7A50T chip top-level instantiating wrappers and `lwir_fpga_core` |
| `rtl/lwir_fpga_core.v` | Thin parameter-preserving Verilog adapter wrapping `lwir_fpga_core_lib` |
| `rtl/lwir_clk_gen.v`, `lwir_mig_ddr3_wrap.v`, `lwir_iobuf_quad.v` | Open Artix-7 clocking, MIG DDR3-800, and bidirectional IOBUF wrappers |
| `tb/tb_lwir_fpga_top_verify.v` | Full-chip testbench (`DUT = lwir_fpga_top` + compiled `lwir_fpga_core`) with DDR3, Flash, STM32, Sensor, and Display models |
| `scripts/run_demo_verify.py` | End-to-end demo verification runner (Lint + Vectors + Golden Model + Full-Chip Compiled-Core Sim + 0-LSB Comparator) |
| `scripts/gen_nuc_bpr_vectors.py`, `lwir_golden_model.py`, `compare_rtl_vs_python.py`, `view_hex_image.py` | Standalone vector generation, bit-exact golden reference, pixel comparator, and zero-dependency PNG exporter |
| `docs/FPGA_RTL_Architecture.md`, `docs/Simulation_Visual_Showcase.md`, `docs/FPGA_Synth_PnR_Report.md` | Architecture guide, visual/quantitative simulation showcase, and Vivado Synthesis/P&R timing & utilization report |

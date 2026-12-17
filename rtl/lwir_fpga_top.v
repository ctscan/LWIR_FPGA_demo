`timescale 1ns / 1ps
// =============================================================================
// Module: lwir_fpga_top
// Description:
//   Complete Synthesizable Xilinx Artix-7 XC7A50T-2FGG484I Top-Level FPGA
//   (SPEC-FPGA-LWIR-001).
//
//   Contains EVERY functional block belonging inside the Artix-7 XC7A50T:
//     1. lwir_mig_ddr3_wrap  : MIG 7-Series DDR3-800 16-bit IP (mig_7series_0)
//     2. lwir_clk_gen        : MMCME2_ADV + BUFG (pix_clk / qspi_clk / disp_clk)
//     3. lwir_iobuf_quad x2  : Bidirectional IOBUF pads for STM32 QSPI & Flash
//     4. ODDR                : Forwarded disp_clk_out & glitch-free Flash CCLK
//     5. lwir_fpga_core      : All 20 digital blocks (Sensor RX Elasticity FIFO,
//                              NUC 1D+2D, 3x3 BPR, Ping-Pong Histogram, 3DNR,
//                              5x5 Bilateral DDE, AGC LUT, Triple-Buffered Display
//                              Timing Gen + OSD, MIG 6-Port Watermark RR Arbiter,
//                              QSPI Flash STARTUPE2 + Port A/B, STM32 QSPI/SPI
//                              Slave + Shadow Reg Bank + 5-Domain Soft Reset).
//
//   Build Modes:
//     - Vivado Synthesis (`SYNTHESIS defined automatically): exposes 100% pure
//       Artix-7 XC7A50T physical pins (DDR3, Sensor, Display, QSPI Flash, STM32
//       QSPI, 200MHz diff clock, Reset, Status LEDs) with ZERO sim/tap ports.
//     - Verilator Simulation (`SYNTHESIS undefined): exposes clean behavioral
//       MIG/clock/split-IO hooks for full-chip tb_lwir_fpga_top_verify.
// =============================================================================
module lwir_fpga_top #(
    parameter H_ACTIVE     = 640,
    parameter H_BLANK_RX   = 32,
    parameter H_BLANK_DISP = 48,
    parameter V_BLANK_DISP = 12
) (
    // Board 200 MHz Differential Reference Clock & Async Active-Low Reset
    input  wire         sys_clk_200m_p,
    input  wire         sys_clk_200m_n,
    input  wire         sys_rst_n,

    // External LWIR Sensor Parallel CMOS Interface (Boson+ 640 16b / ATTO640D 14b)
    input  wire         sensor_pclk,
    input  wire         in_vsync,
    input  wire         in_hsync,
    input  wire         in_de,
    input  wire [15:0]  in_raw_px,

    // External Display Output Interface (disp_clk domain)
    output wire         disp_clk_out,
    output wire         disp_vsync,
    output wire         disp_hsync,
    output wire         disp_de,
    output wire [15:0]  disp_px,

    // STM32 Register-Mapped QSPI / Single-SPI Slave Interface (7 pins)
    input  wire         mcu_sck,
    input  wire         mcu_cs_n,
`ifdef SYNTHESIS
    inout  wire [3:0]   mcu_io,
`else
    input  wire [3:0]   mcu_io_i,
    output wire [3:0]   mcu_io_o,
    output wire [3:0]   mcu_io_oe,
`endif
    output wire         vsync_irq,

    // QSPI NOR Flash Single-Master Interface (dedicated CCLK driven via STARTUPE2)
    output wire         flash_cs_n,
`ifdef SYNTHESIS
    inout  wire [3:0]   flash_io,
`else
    output wire         flash_cclk_pin,
    output wire [3:0]   flash_io_o,
    output wire [3:0]   flash_io_oe,
    input  wire [3:0]   flash_io_i,
`endif

    // Board Status LEDs
    output wire         led_pll_locked,
    output wire         led_ddr3_calib,
    output wire         led_eos_done,

`ifdef SYNTHESIS
    // Physical 16-bit DDR3-800 SDRAM Pins (MT41K128M16JT, 256 MB / 2 Gb)
    inout  wire [15:0]  ddr3_dq,
    inout  wire [1:0]   ddr3_dqs_n,
    inout  wire [1:0]   ddr3_dqs_p,
    output wire [13:0]  ddr3_addr,
    output wire [2:0]   ddr3_ba,
    output wire         ddr3_ras_n,
    output wire         ddr3_cas_n,
    output wire         ddr3_we_n,
    output wire         ddr3_reset_n,
    output wire [0:0]   ddr3_ck_p,
    output wire [0:0]   ddr3_ck_n,
    output wire [0:0]   ddr3_cke,
    output wire [0:0]   ddr3_cs_n,
    output wire [1:0]   ddr3_dm,
    output wire [0:0]   ddr3_odt
`else
    // Simulation-Only Hooks (stripped automatically by Vivado `SYNTHESIS)
    input  wire         ui_clk,
    input  wire         sim_pix_clk,
    input  wire         sim_qspi_clk,
    input  wire         sim_disp_clk,
    input  wire         sim_pll_locked,
    input  wire         sim_eos_in,
    input  wire         mig_init_calib_complete,
    output wire [27:0]  app_addr,
    output wire [2:0]   app_cmd,
    output wire         app_en,
    input  wire         app_rdy,
    output wire [127:0] app_wdf_data,
    output wire         app_wdf_wren,
    output wire         app_wdf_end,
    output wire [15:0]  app_wdf_mask,
    input  wire         app_wdf_rdy,
    input  wire [127:0] app_rd_data,
    input  wire         app_rd_data_valid,
    output wire         tap_bpr_vsync,
    output wire         tap_bpr_de,
    output wire [15:0]  tap_bpr_px,
    output wire         tap_nr3d_de,
    output wire [15:0]  tap_nr3d_px,
    output wire         tap_dde_de,
    output wire [15:0]  tap_dde_px,
    output wire         tap_agc_de,
    output wire [7:0]   tap_agc_u8,
    output wire [15:0]  stat_rx_frame_cnt,
    output wire [15:0]  stat_rx_err_frame_cnt,
    output wire         stat_rx_fifo_overflow,
    output wire         stat_rx_fifo_underflow,
    output wire [5:0]   stat_mig_fifo_overflow,
    output wire [5:0]   stat_mig_fifo_underflow,
    output wire [31:0]  stat_mig_burst_cnt,
    output wire         stat_eos_done,
    output wire [3:0]   stat_dummy_clk_cnt
`endif
);

    // =========================================================================
    // Internal Wires between Artix-7 IP Wrappers and lwir_fpga_core
    // =========================================================================
    wire         mig_ui_clk;
    wire         mig_ui_rst_n;
    wire         mig_calib_done;
    wire         pix_clk, qspi_clk, disp_clk, pll_locked;

    wire [27:0]  core_app_addr;
    wire [2:0]   core_app_cmd;
    wire         core_app_en;
    wire         core_app_rdy;
    wire [127:0] core_app_wdf_data;
    wire         core_app_wdf_wren;
    wire         core_app_wdf_end;
    wire [15:0]  core_app_wdf_mask;
    wire         core_app_wdf_rdy;
    wire [127:0] core_app_rd_data;
    wire         core_app_rd_data_valid;

    wire [3:0]   core_mcu_io_i, core_mcu_io_o, core_mcu_io_oe;
    wire [3:0]   core_flash_io_i, core_flash_io_o, core_flash_io_oe;
    wire         core_flash_cclk_pin;
    wire         core_eos_done;

`ifdef SYNTHESIS
    wire         core_tap_bpr_vsync, core_tap_bpr_de, core_tap_nr3d_de, core_tap_dde_de, core_tap_agc_de;
    wire [15:0]  core_tap_bpr_px, core_tap_nr3d_px, core_tap_dde_px;
    wire [7:0]   core_tap_agc_u8;
    wire [15:0]  core_stat_rx_frame_cnt, core_stat_rx_err_frame_cnt;
    wire         core_stat_rx_ovf, core_stat_rx_udf;
    wire [5:0]   core_stat_mig_ovf, core_stat_mig_udf;
    wire [31:0]  core_stat_mig_burst_cnt;
    wire [3:0]   core_stat_dummy_clk_cnt;
`endif

    // =========================================================================
    // 1. Artix-7 MIG 7-Series DDR3-800 Controller Wrapper (mig_7series_0)
    // =========================================================================
    lwir_mig_ddr3_wrap u_mig_ddr3 (
        .sys_clk_200m_p          (sys_clk_200m_p),
        .sys_clk_200m_n          (sys_clk_200m_n),
        .sys_rst_n               (sys_rst_n),
        .ui_clk                  (mig_ui_clk),
        .ui_rst_n                (mig_ui_rst_n),
        .init_calib_complete     (mig_calib_done),
        .app_addr                (core_app_addr),
        .app_cmd                 (core_app_cmd),
        .app_en                  (core_app_en),
        .app_rdy                 (core_app_rdy),
        .app_wdf_data            (core_app_wdf_data),
        .app_wdf_wren            (core_app_wdf_wren),
        .app_wdf_end             (core_app_wdf_end),
        .app_wdf_mask            (core_app_wdf_mask),
        .app_wdf_rdy             (core_app_wdf_rdy),
        .app_rd_data             (core_app_rd_data),
        .app_rd_data_valid       (core_app_rd_data_valid),
`ifdef SYNTHESIS
        .ddr3_dq                 (ddr3_dq),
        .ddr3_dqs_n              (ddr3_dqs_n),
        .ddr3_dqs_p              (ddr3_dqs_p),
        .ddr3_addr               (ddr3_addr),
        .ddr3_ba                 (ddr3_ba),
        .ddr3_ras_n              (ddr3_ras_n),
        .ddr3_cas_n              (ddr3_cas_n),
        .ddr3_we_n               (ddr3_we_n),
        .ddr3_reset_n            (ddr3_reset_n),
        .ddr3_ck_p               (ddr3_ck_p),
        .ddr3_ck_n               (ddr3_ck_n),
        .ddr3_cke                (ddr3_cke),
        .ddr3_cs_n               (ddr3_cs_n),
        .ddr3_dm                 (ddr3_dm),
        .ddr3_odt                (ddr3_odt)
`else
        .sim_ui_clk              (ui_clk),
        .sim_init_calib_complete (mig_init_calib_complete),
        .sim_app_addr            (app_addr),
        .sim_app_cmd             (app_cmd),
        .sim_app_en              (app_en),
        .sim_app_rdy             (app_rdy),
        .sim_app_wdf_data        (app_wdf_data),
        .sim_app_wdf_wren        (app_wdf_wren),
        .sim_app_wdf_end         (app_wdf_end),
        .sim_app_wdf_mask        (app_wdf_mask),
        .sim_app_wdf_rdy         (app_wdf_rdy),
        .sim_app_rd_data         (app_rd_data),
        .sim_app_rd_data_valid   (app_rd_data_valid)
`endif
    );

    // =========================================================================
    // 2. Artix-7 Clocking Infrastructure (MMCME2_ADV + BUFG)
    // =========================================================================
    lwir_clk_gen u_clk_gen (
        .clk_in_100m    (mig_ui_clk),
        .rst_n          (mig_ui_rst_n),
`ifdef SYNTHESIS
        .sim_pix_clk    (1'b0),
        .sim_qspi_clk   (1'b0),
        .sim_disp_clk   (1'b0),
        .sim_pll_locked (1'b0),
`else
        .sim_pix_clk    (sim_pix_clk),
        .sim_qspi_clk   (sim_qspi_clk),
        .sim_disp_clk   (sim_disp_clk),
        .sim_pll_locked (sim_pll_locked),
`endif
        .pix_clk        (pix_clk),
        .qspi_clk       (qspi_clk),
        .disp_clk       (disp_clk),
        .pll_locked     (pll_locked)
    );

    // Forwarded Display Pixel Clock Output (dedicated Xilinx ODDR in synthesis)
`ifdef SYNTHESIS
    ODDR #(
        .DDR_CLK_EDGE ("SAME_EDGE"),
        .INIT         (1'b0),
        .SRTYPE       ("ASYNC")
    ) u_disp_clk_oddr (
        .Q  (disp_clk_out),
        .C  (disp_clk),
        .CE (1'b1),
        .D1 (1'b1),
        .D2 (1'b0),
        .R  (~mig_ui_rst_n),
        .S  (1'b0)
    );
`else
    assign disp_clk_out = disp_clk;
`endif

    // =========================================================================
    // 3. Bidirectional Quad IOBUF Pads (STM32 QSPI Slave & QSPI NOR Flash)
    // =========================================================================
`ifdef SYNTHESIS
    lwir_iobuf_quad u_mcu_iobuf (
        .io_pad (mcu_io),
        .io_o   (core_mcu_io_o),
        .io_oe  (core_mcu_io_oe),
        .io_i   (core_mcu_io_i)
    );

    lwir_iobuf_quad u_flash_iobuf (
        .io_pad (flash_io),
        .io_o   (core_flash_io_o),
        .io_oe  (core_flash_io_oe),
        .io_i   (core_flash_io_i)
    );
`else
    assign core_mcu_io_i   = mcu_io_i;
    assign mcu_io_o        = core_mcu_io_o;
    assign mcu_io_oe       = core_mcu_io_oe;

    assign core_flash_io_i = flash_io_i;
    assign flash_io_o      = core_flash_io_o;
    assign flash_io_oe     = core_flash_io_oe;
    assign flash_cclk_pin  = core_flash_cclk_pin;
`endif

    // =========================================================================
    // 4. Complete Synthesizable Digital Core (20 Internal Functional Blocks)
    // =========================================================================
    lwir_fpga_core #(
        .H_ACTIVE     (H_ACTIVE),
        .H_BLANK_RX   (H_BLANK_RX),
        .H_BLANK_DISP (H_BLANK_DISP),
        .V_BLANK_DISP (V_BLANK_DISP)
    ) u_fpga_core (
        .sensor_pclk             (sensor_pclk),
        .pix_clk                 (pix_clk),
        .ui_clk                  (mig_ui_clk),
        .ui_rst_n                (mig_ui_rst_n),
        .qspi_clk                (qspi_clk),
        .disp_clk                (disp_clk),
        .pll_locked              (pll_locked),
        .mig_init_calib_complete (mig_calib_done),
`ifdef SYNTHESIS
        .sim_eos_in              (1'b0),
`else
        .sim_eos_in              (sim_eos_in),
`endif
        .in_vsync                (in_vsync),
        .in_hsync                (in_hsync),
        .in_de                   (in_de),
        .in_raw_px               (in_raw_px),
        .disp_vsync              (disp_vsync),
        .disp_hsync              (disp_hsync),
        .disp_de                 (disp_de),
        .disp_px                 (disp_px),
        .mcu_sck                 (mcu_sck),
        .mcu_cs_n                (mcu_cs_n),
        .mcu_io_i                (core_mcu_io_i),
        .mcu_io_o                (core_mcu_io_o),
        .mcu_io_oe               (core_mcu_io_oe),
        .vsync_irq               (vsync_irq),
        .flash_cs_n              (flash_cs_n),
        .flash_cclk_pin          (core_flash_cclk_pin),
        .flash_io_o              (core_flash_io_o),
        .flash_io_oe             (core_flash_io_oe),
        .flash_io_i              (core_flash_io_i),
        .app_addr                (core_app_addr),
        .app_cmd                 (core_app_cmd),
        .app_en                  (core_app_en),
        .app_rdy                 (core_app_rdy),
        .app_wdf_data            (core_app_wdf_data),
        .app_wdf_wren            (core_app_wdf_wren),
        .app_wdf_end             (core_app_wdf_end),
        .app_wdf_mask            (core_app_wdf_mask),
        .app_wdf_rdy             (core_app_wdf_rdy),
        .app_rd_data             (core_app_rd_data),
        .app_rd_data_valid       (core_app_rd_data_valid),
`ifdef SYNTHESIS
        .tap_bpr_vsync           (core_tap_bpr_vsync),
        .tap_bpr_de              (core_tap_bpr_de),
        .tap_bpr_px              (core_tap_bpr_px),
        .tap_nr3d_de             (core_tap_nr3d_de),
        .tap_nr3d_px             (core_tap_nr3d_px),
        .tap_dde_de              (core_tap_dde_de),
        .tap_dde_px              (core_tap_dde_px),
        .tap_agc_de              (core_tap_agc_de),
        .tap_agc_u8              (core_tap_agc_u8),
        .stat_rx_frame_cnt       (core_stat_rx_frame_cnt),
        .stat_rx_err_frame_cnt   (core_stat_rx_err_frame_cnt),
        .stat_rx_fifo_overflow   (core_stat_rx_ovf),
        .stat_rx_fifo_underflow  (core_stat_rx_udf),
        .stat_mig_fifo_overflow  (core_stat_mig_ovf),
        .stat_mig_fifo_underflow (core_stat_mig_udf),
        .stat_mig_burst_cnt      (core_stat_mig_burst_cnt),
        .stat_eos_done           (core_eos_done),
        .stat_dummy_clk_cnt      (core_stat_dummy_clk_cnt)
`else
        .tap_bpr_vsync           (tap_bpr_vsync),
        .tap_bpr_de              (tap_bpr_de),
        .tap_bpr_px              (tap_bpr_px),
        .tap_nr3d_de             (tap_nr3d_de),
        .tap_nr3d_px             (tap_nr3d_px),
        .tap_dde_de              (tap_dde_de),
        .tap_dde_px              (tap_dde_px),
        .tap_agc_de              (tap_agc_de),
        .tap_agc_u8              (tap_agc_u8),
        .stat_rx_frame_cnt       (stat_rx_frame_cnt),
        .stat_rx_err_frame_cnt   (stat_rx_err_frame_cnt),
        .stat_rx_fifo_overflow   (stat_rx_fifo_overflow),
        .stat_rx_fifo_underflow  (stat_rx_fifo_underflow),
        .stat_mig_fifo_overflow  (stat_mig_fifo_overflow),
        .stat_mig_fifo_underflow (stat_mig_fifo_underflow),
        .stat_mig_burst_cnt      (stat_mig_burst_cnt),
        .stat_eos_done           (core_eos_done),
        .stat_dummy_clk_cnt      (stat_dummy_clk_cnt)
`endif
    );

    // Status LEDs (all observable on real Artix-7 XC7A50T board)
    assign led_pll_locked = pll_locked;
    assign led_ddr3_calib = mig_calib_done;
    assign led_eos_done   = core_eos_done;

`ifndef SYNTHESIS
    assign stat_eos_done  = core_eos_done;
`else
    wire _unused_synth_ok = &{1'b0,
        core_flash_cclk_pin, core_tap_bpr_vsync, core_tap_bpr_de, core_tap_bpr_px,
        core_tap_nr3d_de, core_tap_nr3d_px, core_tap_dde_de, core_tap_dde_px,
        core_tap_agc_de, core_tap_agc_u8, core_stat_rx_frame_cnt, core_stat_rx_err_frame_cnt,
        core_stat_rx_ovf, core_stat_rx_udf, core_stat_mig_ovf, core_stat_mig_udf,
        core_stat_mig_burst_cnt, core_stat_dummy_clk_cnt};
`endif

endmodule

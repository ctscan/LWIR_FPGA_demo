`timescale 1ns / 1ps
// =============================================================================
// Module: lwir_fpga_core (Verilator Compiled-Module Wrapper)
// Description:
//   Drop-in Verilog wrapper replacing the 22-file pure digital core RTL
//   (lwir_fpga_core + all 21 submodules beneath it) with the pre-compiled
//   DPI-C protected library `lwir_fpga_core_lib` (built via Verilator
//   --protect-lib) located in `lib/{lwir_fpga_core_lib.sv, liblwir_fpga_core_lib.{a,so}}`.
//
//   Preserves the exact module name, parameter list, and port contract
//   expected by `lwir_fpga_top.v`. Parameters are fixed at library compile
//   time (H_ACTIVE=640, H_BLANK_RX=32, H_BLANK_DISP=48, V_BLANK_DISP=12).
// =============================================================================
module lwir_fpga_core #(
    parameter H_ACTIVE     = 640,
    parameter H_BLANK_RX   = 32,
    parameter H_BLANK_DISP = 48,
    parameter V_BLANK_DISP = 12
) (
    // Clocks & Resets (provided by lwir_clk_gen & lwir_mig_ddr3_wrap inside lwir_fpga_top)
    input  wire         sensor_pclk,
    input  wire         pix_clk,
    input  wire         ui_clk,
    input  wire         ui_rst_n,
    input  wire         qspi_clk,
    input  wire         disp_clk,
    input  wire         pll_locked,
    input  wire         mig_init_calib_complete,
    input  wire         sim_eos_in,

    // Sensor Parallel CMOS Input (sensor_pclk domain)
    input  wire         in_vsync,
    input  wire         in_hsync,
    input  wire         in_de,
    input  wire [15:0]  in_raw_px,

    // Display Output (disp_clk domain)
    output wire         disp_vsync,
    output wire         disp_hsync,
    output wire         disp_de,
    output wire [15:0]  disp_px,

    // STM32 Register-Mapped QSPI / Single-SPI Slave (split signals for IOBUF)
    input  wire         mcu_sck,
    input  wire         mcu_cs_n,
    input  wire [3:0]   mcu_io_i,
    output wire [3:0]   mcu_io_o,
    output wire [3:0]   mcu_io_oe,
    output wire         vsync_irq,

    // QSPI NOR Flash Single-Master (split signals for IOBUF; CCLK via STARTUPE2)
    output wire         flash_cs_n,
    output wire         flash_cclk_pin,
    output wire [3:0]   flash_io_o,
    output wire [3:0]   flash_io_oe,
    input  wire [3:0]   flash_io_i,

    // MIG 7-Series Native User Interface (connected to lwir_mig_ddr3_wrap)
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

    // Internal Pipeline Taps & Hardware Telemetry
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
);

    // Guard: compiled library parameters are fixed at pre-compilation time.
    initial begin
        if (H_ACTIVE != 640 || H_BLANK_RX != 32 || H_BLANK_DISP != 48 || V_BLANK_DISP != 12) begin
            $fatal(1,
                "lwir_fpga_core compiled library expects H_ACTIVE=640, H_BLANK_RX=32, H_BLANK_DISP=48, V_BLANK_DISP=12 (got %0d, %0d, %0d, %0d)",
                H_ACTIVE, H_BLANK_RX, H_BLANK_DISP, V_BLANK_DISP);
        end
    end

    lwir_fpga_core_lib u_core_lib (
        .sensor_pclk             (sensor_pclk),
        .pix_clk                 (pix_clk),
        .ui_clk                  (ui_clk),
        .ui_rst_n                (ui_rst_n),
        .qspi_clk                (qspi_clk),
        .disp_clk                (disp_clk),
        .pll_locked              (pll_locked),
        .mig_init_calib_complete (mig_init_calib_complete),
        .sim_eos_in              (sim_eos_in),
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
        .mcu_io_i                (mcu_io_i),
        .mcu_io_o                (mcu_io_o),
        .mcu_io_oe               (mcu_io_oe),
        .vsync_irq               (vsync_irq),
        .flash_cs_n              (flash_cs_n),
        .flash_cclk_pin          (flash_cclk_pin),
        .flash_io_o              (flash_io_o),
        .flash_io_oe             (flash_io_oe),
        .flash_io_i              (flash_io_i),
        .app_addr                (app_addr),
        .app_cmd                 (app_cmd),
        .app_en                  (app_en),
        .app_rdy                 (app_rdy),
        .app_wdf_data            (app_wdf_data),
        .app_wdf_wren            (app_wdf_wren),
        .app_wdf_end             (app_wdf_end),
        .app_wdf_mask            (app_wdf_mask),
        .app_wdf_rdy             (app_wdf_rdy),
        .app_rd_data             (app_rd_data),
        .app_rd_data_valid       (app_rd_data_valid),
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
        .stat_eos_done           (stat_eos_done),
        .stat_dummy_clk_cnt      (stat_dummy_clk_cnt)
    );

endmodule

`timescale 1ns / 1ps
// =============================================================================
// Module: lwir_mig_ddr3_wrap
// Description:
//   Xilinx Artix-7 MIG 7-Series DDR3-800 (16-bit MT41K128M16JT, 256 MB / 2 Gb,
//   4:1 Native UI 128-bit @ 100 MHz ui_clk) Controller Wrapper
//   (SPEC-FPGA-LWIR-001 Sec 5).
//   - Under `ifdef SYNTHESIS: instantiates Vivado IP `mig_7series_0` directly
//     driving physical DDR3 pins and generating ui_clk / ui_rst_n / calib_done.
//   - Under `ifndef SYNTHESIS: exposes Native UI cleanly to behavioral DDR3
//     simulation models for high-speed Verilator full-chip verification.
// =============================================================================
module lwir_mig_ddr3_wrap (
    // Board 200 MHz Differential Reference Clock & Async Active-Low Reset
    input  wire         sys_clk_200m_p,
    input  wire         sys_clk_200m_n,
    input  wire         sys_rst_n,

    // Generated MIG User Interface Clock, Active-Low Reset & Calibration Done
    output wire         ui_clk,
    output wire         ui_rst_n,
    output wire         init_calib_complete,

    // MIG 7-Series Native User Interface (connected internally to lwir_mig_arbiter_6port)
    input  wire [27:0]  app_addr,
    input  wire [2:0]   app_cmd,
    input  wire         app_en,
    output wire         app_rdy,
    input  wire [127:0] app_wdf_data,
    input  wire         app_wdf_wren,
    input  wire         app_wdf_end,
    input  wire [15:0]  app_wdf_mask,
    output wire         app_wdf_rdy,
    output wire [127:0] app_rd_data,
    output wire         app_rd_data_valid,

`ifdef SYNTHESIS
    // Physical 16-bit DDR3-800 SDRAM Pins (MT41K128M16JT, 256 MB)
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
    // Simulation Native UI Pass-Through to Testbench DDR3 Model
    input  wire         sim_ui_clk,
    input  wire         sim_init_calib_complete,
    output wire [27:0]  sim_app_addr,
    output wire [2:0]   sim_app_cmd,
    output wire         sim_app_en,
    input  wire         sim_app_rdy,
    output wire [127:0] sim_app_wdf_data,
    output wire         sim_app_wdf_wren,
    output wire         sim_app_wdf_end,
    output wire [15:0]  sim_app_wdf_mask,
    input  wire         sim_app_wdf_rdy,
    input  wire [127:0] sim_app_rd_data,
    input  wire         sim_app_rd_data_valid
`endif
);

`ifdef SYNTHESIS
    wire ui_clk_sync_rst;
    wire app_rd_data_end_nc;
    wire app_sr_active_nc;
    wire app_ref_ack_nc;
    wire app_zq_ack_nc;

    // Vivado MIG 7-Series IP (configured: DDR3-800, 16-bit MT41K128M16JT,
    // 4:1 Controller, Native UI 128-bit, 200 MHz diff sys_clk & clk_ref)
    mig_7series_0 u_mig_7series_0 (
        // Physical DDR3 Interface
        .ddr3_addr           (ddr3_addr),
        .ddr3_ba             (ddr3_ba),
        .ddr3_cas_n          (ddr3_cas_n),
        .ddr3_ck_n           (ddr3_ck_n),
        .ddr3_ck_p           (ddr3_ck_p),
        .ddr3_cke            (ddr3_cke),
        .ddr3_ras_n          (ddr3_ras_n),
        .ddr3_reset_n        (ddr3_reset_n),
        .ddr3_we_n           (ddr3_we_n),
        .ddr3_dq             (ddr3_dq),
        .ddr3_dqs_n          (ddr3_dqs_n),
        .ddr3_dqs_p          (ddr3_dqs_p),
        .ddr3_cs_n           (ddr3_cs_n),
        .ddr3_dm             (ddr3_dm),
        .ddr3_odt            (ddr3_odt),

        // Calibration & UI Clocks
        .init_calib_complete (init_calib_complete),
        .ui_clk              (ui_clk),
        .ui_clk_sync_rst     (ui_clk_sync_rst),

        // Native User Interface
        .app_addr            (app_addr),
        .app_cmd             (app_cmd),
        .app_en              (app_en),
        .app_wdf_data        (app_wdf_data),
        .app_wdf_end         (app_wdf_end),
        .app_wdf_mask        (app_wdf_mask),
        .app_wdf_wren        (app_wdf_wren),
        .app_rd_data         (app_rd_data),
        .app_rd_data_end     (app_rd_data_end_nc),
        .app_rd_data_valid   (app_rd_data_valid),
        .app_rdy             (app_rdy),
        .app_wdf_rdy         (app_wdf_rdy),
        .app_sr_req          (1'b0),
        .app_ref_req         (1'b0),
        .app_zq_req          (1'b0),
        .app_sr_active       (app_sr_active_nc),
        .app_ref_ack         (app_ref_ack_nc),
        .app_zq_ack          (app_zq_ack_nc),

        // Differential 200 MHz System Clock & Reset
        .sys_clk_p           (sys_clk_200m_p),
        .sys_clk_n           (sys_clk_200m_n),
        .sys_rst             (sys_rst_n)
    );

    assign ui_rst_n = sys_rst_n & ~ui_clk_sync_rst;
    wire _unused_ok = &{1'b0, app_rd_data_end_nc, app_sr_active_nc, app_ref_ack_nc, app_zq_ack_nc};
`else
    assign ui_clk              = sim_ui_clk;
    assign ui_rst_n            = sys_rst_n;
    assign init_calib_complete = sim_init_calib_complete;

    assign sim_app_addr        = app_addr;
    assign sim_app_cmd         = app_cmd;
    assign sim_app_en          = app_en;
    assign app_rdy             = sim_app_rdy;
    assign sim_app_wdf_data    = app_wdf_data;
    assign sim_app_wdf_wren    = app_wdf_wren;
    assign sim_app_wdf_end     = app_wdf_end;
    assign sim_app_wdf_mask    = app_wdf_mask;
    assign app_wdf_rdy         = sim_app_wdf_rdy;
    assign app_rd_data         = sim_app_rd_data;
    assign app_rd_data_valid   = sim_app_rd_data_valid;

    wire _unused_ok = &{1'b0, sys_clk_200m_p, sys_clk_200m_n};
`endif

endmodule

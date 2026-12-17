`timescale 1ns / 1ps
// =============================================================================
// Module: lwir_clk_gen
// Description:
//   Xilinx Artix-7 Clocking Infrastructure Wrapper (SPEC-FPGA-LWIR-001 Sec 2.1).
//   - Under `ifdef SYNTHESIS: instantiates MMCME2_ADV + BUFG to synthesize
//       * pix_clk  = 27 MHz
//       * qspi_clk = 50 MHz
//       * disp_clk = 40 MHz
//     from the 100 MHz ui_clk / board clock reference.
//   - In simulation: passes through external clock inputs directly for exact
//     multi-clock asynchronous CDC verification.
// =============================================================================
module lwir_clk_gen (
    input  wire clk_in_100m,
    input  wire rst_n,

    // Simulation clock overrides (used when SYNTHESIS is not defined)
    input  wire sim_pix_clk,
    input  wire sim_qspi_clk,
    input  wire sim_disp_clk,
    input  wire sim_pll_locked,

    output wire pix_clk,
    output wire qspi_clk,
    output wire disp_clk,
    output wire pll_locked
);

`ifdef SYNTHESIS
    wire clkfb_out, clkfb_buf;
    wire pix_unbuf, qspi_unbuf, disp_unbuf;

    // VCO = 100 MHz * 10.0 / 1 = 1000 MHz (exact integer mult, 0.125-step compliant)
    //   CLKOUT0 = 1000 / 37.0 = 27.027 MHz (pix_clk)
    //   CLKOUT1 = 1000 / 20   = 50.000 MHz (qspi_clk <= 50 MHz)
    //   CLKOUT2 = 1000 / 25   = 40.000 MHz (disp_clk)
    MMCME2_ADV #(
        .BANDWIDTH            ("OPTIMIZED"),
        .CLKIN1_PERIOD        (10.0),
        .DIVCLK_DIVIDE        (1),
        .CLKFBOUT_MULT_F      (10.0),
        .CLKOUT0_DIVIDE_F     (37.0),
        .CLKOUT1_DIVIDE       (20),
        .CLKOUT2_DIVIDE       (25)
    ) u_mmcm (
        .CLKIN1   (clk_in_100m),
        .CLKIN2   (1'b0),
        .CLKINSEL (1'b1),
        .CLKFBIN  (clkfb_buf),
        .CLKFBOUT (clkfb_out),
        .CLKOUT0  (pix_unbuf),
        .CLKOUT1  (qspi_unbuf),
        .CLKOUT2  (disp_unbuf),
        .LOCKED   (pll_locked),
        .RST      (~rst_n),
        .PWRDWN   (1'b0),
        .DADDR    (7'd0),
        .DCLK     (1'b0),
        .DEN      (1'b0),
        .DI       (16'd0),
        .DWE      (1'b0),
        .PSCLK    (1'b0),
        .PSEN     (1'b0),
        .PSINCDEC (1'b0)
    );

    BUFG u_bufg_fb   (.I(clkfb_out),  .O(clkfb_buf));
    BUFG u_bufg_pix  (.I(pix_unbuf),  .O(pix_clk));
    BUFG u_bufg_qspi (.I(qspi_unbuf), .O(qspi_clk));
    BUFG u_bufg_disp (.I(disp_unbuf), .O(disp_clk));

    wire _unused_ok = &{1'b0, sim_pix_clk, sim_qspi_clk, sim_disp_clk, sim_pll_locked};
`else
    assign pix_clk    = sim_pix_clk;
    assign qspi_clk   = sim_qspi_clk;
    assign disp_clk   = sim_disp_clk;
    assign pll_locked = sim_pll_locked;

    wire _unused_ok = &{1'b0, clk_in_100m, rst_n};
`endif

endmodule

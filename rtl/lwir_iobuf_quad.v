`timescale 1ns / 1ps
// =============================================================================
// Module: lwir_iobuf_quad
// Description:
//   Synthesizable 4-Bit Bidirectional IOBUF Pad Wrapper for Xilinx Artix-7
//   (used for STM32 QSPI Slave mcu_io[3:0] and QSPI NOR Flash flash_io[3:0]).
// =============================================================================
module lwir_iobuf_quad (
    inout  wire [3:0] io_pad,
    input  wire [3:0] io_o,
    input  wire [3:0] io_oe,   // 1 = drive pad, 0 = high-Z input
    output wire [3:0] io_i
);

    genvar k;
    generate
        for (k = 0; k < 4; k = k + 1) begin : gen_iobuf
`ifdef SYNTHESIS
            IOBUF u_iobuf (
                .IO (io_pad[k]),
                .I  (io_o[k]),
                .O  (io_i[k]),
                .T  (~io_oe[k])
            );
`else
            assign io_pad[k] = io_oe[k] ? io_o[k] : 1'bz;
            assign io_i[k]   = io_pad[k];
`endif
        end
    endgenerate

endmodule

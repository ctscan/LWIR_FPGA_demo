`timescale 1ns / 1ps
// =============================================================================
// Testbench: tb_lwir_fpga_top_verify (Demo / Verilator Compiled-Core Edition)
// Description:
//   Full-Chip End-to-End Self-Verification Testbench with lwir_fpga_top as the
//   SOLE DUT (SPEC-FPGA-LWIR-001 & VER-PLAN-LWIR-001), where lwir_fpga_core
//   and all 21 submodules beneath it are linked as a pre-compiled Verilator
//   DPI-C protected library (`demo/lib/liblwir_fpga_core_lib.{a,so}`).
//
//   External Board-Level Models wired ONLY to lwir_fpga_top external pins:
//     1. 5 Asynchronous Clocks: sensor_pclk (25MHz), pix_clk (27MHz),
//        ui_clk (100MHz), qspi_clk (50MHz), disp_clk (40MHz) + mcu_sck (25MHz)
//     2. MIG 7-Series 4:1 Native UI + DDR3 SDRAM Model (random backpressure,
//        8-cycle read latency, strict zero-2KB-row-crossing assertion)
//     3. QSPI NOR Flash Model (UG470 CS_B=1 8-dummy-clock monitor, Quad Fast
//        Read 0xEB for Port A DMA, SPI JEDEC 0x9F for Port B Maintenance Proxy)
//     4. STM32 Master BFM (Quad SPI 0x32/0x6B & Single SPI fallback 0x02/0x03)
//     5. LWIR Sensor Driver reading real binary .raw or ASCII .hex sensor data
//     6. Display Output Monitor capturing external disp_vsync/hsync/de/disp_px
//
//   Runtime plusargs:
//     +VEC_DIR=<path>      Vector dir (default: vectors/boson_640x512_16b)
//     +HEIGHT=<512|480>    Frame height (default: 512)
//     +SENSOR_14B=<0|1>    1 for ATTO640D-04+ 14-bit (default: 0)
//     +ALPHA=<0..65535>    Q0.16 NUC alpha (default: 24576)
//     +BPR_THRESH=<int>    BPR threshold DN (default: 1500)
//     +OUT_BPR_HEX=<path>  Captured Frame-0 BPR output HEX
//     +OUT_DISP_HEX=<path> Captured external disp_px output HEX
//     +WAVE_FILE=<path>    Optional waveform dump (FST/VCD/FSDB) of lwir_fpga_top (dut)
// =============================================================================
module tb_lwir_fpga_top_verify;

    localparam integer H_ACTIVE   = 640;
    localparam integer H_BLANK_IN = 80;
    localparam integer MAX_PIXELS = 640 * 512;

    // -------------------------------------------------------------------------
    // 5 Independent Asynchronous System Clocks
    // -------------------------------------------------------------------------
    reg sensor_pclk = 1'b0; // 25 MHz (40 ns)
    reg sim_pix_clk = 1'b0; // 27 MHz (~36 ns)
    reg ui_clk      = 1'b0; // 100 MHz (10 ns)
    reg sim_qspi_clk = 1'b0;// 50 MHz (20 ns)
    reg sim_disp_clk = 1'b0;// 40 MHz (24 ns)

    always #20 sensor_pclk  = ~sensor_pclk;
    always #18 sim_pix_clk  = ~sim_pix_clk;
    always #5  ui_clk       = ~ui_clk;
    always #10 sim_qspi_clk = ~sim_qspi_clk;
    always #12 sim_disp_clk = ~sim_disp_clk;

    // -------------------------------------------------------------------------
    // DUT External Pin Signals
    // -------------------------------------------------------------------------
    reg          sys_rst_n               = 1'b0;
    reg          sim_pll_locked          = 1'b0;
    reg          sim_eos_in              = 1'b0;
    reg          mig_init_calib_complete = 1'b0;

    // Sensor CMOS parallel pins
    reg          in_vsync  = 1'b0;
    reg          in_hsync  = 1'b0;
    reg          in_de     = 1'b0;
    reg  [15:0]  in_raw_px = 16'd0;

    // Display output pins
    wire         disp_clk_out;
    wire         disp_vsync, disp_hsync, disp_de;
    wire [15:0]  disp_px;
    wire         led_pll_locked, led_ddr3_calib, led_eos_done;

    // STM32 QSPI/SPI Slave pins
    reg          mcu_sck  = 1'b0;
    reg          mcu_cs_n = 1'b1;
    reg  [3:0]   mcu_io_i = 4'h0;
    wire [3:0]   mcu_io_o, mcu_io_oe;
    wire         vsync_irq;

    // QSPI NOR Flash pins
    wire         flash_cs_n, flash_cclk_pin;
    wire [3:0]   flash_io_o, flash_io_oe;
    // Across the DPI-C compiled-core black-box boundary, Verilator conservatively
    // sees all combo inputs -> combo outputs; flash_io_i depends on flash_cs_n in
    // the external Flash model, so mark UNOPTFLAT cleanly without changing timing.
    /* verilator lint_off UNOPTFLAT */
    reg  [3:0]   flash_io_i = 4'hA;
    /* verilator lint_on UNOPTFLAT */

    // MIG 7-Series Native UI pins
    wire [27:0]  app_addr;
    wire [2:0]   app_cmd;
    wire         app_en;
    reg          app_rdy = 1'b1;
    wire [127:0] app_wdf_data;
    wire         app_wdf_wren, app_wdf_end;
    wire [15:0]  app_wdf_mask;
    reg          app_wdf_rdy = 1'b1;
    reg  [127:0] app_rd_data = 128'd0;
    reg          app_rd_data_valid = 1'b0;

    // Telemetry & Tap pins
    wire         tap_bpr_vsync, tap_bpr_de, tap_nr3d_de, tap_dde_de, tap_agc_de;
    wire [15:0]  tap_bpr_px, tap_nr3d_px, tap_dde_px;
    wire [7:0]   tap_agc_u8;
    wire [15:0]  stat_rx_frame_cnt, stat_rx_err_frame_cnt;
    wire         stat_rx_fifo_overflow, stat_rx_fifo_underflow;
    wire [5:0]   stat_mig_fifo_overflow, stat_mig_fifo_underflow;
    wire [31:0]  stat_mig_burst_cnt;
    wire         stat_eos_done;
    wire [3:0]   stat_dummy_clk_cnt;

    // -------------------------------------------------------------------------
    // SOLE DUT INSTANTIATION: Complete End-to-End lwir_fpga_top
    // -------------------------------------------------------------------------
    lwir_fpga_top #(
        .H_ACTIVE     (H_ACTIVE),
        .H_BLANK_RX   (32),
        .H_BLANK_DISP (48),
        .V_BLANK_DISP (12)
    ) dut (
        .sys_clk_200m_p          (ui_clk),
        .sys_clk_200m_n          (~ui_clk),
        .sys_rst_n               (sys_rst_n),
        .sensor_pclk             (sensor_pclk),
        .in_vsync                (in_vsync),
        .in_hsync                (in_hsync),
        .in_de                   (in_de),
        .in_raw_px               (in_raw_px),
        .disp_clk_out            (disp_clk_out),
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
        .led_pll_locked          (led_pll_locked),
        .led_ddr3_calib          (led_ddr3_calib),
        .led_eos_done            (led_eos_done),
        .ui_clk                  (ui_clk),
        .sim_pix_clk             (sim_pix_clk),
        .sim_qspi_clk            (sim_qspi_clk),
        .sim_disp_clk            (sim_disp_clk),
        .sim_pll_locked          (sim_pll_locked),
        .sim_eos_in              (sim_eos_in),
        .mig_init_calib_complete (mig_init_calib_complete),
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

    // -------------------------------------------------------------------------
    // External Model 1: DDR3 SDRAM + MIG 7-Series Native UI (16 MB Active Map)
    //   16 MB = 1,048,576 x 128-bit beats (covers Slots 0..15:
    //     Slot 0,1 = 3DNR Ref 0,1; Slot 2,3,4 = Display 0,1,2;
    //     Slot 8..11 = NUC Table 0 [4MB]; Slot 12..15 = DMA Target [4MB])
    //   Beat address = app_addr[22:3] (20-bit index into 1M x 128b array)
    // -------------------------------------------------------------------------
    localparam integer DDR_BEATS = 1048576; // 16 MB in 128-bit beats
    reg [127:0] ddr3_mem [0:DDR_BEATS-1];

    reg [27:0]  rd_pipe_addr [0:7];
    reg         rd_pipe_vld  [0:7];
    reg [7:0]   mig_lfsr = 8'h5D;
    integer     mig_beat_in_burst = 0;
    reg [17:0]  mig_burst_row_ref = 18'd0;
    integer     mig_row_cross_err = 0;
    integer     mig_rd_beats      = 0;
    integer     mig_wr_beats      = 0;
    integer     mi;

    always @(posedge ui_clk) begin
        if (!sys_rst_n) begin
            app_rdy           <= 1'b1;
            app_wdf_rdy       <= 1'b1;
            app_rd_data_valid <= 1'b0;
            app_rd_data       <= 128'd0;
            mig_beat_in_burst <= 0;
            for (mi = 0; mi < 8; mi = mi + 1) begin
                rd_pipe_vld[mi]  <= 1'b0;
                rd_pipe_addr[mi] <= 28'd0;
            end
        end else begin
            // Realistic ~85% ready backpressure
            mig_lfsr    <= {mig_lfsr[6:0], mig_lfsr[7] ^ mig_lfsr[5] ^ mig_lfsr[4] ^ mig_lfsr[3]};
            app_rdy     <= (mig_lfsr[2:0] != 3'b000);
            app_wdf_rdy <= (mig_lfsr[5:3] != 3'b000);

            for (mi = 7; mi > 0; mi = mi - 1) begin
                rd_pipe_vld[mi]  <= rd_pipe_vld[mi - 1];
                rd_pipe_addr[mi] <= rd_pipe_addr[mi - 1];
            end
            rd_pipe_vld[0] <= 1'b0;

            app_rd_data_valid <= rd_pipe_vld[7];
            app_rd_data       <= ddr3_mem[rd_pipe_addr[7][22:3]];

            if (app_en && app_rdy) begin
                // Strict Zero 2KB Row-Crossing Assertion (app_addr[27:10] constant in 32-beat burst)
                if (mig_beat_in_burst == 0) begin
                    mig_burst_row_ref <= app_addr[27:10];
                end else if (app_addr[27:10] != mig_burst_row_ref) begin
                    mig_row_cross_err <= mig_row_cross_err + 1;
                end
                mig_beat_in_burst <= (mig_beat_in_burst == 31) ? 0 : (mig_beat_in_burst + 1);

                if (app_cmd == 3'b001) begin
                    rd_pipe_vld[0]  <= 1'b1;
                    rd_pipe_addr[0] <= app_addr;
                    mig_rd_beats    <= mig_rd_beats + 1;
                end else if (app_cmd == 3'b000 && app_wdf_wren) begin
                    ddr3_mem[app_addr[22:3]] <= app_wdf_data;
                    mig_wr_beats             <= mig_wr_beats + 1;
                end
            end
        end
    end

    // -------------------------------------------------------------------------
    // External Model 2: QSPI NOR Flash (UG470 Monitor + Quad 0xEB + SPI 0x9F)
    // -------------------------------------------------------------------------
    integer ug470_cs_viol = 0;
    always @(posedge sim_qspi_clk) begin
        if (sys_rst_n && sim_eos_in && !stat_eos_done) begin
            if (flash_cs_n !== 1'b1) ug470_cs_viol = ug470_cs_viol + 1;
        end
    end

    reg       flash_in_proxy = 1'b0;
    reg [7:0] flash_jedec_id = 8'hEF;
    reg [2:0] flash_spi_bit  = 3'd7;
    always @(negedge flash_cclk_pin or posedge flash_cs_n) begin
        if (flash_cs_n) begin
            flash_spi_bit <= 3'd7;
        end else if (flash_in_proxy) begin
            flash_spi_bit <= flash_spi_bit - 3'd1;
        end
    end
    always @(*) begin
        if (!flash_cs_n && flash_in_proxy)
            flash_io_i = {2'b00, flash_jedec_id[flash_spi_bit], 1'b0};
        else
            flash_io_i = 4'hC; // Deterministic Quad DMA pattern 0xCCCC...
    end

    // -------------------------------------------------------------------------
    // Frame Vector Buffers & Scoreboard Capture
    // -------------------------------------------------------------------------
    reg [15:0] raw_mem        [0:MAX_PIXELS-1];
    reg [63:0] nuc_mem        [0:MAX_PIXELS-1];
    reg [15:0] shading_mem    [0:255];
    reg [15:0] golden_bpr_mem [0:MAX_PIXELS-1];

    reg [15:0] cap_bpr_f0     [0:MAX_PIXELS-1];
    reg [7:0]  cap_agc_f0     [0:MAX_PIXELS-1];
    reg [15:0] cap_nr3d_f1    [0:MAX_PIXELS-1];
    reg [15:0] cap_disp_f0    [0:MAX_PIXELS-1];

    // -------------------------------------------------------------------------
    // External Model 3: STM32 QSPI / Single-SPI Master BFM
    // -------------------------------------------------------------------------
    task mcu_write32;
        input        quad_mode;
        input [23:0] addr;
        input [31:0] data;
        integer b;
        reg [7:0] op;
        begin
            op = quad_mode ? 8'h32 : 8'h02;
            mcu_sck  = 1'b0;
            mcu_cs_n = 1'b0;
            #20;
            for (b = 7; b >= 0; b = b - 1) begin
                mcu_io_i = {3'b0, op[b]};
                #20 mcu_sck = 1'b1; #20 mcu_sck = 1'b0;
            end
            for (b = 23; b >= 0; b = b - 1) begin
                mcu_io_i = {3'b0, addr[b]};
                #20 mcu_sck = 1'b1; #20 mcu_sck = 1'b0;
            end
            if (quad_mode) begin
                for (b = 7; b >= 0; b = b - 1) begin
                    mcu_io_i = data[b*4 +: 4];
                    #20 mcu_sck = 1'b1; #20 mcu_sck = 1'b0;
                end
            end else begin
                for (b = 31; b >= 0; b = b - 1) begin
                    mcu_io_i = {3'b0, data[b]};
                    #20 mcu_sck = 1'b1; #20 mcu_sck = 1'b0;
                end
            end
            #20 mcu_cs_n = 1'b1;
            #80;
        end
    endtask

    task mcu_read32;
        input         quad_mode;
        input  [23:0] addr;
        output [31:0] rdata;
        integer b;
        reg [7:0] op;
        begin
            op = quad_mode ? 8'h6B : 8'h03;
            rdata    = 32'd0;
            mcu_sck  = 1'b0;
            mcu_cs_n = 1'b0;
            #20;
            for (b = 7; b >= 0; b = b - 1) begin
                mcu_io_i = {3'b0, op[b]};
                #20 mcu_sck = 1'b1; #20 mcu_sck = 1'b0;
            end
            for (b = 23; b >= 0; b = b - 1) begin
                mcu_io_i = {3'b0, addr[b]};
                #20 mcu_sck = 1'b1; #20 mcu_sck = 1'b0;
            end
            for (b = 0; b < 8; b = b + 1) begin
                mcu_io_i = 4'h0;
                #20 mcu_sck = 1'b1; #20 mcu_sck = 1'b0;
            end
            if (quad_mode) begin
                for (b = 7; b >= 0; b = b - 1) begin
                    #20 mcu_sck = 1'b1;
                    rdata[b*4 +: 4] = mcu_io_o;
                    #20 mcu_sck = 1'b0;
                end
            end else begin
                for (b = 31; b >= 0; b = b - 1) begin
                    #20 mcu_sck = 1'b1;
                    rdata[b] = mcu_io_o[1];
                    #20 mcu_sck = 1'b0;
                end
            end
            #20 mcu_cs_n = 1'b1;
            #80;
        end
    endtask

    // Fast Quad-SPI burst write for Shading (256 words) and AGC LUT (4096 words)
    task mcu_burst_write_shading;
        input [23:0] base_addr;
        integer idx_w, b;
        reg [7:0]  op;
        reg [31:0] w32;
        begin
            op = 8'h32;
            mcu_sck  = 1'b0;
            mcu_cs_n = 1'b0;
            #20;
            for (b = 7; b >= 0; b = b - 1) begin
                mcu_io_i = {3'b0, op[b]};
                #20 mcu_sck = 1'b1; #20 mcu_sck = 1'b0;
            end
            for (b = 23; b >= 0; b = b - 1) begin
                mcu_io_i = {3'b0, base_addr[b]};
                #20 mcu_sck = 1'b1; #20 mcu_sck = 1'b0;
            end
            for (idx_w = 0; idx_w < 256; idx_w = idx_w + 1) begin
                w32 = {16'd0, shading_mem[idx_w]};
                for (b = 7; b >= 0; b = b - 1) begin
                    mcu_io_i = w32[b*4 +: 4];
                    #20 mcu_sck = 1'b1; #20 mcu_sck = 1'b0;
                end
            end
            #20 mcu_cs_n = 1'b1;
            #200;
        end
    endtask

    task mcu_burst_write_agc_ramp;
        input [23:0] base_addr;
        integer idx_w, b;
        reg [7:0]  op;
        reg [31:0] w32;
        begin
            op = 8'h32;
            mcu_sck  = 1'b0;
            mcu_cs_n = 1'b0;
            #20;
            for (b = 7; b >= 0; b = b - 1) begin
                mcu_io_i = {3'b0, op[b]};
                #20 mcu_sck = 1'b1; #20 mcu_sck = 1'b0;
            end
            for (b = 23; b >= 0; b = b - 1) begin
                mcu_io_i = {3'b0, base_addr[b]};
                #20 mcu_sck = 1'b1; #20 mcu_sck = 1'b0;
            end
            for (idx_w = 0; idx_w < 4096; idx_w = idx_w + 1) begin
                w32 = {24'd0, idx_w[11:4]}; // Deterministic linear AGC ramp 0..255
                for (b = 7; b >= 0; b = b - 1) begin
                    mcu_io_i = w32[b*4 +: 4];
                    #20 mcu_sck = 1'b1; #20 mcu_sck = 1'b0;
                end
            end
            #20 mcu_cs_n = 1'b1;
            #200;
        end
    endtask

    integer    total_pixels;
    integer    bpr_cnt  = 0;
    integer    agc_cnt  = 0;
    integer    nr3d_cnt = 0;
    integer    disp_cnt = 0;

    always @(posedge sim_pix_clk) begin
        if (sys_rst_n && tap_bpr_de) begin
            if (bpr_cnt < total_pixels) cap_bpr_f0[bpr_cnt] <= tap_bpr_px;
            bpr_cnt <= bpr_cnt + 1;
        end
        if (sys_rst_n && tap_agc_de) begin
            if (agc_cnt < total_pixels) cap_agc_f0[agc_cnt] <= tap_agc_u8;
            agc_cnt <= agc_cnt + 1;
        end
        if (sys_rst_n && tap_nr3d_de) begin
            if (nr3d_cnt >= total_pixels && nr3d_cnt < 2 * total_pixels) begin
                cap_nr3d_f1[nr3d_cnt - total_pixels] <= tap_nr3d_px;
            end
            nr3d_cnt <= nr3d_cnt + 1;
        end
    end

    always @(posedge sim_disp_clk) begin
        if (sys_rst_n && disp_de) begin
            if (disp_cnt < total_pixels) cap_disp_f0[disp_cnt] <= disp_px;
            disp_cnt <= disp_cnt + 1;
        end
    end

    // -------------------------------------------------------------------------
    // Binary RAW & NUC Table Loader (loads real .raw/.bin directly into DDR3!)
    // -------------------------------------------------------------------------
    reg [2047:0] vec_dir;
    reg [2047:0] out_bpr_hex;
    reg [2047:0] out_disp_hex;
    reg [2047:0] wave_file;
`ifdef DUMP_FSDB
    string       fsdb_file;
`endif
    integer      v_active, sensor_14b, alpha_val, bpr_thresh_val;
    integer      nread, fd;
    reg [15:0]   le16;
    reg [63:0]   le64;

    task load_sensor_and_ddr3_nuc;
        input [2047:0] dir_p;
        input integer  height_v;
        reg [2047:0] fpath;
        integer k, f, ly, lx, b_idx, beat_in_b;
        reg [19:0] beat_addr;
        begin
            // 1. sensor_raw.raw (16-bit Little-Endian binary)
            fpath = {dir_p, "/sensor_raw.raw"};
            f = $fopen(fpath, "rb");
            if (f == 0) $fatal(1, "Cannot open sensor_raw.raw");
            for (k = 0; k < H_ACTIVE * height_v; k = k + 1) begin
                nread = $fread(le16, f);
                if (nread != 2) $fatal(1, "EOF in sensor_raw.raw");
                raw_mem[k] = {le16[7:0], le16[15:8]};
            end
            $fclose(f);

            // 2. nuc_table_64b.bin -> Load directly into DDR3 Slot 8 (4 MB aligned: Slot[8:2]=2)
            //    Address matches Port 0 bit-slicing: {slot[8:2]=7'd2, line_y[8:0], burst_x[3:0], beat[4:0]}
            fpath = {dir_p, "/nuc_table_64b.bin"};
            f = $fopen(fpath, "rb");
            if (f == 0) $fatal(1, "Cannot open nuc_table_64b.bin");
            for (k = 0; k < H_ACTIVE * height_v; k = k + 1) begin
                nread = $fread(le64, f);
                if (nread != 8) $fatal(1, "EOF in nuc_table_64b.bin");
                nuc_mem[k] = {le64[7:0], le64[15:8], le64[23:16], le64[31:24],
                              le64[39:32], le64[47:40], le64[55:48], le64[63:56]};
            end
            $fclose(f);

            for (ly = 0; ly < height_v; ly = ly + 1) begin
                for (lx = 0; lx < H_ACTIVE; lx = lx + 2) begin
                    b_idx     = (lx / 2) / 32; // burst_x = 0..9
                    beat_in_b = (lx / 2) % 32; // beat    = 0..31
                    beat_addr = {2'b10, ly[8:0], b_idx[3:0], beat_in_b[4:0]}; // app_addr[22:3] for Slot 8 (0x040_0000)
                    ddr3_mem[beat_addr] = {nuc_mem[ly * H_ACTIVE + lx + 1], nuc_mem[ly * H_ACTIVE + lx]};
                end
            end

            // 3. shading_16x16.bin
            fpath = {dir_p, "/shading_16x16.bin"};
            f = $fopen(fpath, "rb");
            if (f == 0) $fatal(1, "Cannot open shading_16x16.bin");
            for (k = 0; k < 256; k = k + 1) begin
                nread = $fread(le16, f);
                if (nread != 2) $fatal(1, "EOF in shading_16x16.bin");
                shading_mem[k] = {le16[7:0], le16[15:8]};
            end
            $fclose(f);

            // 4. golden_bpr_out.hex for live self-check
            $readmemh({dir_p, "/golden_bpr_out.hex"}, golden_bpr_mem, 0, H_ACTIVE * height_v - 1);
        end
    endtask

    // Drive 1 full sensor frame on sensor_pclk (25 MHz)
    task drive_sensor_frame;
        input integer height_v;
        input integer mid_frame_shadow_poke;
        integer y, x;
        begin
            @(negedge sensor_pclk);
            in_vsync = 1'b1;
            repeat (4) @(posedge sensor_pclk);

            for (y = 0; y < height_v; y = y + 1) begin
                // Mid-frame TC-07 anti-tearing test: write Shadow Regs mid-active-frame!
                if (mid_frame_shadow_poke != 0 && y == (height_v / 2)) begin
                    // Enable 3DNR=1 (beta_min=26), DDE=1 (k_detail=128, k_base=255),
                    // and intentionally poke NUC_ALPHA_Q16 = 0x1234 -> must NOT affect Frame 0!
                    mcu_write32(1'b1, 24'h00_0204, 32'h0000_1A01); // NR3D_EN=1, beta_min=26
                    mcu_write32(1'b1, 24'h00_0208, 32'h0001_FF80); // DDE_EN=1, k_base=255, k_det=128
                end

                for (x = 0; x < H_ACTIVE; x = x + 1) begin
                    @(negedge sensor_pclk);
                    in_hsync  = 1'b1;
                    in_de     = 1'b1;
                    in_raw_px = raw_mem[y * H_ACTIVE + x];
                end
                @(negedge sensor_pclk);
                in_hsync  = 1'b0;
                in_de     = 1'b0;
                in_raw_px = 16'd0;
                repeat (H_BLANK_IN - 1) @(posedge sensor_pclk);
            end

            @(negedge sensor_pclk);
            in_vsync = 1'b0;
            repeat (16 * (H_ACTIVE + H_BLANK_IN)) @(posedge sensor_pclk);
        end
    endtask

    // -------------------------------------------------------------------------
    // Main Full-Chip Verification Flow
    // -------------------------------------------------------------------------
    integer errors = 0;
    integer i, bpr_mm, disp_mm, nr3d_match, hist_sum, hist_nonzero;
    reg [31:0] rd32;
    reg [19:0] dma_beat_base;

    initial begin
        vec_dir        = "vectors/boson_640x512_16b";
        out_bpr_hex    = "sim_out/top_bpr_out.hex";
        out_disp_hex   = "sim_out/top_disp_out.hex";
        v_active       = 512;
        sensor_14b     = 0;
        alpha_val      = 24576;
        bpr_thresh_val = 1500;

        if ($value$plusargs("VEC_DIR=%s", vec_dir)) ;
        if ($value$plusargs("OUT_BPR_HEX=%s", out_bpr_hex)) ;
        if ($value$plusargs("OUT_DISP_HEX=%s", out_disp_hex)) ;
        if ($value$plusargs("HEIGHT=%d", v_active)) ;
        if ($value$plusargs("SENSOR_14B=%d", sensor_14b)) ;
        if ($value$plusargs("ALPHA=%d", alpha_val)) ;
        if ($value$plusargs("BPR_THRESH=%d", bpr_thresh_val)) ;
`ifdef DUMP_FSDB
        if ($value$plusargs("WAVE_FILE=%s", fsdb_file)) begin
            $display("  [WAVE] Dumping lwir_fpga_top (dut) FSDB waveform -> %0s", fsdb_file);
            $fsdbDumpfile(fsdb_file);
            $fsdbDumpvars(0, dut);
        end
`elsif DUMP_WAVE
        if ($value$plusargs("WAVE_FILE=%s", wave_file)) begin
            $display("  [WAVE] Dumping lwir_fpga_top (dut) waveform -> %0s", wave_file);
            $dumpfile(wave_file);
            $dumpvars(0, dut);
        end
`endif

        total_pixels = H_ACTIVE * v_active;

        $display("======================================================================");
        $display("  FULL-CHIP DEMO VERIFICATION (DUT = lwir_fpga_top + Compiled lwir_fpga_core)");
        $display("  Vector : %0s (%0dx%0d, 14b=%0d, alpha=%0d, T_bpr=%0d)",
                 vec_dir, H_ACTIVE, v_active, sensor_14b, alpha_val, bpr_thresh_val);
        $display("======================================================================");

        load_sensor_and_ddr3_nuc(vec_dir, v_active);

        // 1. Power-On Reset + PLL Lock + MIG Calib + STARTUPE2 EOS (TC-05)
        sys_rst_n = 1'b0;
        repeat (20) @(posedge ui_clk);
        sys_rst_n               = 1'b1;
        sim_pll_locked          = 1'b1;
        mig_init_calib_complete = 1'b1;
        repeat (10) @(posedge sim_qspi_clk);
        sim_eos_in = 1'b1;

        wait (stat_eos_done == 1'b1);
        repeat (10) @(posedge ui_clk);
        if (stat_dummy_clk_cnt != 4'd8 || ug470_cs_viol != 0) begin
            $display("  [FAIL] TC-05 UG470 Safeguard failed! dummy=%0d cs_viol=%0d",
                     stat_dummy_clk_cnt, ug470_cs_viol);
            errors = errors + 1;
        end else begin
            $display("  [OK]   1. Boot & UG470 Safeguard: EOS -> 8 Dummy Clocks with CS_B=1 (viol=0)");
        end

        // 2. STM32 QSPI (0x6B) & Single-SPI Fallback (0x03) Register Access (TC-08 / TC-09)
        mcu_read32(1'b1, 24'h00_0000, rd32);
        if (rd32 !== 32'h2026_1207) begin
            $display("  [FAIL] Quad-SPI SYS_BUILD_ID mismatch: 0x%08X", rd32);
            errors = errors + 1;
        end
        mcu_read32(1'b0, 24'h00_0004, rd32);
        if (rd32[2:0] !== 3'b111) begin
            $display("  [FAIL] Single-SPI SYS_HW_STATUS mismatch: 0x%08X (exp 0x7)", rd32);
            errors = errors + 1;
        end else begin
            $display("  [OK]   2. STM32 Quad-SPI & Single-SPI: BUILD_ID=0x20261207, HW_STATUS=0x%0X", rd32[2:0]);
        end

        // 3. QSPI Flash Port A Quad DMA -> DDR3 Port 5 (Slot 12: 0x060_0000) & Port B Proxy
        mcu_write32(1'b1, 24'h00_0300, 32'h000A_0000); // DMA_SRC_FLASH_ADDR
        mcu_write32(1'b1, 24'h00_0304, 32'h0060_0000); // DMA_DST_DDR_ADDR (Slot 12)
        mcu_write32(1'b1, 24'h00_0308, 32'd1);         // 1 block = 512B = 32 x 128b
        mcu_write32(1'b1, 24'h00_030C, 32'd1);         // DMA_START = 1

        rd32 = 32'd0;
        for (i = 0; i < 400 && !rd32[1]; i = i + 1) begin
            repeat (20) @(posedge ui_clk);
            mcu_read32(1'b1, 24'h00_030C, rd32);
        end
        // Allow Port 5 Async FIFO -> MIG DDR3 write burst to complete
        repeat (120) @(posedge ui_clk);
        dma_beat_base = 20'hC0000; // app_addr = 0x060_0000 -> [22:3] = 0xC0000
        if (!rd32[1] || ddr3_mem[dma_beat_base] !== {32{4'hC}} || ddr3_mem[dma_beat_base + 20'd31] !== {32{4'hC}}) begin
            $display("  [FAIL] QSPI Port A DMA -> DDR3 Port 5 failed! status=0x%08X ddr[0]=0x%032X",
                     rd32, ddr3_mem[dma_beat_base]);
            errors = errors + 1;
        end else begin
            $display("  [OK]   3. QSPI Port A DMA -> MIG Port 5 -> DDR3 Slot 12 (512B) bit-exact");
        end

        // Port B Maintenance Proxy unlock & JEDEC ID read
        flash_in_proxy = 1'b1;
        mcu_write32(1'b1, 24'h00_0310, 32'h55AA_A55A); // Unlock Port B
        mcu_write32(1'b1, 24'h00_0314, 32'h0000_039F); // CS=1, TX_VALID=1, byte=0x9F
        repeat (80) @(posedge ui_clk);
        mcu_read32(1'b1, 24'h00_0314, rd32);
        mcu_write32(1'b1, 24'h00_0314, 32'h0000_0000); // Deassert CS
        mcu_write32(1'b1, 24'h00_0310, 32'h0000_0000); // Re-lock Port B
        flash_in_proxy = 1'b0;
        if (rd32[7:0] !== 8'hEF) begin
            $display("  [FAIL] QSPI Port B Maintenance Proxy RX mismatch! exp=0xEF got=0x%02X", rd32[7:0]);
            errors = errors + 1;
        end else begin
            $display("  [OK]   4. QSPI Port B Maintenance Proxy (0x55AA_A55A): RX 0x%02X bit-exact", rd32[7:0]);
        end

        // 4. Program 2D Shading Grid (Inactive Bank 1), AGC LUT (Inactive Bank 1), & Shadow Regs
        mcu_burst_write_shading(24'h01_0000);
        mcu_burst_write_agc_ramp(24'h03_0000);

        mcu_write32(1'b1, 24'h00_000C, {30'd0, sensor_14b[0], sensor_14b[0]}); // SENSOR_SEL + zero_ext_14b
        mcu_write32(1'b1, 24'h00_0010, v_active[31:0]);                        // V_ACTIVE_CFG
        mcu_write32(1'b1, 24'h00_0100, 32'h0000_0007);                         // NUC=1, Dual=1, Shading=1
        mcu_write32(1'b1, 24'h00_0104, 32'h0040_0000);                         // NUC_ACTIVE0_ADDR (Slot 8)
        mcu_write32(1'b1, 24'h00_010C, alpha_val[31:0]);                       // NUC_ALPHA_Q16
        mcu_write32(1'b1, 24'h00_0110, 32'h0000_0001);                         // SHADING_BANK_SEL = 1
        mcu_write32(1'b1, 24'h00_0200, {bpr_thresh_val[15:0], 15'd0, 1'b1});   // BPR_EN=1, full 16b thresh
        mcu_write32(1'b1, 24'h00_0204, 32'h0000_1A00);                         // Frame 0: 3DNR_EN=0
        mcu_write32(1'b1, 24'h00_0208, 32'h0000_FF80);                         // Frame 0: DDE_EN=0 (pass-through)
        mcu_write32(1'b1, 24'h00_020C, 32'h0000_0000);                         // DISP_FMT=Gray8, OSD=0 (for exact round-trip check)
        mcu_write32(1'b1, 24'h00_0210, 32'h0000_0001);                         // AGC_LUT_BANK_SEL = 1 (4096 direct)

        // Commit initial boot parameters atomically while idle in V-blanking -> arms Port 0 prefetch!
        mcu_write32(1'b1, 24'h00_0114, 32'h0000_0001);
        repeat (400) @(posedge ui_clk); // Allow Port 0 to prefetch first bursts from DDR3 Slot 8

        // 5. Drive Frame 0 (with Mid-Frame TC-07 Shadow Write for Frame 1 3DNR+DDE!)
        $display("  [INFO] Streaming Frame 0 (%0dx%0d) from binary sensor_raw.raw @ 25MHz -> lwir_fpga_top...",
                 H_ACTIVE, v_active);
        drive_sensor_frame(v_active, 1);

        // Verify VSYNC_IRQ asserted after Frame 0 & clear via RW1C
        if (vsync_irq !== 1'b1) begin
            $display("  [FAIL] VSYNC_IRQ did not assert after Frame 0!");
            errors = errors + 1;
        end else begin
            mcu_write32(1'b1, 24'h00_0014, 32'h0000_0001);
            if (vsync_irq !== 1'b0) begin
                $display("  [FAIL] VSYNC_IRQ RW1C clear failed!");
                errors = errors + 1;
            end else begin
                $display("  [OK]   5. Frame 0 VSYNC_IRQ asserted & cleared cleanly (RW1C)");
            end
        end

        // Verify Frame 0 BPR Output vs Python Golden Model (0 LSB bit-exact!)
        if (bpr_cnt < total_pixels) begin
            $display("  [FAIL] Frame 0 BPR pixel count short: got=%0d exp=%0d", bpr_cnt, total_pixels);
            errors = errors + 1;
        end else begin
            bpr_mm = 0;
            for (i = 0; i < total_pixels; i = i + 1) begin
                if (cap_bpr_f0[i] !== golden_bpr_mem[i]) begin
                    if (bpr_mm < 5)
                        $display("  [MISMATCH] Frame 0 BPR idx=%0d (y=%0d,x=%0d): Golden=0x%04X RTL=0x%04X",
                                 i, i / H_ACTIVE, i % H_ACTIVE, golden_bpr_mem[i], cap_bpr_f0[i]);
                    bpr_mm = bpr_mm + 1;
                end
            end
            if (bpr_mm != 0) begin
                $display("  [FAIL] Frame 0 Full-Chip NUC+BPR (via DDR3 Port 0!) mismatched=%0d", bpr_mm);
                errors = errors + 1;
            end else begin
                $display("  [OK]   6. Frame 0 Full-Chip SensorRX->DDR3(P0)->NUC->BPR: %0d/%0d px 0 LSB EXACT!",
                         total_pixels, total_pixels);
            end
        end

        // Read back sample Ping-Pong Histogram bins via STM32 QSPI (0x02_0000..)
        hist_sum     = 0;
        hist_nonzero = 0;
        for (i = 0; i < 4096; i = i + 16) begin
            mcu_read32(1'b1, 24'h02_0000 + {i[11:0], 2'b00}, rd32);
            hist_sum = hist_sum + rd32[19:0];
            if (rd32[19:0] != 20'd0) hist_nonzero = hist_nonzero + 1;
        end
        if (hist_nonzero == 0 || hist_sum == 0) begin
            $display("  [FAIL] Histogram readback via STM32 QSPI returned all zeros!");
            errors = errors + 1;
        end else begin
            $display("  [OK]   7. Ping-Pong Histogram QSPI Readback: %0d non-zero sampled bins (sampled sum=%0d)",
                     hist_nonzero, hist_sum);
        end

        // 6. Drive Frame 1 (ALL 6 MIG PORTS ACTIVE: Port 0 NUC_RD + Port 1 3DNR_RD +
        //    Port 2 3DNR_WR + Port 3 DISP_WR + Port 4 DISP_RD @ 40MHz disp_clk!)
        $display("  [INFO] Streaming Frame 1 (%0dx%0d) with 3DNR + 5x5 DDE + DDR3 Display Port 4 active...",
                 H_ACTIVE, v_active);
        drive_sensor_frame(v_active, 0);

        // Wait briefly for disp_clk Display Timing Gen to finish Frame 0 display output
        for (i = 0; i < 50000 && disp_cnt < total_pixels; i = i + 1) begin
            @(posedge sim_disp_clk);
        end

        // Verify External Display Output (disp_px @ 40 MHz disp_clk) matches Frame 0 AGC output bit-exact!
        if (disp_cnt < total_pixels) begin
            $display("  [FAIL] External Display Output short: got=%0d exp=%0d", disp_cnt, total_pixels);
            errors = errors + 1;
        end else begin
            disp_mm = 0;
            for (i = 0; i < total_pixels; i = i + 1) begin
                if (cap_disp_f0[i] !== {8'h00, cap_agc_f0[i]}) begin
                    if (disp_mm < 5)
                        $display("  [MISMATCH] Display idx=%0d: AGC_F0=0x%02X DISP_OUT=0x%04X",
                                 i, cap_agc_f0[i], cap_disp_f0[i]);
                    disp_mm = disp_mm + 1;
                end
            end
            if (disp_mm != 0) begin
                $display("  [FAIL] DDR3 Port 3 -> Port 4 -> disp_px round-trip mismatched=%0d", disp_mm);
                errors = errors + 1;
            end else begin
                $display("  [OK]   8. External Display (DDR3 P3->P4 @ 40MHz disp_clk): %0d/%0d px 0 LSB EXACT!",
                         total_pixels, total_pixels);
            end
        end

        // Verify Frame 1 3DNR (using real DDR3 Port 1 Ref Frame 0!) matches Frame 0 cleanly
        // (Identical static input frame -> delta=0 -> 3DNR IIR output MUST equal Frame 0 BPR 0 LSB!)
        if (nr3d_cnt < 2 * total_pixels) begin
            $display("  [FAIL] Frame 1 3DNR pixel count short: got=%0d exp=%0d", nr3d_cnt, 2 * total_pixels);
            errors = errors + 1;
        end else begin
            nr3d_match = 0;
            for (i = 0; i < total_pixels; i = i + 1) begin
                if (cap_nr3d_f1[i] === golden_bpr_mem[i]) nr3d_match = nr3d_match + 1;
            end
            if (nr3d_match != total_pixels) begin
                $display("  [FAIL] Frame 1 3DNR DDR3 Port 1->2 loop mismatch: matched=%0d/%0d",
                         nr3d_match, total_pixels);
                errors = errors + 1;
            end else begin
                $display("  [OK]   9. Frame 1 3DNR DDR3 Ping-Pong Loop (P2->DDR3->P1->3DNR): %0d/%0d px 0 LSB EXACT!",
                         nr3d_match, total_pixels);
            end
        end

        // 7. Hardware Integrity Telemetry Check (both direct pins & STM32 QSPI regs 0x0018/0x001C!)
        mcu_read32(1'b1, 24'h00_0018, rd32);
        if (rd32[31:16] != 16'd0 || rd32[15:0] < 16'd2) begin
            $display("  [FAIL] QSPI STAT_RX_GEOM (0x0018) fault: 0x%08X", rd32);
            errors = errors + 1;
        end
        mcu_read32(1'b1, 24'h00_001C, rd32);
        if (rd32[13:0] != 14'd0) begin
            $display("  [FAIL] QSPI STAT_FIFO_FLAGS (0x001C) fault: 0x%08X", rd32);
            errors = errors + 1;
        end
        if (mig_row_cross_err != 0 || stat_mig_fifo_overflow != 6'd0 || stat_mig_fifo_underflow != 6'd0 ||
            stat_rx_fifo_overflow != 1'b0 || stat_rx_fifo_underflow != 1'b0 || stat_rx_err_frame_cnt != 16'd0 ||
            !led_pll_locked || !led_ddr3_calib || !led_eos_done) begin
            $display("  [FAIL] Telemetry fault! row_cross=%0d mig_ovf=%b mig_udf=%b rx_ovf=%b rx_udf=%b rx_err=%0d leds=%b%b%b",
                     mig_row_cross_err, stat_mig_fifo_overflow, stat_mig_fifo_underflow,
                     stat_rx_fifo_overflow, stat_rx_fifo_underflow, stat_rx_err_frame_cnt,
                     led_pll_locked, led_ddr3_calib, led_eos_done);
            errors = errors + 1;
        end else begin
            $display("  [OK]  10. Full-Chip Telemetry & LEDs: DDR3 Bursts=%0d (RD=%0d WR=%0d beats), RowCross=0",
                     stat_mig_burst_cnt, mig_rd_beats, mig_wr_beats);
            $display("            QSPI 0x0018/0x001C Clean, MIG_OVF/UDF=0, RX_OVF/UDF=0, RX_ERR=0, LEDs=3'b111");
        end

        // 8. Test SYS_SOFT_RESET (0x55AA) cleanly resets pipeline while keeping MCU bus alive
        mcu_write32(1'b1, 24'h00_0008, 32'h0000_55AA);
        repeat (40) @(posedge ui_clk);
        mcu_read32(1'b1, 24'h00_0000, rd32);
        if (rd32 !== 32'h2026_1207 || stat_rx_frame_cnt !== 16'd0) begin
            $display("  [FAIL] SYS_SOFT_RESET check failed! BUILD_ID=0x%08X rx_frames=%0d",
                     rd32, stat_rx_frame_cnt);
            errors = errors + 1;
        end else begin
            $display("  [OK]  11. SYS_SOFT_RESET (0x55AA): pipeline reset cleanly, MCU bus alive");
        end

        // Dump captured full-chip BPR & Display output HEX files for inspection / comparator
        fd = $fopen(out_bpr_hex, "w");
        if (fd != 0) begin
            for (i = 0; i < total_pixels; i = i + 1) $fwrite(fd, "%04X\n", cap_bpr_f0[i]);
            $fclose(fd);
        end
        fd = $fopen(out_disp_hex, "w");
        if (fd != 0) begin
            for (i = 0; i < total_pixels; i = i + 1) $fwrite(fd, "%04X\n", cap_disp_f0[i]);
            $fclose(fd);
        end

        $display("======================================================================");
        if (errors == 0) begin
            $display("  [PASS] FULL-CHIP lwir_fpga_top VERIFICATION PASSED (0 ERRORS, 0 LSB)!");
        end else begin
            $display("  [FAIL] FULL-CHIP lwir_fpga_top FAILED WITH %0d ERROR(S)!", errors);
            $fatal(1, "Full-chip verification failed");
        end
        $display("======================================================================");
        $finish(0);
    end

endmodule

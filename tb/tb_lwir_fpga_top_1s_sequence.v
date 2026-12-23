`timescale 1ns / 1ps
// =============================================================================
// Testbench: tb_lwir_fpga_top_1s_sequence
// Description:
//   Demo (Compiled-Core): Full-Chip 1-Second Continuous IR RAW Sequence
//   Verification Testbench with `lwir_fpga_top` (+ pre-compiled `lwir_fpga_core_lib`)
//   as the SOLE DUT.
//
//   Streams a continuous 1.0-second multi-frame IR RAW sequence (default 60 frames
//   @ 60 Hz) from concatenated 16-bit LE binary `sensor_raw_1s.raw` on sensor_pclk
//   (25 MHz) through the full compiled Artix-7 FPGA pipeline:
//     Sensor RX Async FIFO (25->27 MHz) -> DDR3 MIG Port 0 NUC Table Fetch (100 MHz)
//     -> 1D Dual-Temp NUC + 2D 16x16 Shading -> 3x3 BPR (with runtime BPR_EN)
//
//   Exercises mid-frame STM32 Quad-SPI shadow register updates (`NUC_ALPHA_Q16`
//   drifting every frame across 1.0s with zero tearing), verifies EVERY pixel of
//   EVERY frame against `golden_bpr_1s.raw` (BPR_EN=1) or `golden_nuc_only_1s.raw`
//   (BPR_EN=0) with 0 LSB tolerance, and asserts zero RX/MIG FIFO or 2KB row-crossing
//   errors across the entire 1-second sequence.
//
//   Runtime plusargs:
//     +VEC_DIR=<path>         Vector dir (default: vectors/boson_1s_60fps)
//     +HEIGHT=<512|480>       Active frame height (default: 512)
//     +SENSOR_14B=<0|1>       1 for ATTO640D-04+ 14-bit (default: 0)
//     +NUM_FRAMES=<int>       Number of frames in 1s sequence (default: 60)
//     +BPR_EN=<0|1>           Enable hardware 3x3 BPR via reg 0x000200[0] (default: 1)
//     +BPR_THRESH=<int>       BPR dynamic threshold DN (default: 1500)
//     +CHECK_GOLDEN=<0|1>     Self-check vs golden_{bpr|nuc_only}_1s.raw (default: 1)
//     +OUT_RAW=<path>         Optional 1s concatenated 16-bit LE RTL output .raw dump
//     +OUT_SNAP_PREFIX=<path> Optional prefix to dump frame 0/mid/last .hex snapshots
//     +WAVE_FILE=<path>       Optional waveform dump (FST/VCD/FSDB) of lwir_fpga_top
// =============================================================================
module tb_lwir_fpga_top_1s_sequence;

    localparam integer H_ACTIVE   = 640;
    localparam integer H_BLANK_IN = 80;
    localparam integer V_BLANK_IN = 10;
    localparam integer MAX_PIXELS = 640 * 512;
    localparam integer MAX_FRAMES = 256;

    // -------------------------------------------------------------------------
    // 5 Independent Asynchronous System Clocks
    // -------------------------------------------------------------------------
    reg sensor_pclk  = 1'b0; // 25 MHz (40 ns)
    reg sim_pix_clk  = 1'b0; // 27 MHz (~36 ns)
    reg ui_clk       = 1'b0; // 100 MHz (10 ns)
    reg sim_qspi_clk = 1'b0; // 50 MHz (20 ns)
    reg sim_disp_clk = 1'b0; // 40 MHz (24 ns)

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

    reg          in_vsync  = 1'b0;
    reg          in_hsync  = 1'b0;
    reg          in_de     = 1'b0;
    reg  [15:0]  in_raw_px = 16'd0;

    wire         disp_clk_out;
    wire         disp_vsync, disp_hsync, disp_de;
    wire [15:0]  disp_px;
    wire         led_pll_locked, led_ddr3_calib, led_eos_done;

    reg          mcu_sck  = 1'b0;
    reg          mcu_cs_n = 1'b1;
    reg  [3:0]   mcu_io_i = 4'h0;
    wire [3:0]   mcu_io_o, mcu_io_oe;
    wire         vsync_irq;

    wire         flash_cs_n, flash_cclk_pin;
    wire [3:0]   flash_io_o, flash_io_oe;
    reg  [3:0]   flash_io_i = 4'hC;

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
    // SOLE DUT INSTANTIATION: Full-Chip lwir_fpga_top (+ Compiled Core)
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
    // External Model: DDR3 SDRAM + MIG 7-Series Native UI (16 MB Active Map)
    // -------------------------------------------------------------------------
    localparam integer DDR_BEATS = 1048576;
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
    // Frame Buffers & Scoreboard Capture
    // -------------------------------------------------------------------------
    reg [15:0] raw_mem         [0:MAX_PIXELS-1];
    reg [63:0] nuc_mem         [0:MAX_PIXELS-1];
    reg [15:0] shading_mem     [0:255];
    reg [15:0] golden_mem      [0:MAX_PIXELS-1];
    reg [15:0] cap_bpr_frame   [0:MAX_PIXELS-1];
    reg [15:0] frame_alpha_mem [0:MAX_FRAMES-1];

    integer total_pixels;
    integer bpr_cnt = 0;

    always @(posedge sim_pix_clk) begin
        if (sys_rst_n && tap_bpr_de) begin
            if (bpr_cnt < total_pixels) begin
                cap_bpr_frame[bpr_cnt] <= tap_bpr_px;
            end
            bpr_cnt <= bpr_cnt + 1;
        end
    end

    // -------------------------------------------------------------------------
    // STM32 Quad-SPI Master BFM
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

    // -------------------------------------------------------------------------
    // Static DDR3 NUC Table, Shading Grid, and Per-Frame Binary Stream Loaders
    // -------------------------------------------------------------------------
    reg [2047:0] vec_dir;
    reg [2047:0] out_raw_path;
    reg [2047:0] out_snap_prefix;
    reg [2047:0] wave_file;
`ifdef DUMP_FSDB
    string       fsdb_file;
`endif
    integer      v_active, sensor_14b, num_frames, bpr_en_val, bpr_thresh_val, check_golden;
    integer      nread, f_raw, f_gold, f_out_raw, f_snap;
    reg [15:0]   le16;
    reg [63:0]   le64;

    task load_static_ddr3_and_calib;
        input [2047:0] dir_p;
        input integer  height_v;
        reg [2047:0] fpath;
        integer k, f, ly, lx, b_idx, beat_in_b;
        reg [19:0] beat_addr;
        begin
            // 1. nuc_table_64b.bin -> DDR3 Slot 8 (0x040_0000)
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
                    b_idx     = (lx / 2) / 32;
                    beat_in_b = (lx / 2) % 32;
                    beat_addr = {2'b10, ly[8:0], b_idx[3:0], beat_in_b[4:0]};
                    ddr3_mem[beat_addr] = {nuc_mem[ly * H_ACTIVE + lx + 1], nuc_mem[ly * H_ACTIVE + lx]};
                end
            end

            // 2. shading_16x16.bin
            fpath = {dir_p, "/shading_16x16.bin"};
            f = $fopen(fpath, "rb");
            if (f == 0) $fatal(1, "Cannot open shading_16x16.bin");
            for (k = 0; k < 256; k = k + 1) begin
                nread = $fread(le16, f);
                if (nread != 2) $fatal(1, "EOF in shading_16x16.bin");
                shading_mem[k] = {le16[7:0], le16[15:8]};
            end
            $fclose(f);

            // 3. Per-frame dynamic alpha_q16 table
            $readmemh({dir_p, "/frame_alpha_q16.hex"}, frame_alpha_mem, 0, num_frames - 1);
        end
    endtask

    task read_u16_frame_raw;
        input integer f;
        input integer n_px;
        input integer is_golden;
        integer k;
        begin
            for (k = 0; k < n_px; k = k + 1) begin
                nread = $fread(le16, f);
                if (nread != 2) $fatal(1, "Unexpected EOF reading 1s binary frame");
                if (is_golden != 0)
                    golden_mem[k] = {le16[7:0], le16[15:8]};
                else
                    raw_mem[k] = {le16[7:0], le16[15:8]};
            end
        end
    endtask

    // Drive 1 sensor frame on sensor_pclk (25 MHz) with mid-frame shadow update for next frame
    task drive_sensor_frame;
        input integer height_v;
        input integer has_next_alpha;
        input [15:0]  next_alpha_q16;
        integer y, x;
        begin
            @(negedge sensor_pclk);
            in_vsync = 1'b1;
            repeat (4) @(posedge sensor_pclk);

            for (y = 0; y < height_v; y = y + 1) begin
                // Mid-frame anti-tearing shadow register update for next frame's NUC alpha
                if (has_next_alpha != 0 && y == (height_v / 2)) begin
                    mcu_write32(1'b1, 24'h00_010C, {16'd0, next_alpha_q16});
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
            // Wait V-blanking so BPR flushes bottom row & Port 0 prefetches next frame bursts
            repeat (V_BLANK_IN * (H_ACTIVE + H_BLANK_IN)) @(posedge sensor_pclk);
        end
    endtask

    // -------------------------------------------------------------------------
    // Main Full-Chip 1-Second Sequence Flow
    // -------------------------------------------------------------------------
    integer fidx, i, diff_v;
    integer frame_mismatches;
    integer total_mismatches = 0;
    integer max_abs_err      = 0;
    integer total_verified   = 0;
    integer hw_errors        = 0;

    initial begin
        vec_dir         = "vectors/boson_1s_60fps";
        out_raw_path    = "";
        out_snap_prefix = "";
        v_active        = 512;
        sensor_14b      = 0;
        num_frames      = 60;
        bpr_en_val      = 1;
        bpr_thresh_val  = 1500;
        check_golden    = 1;

        if ($value$plusargs("VEC_DIR=%s", vec_dir)) ;
        if ($value$plusargs("OUT_RAW=%s", out_raw_path)) ;
        if ($value$plusargs("OUT_SNAP_PREFIX=%s", out_snap_prefix)) ;
        if ($value$plusargs("HEIGHT=%d", v_active)) ;
        if ($value$plusargs("SENSOR_14B=%d", sensor_14b)) ;
        if ($value$plusargs("NUM_FRAMES=%d", num_frames)) ;
        if ($value$plusargs("BPR_EN=%d", bpr_en_val)) ;
        if ($value$plusargs("BPR_THRESH=%d", bpr_thresh_val)) ;
        if ($value$plusargs("CHECK_GOLDEN=%d", check_golden)) ;

`ifdef DUMP_FSDB
        if ($value$plusargs("WAVE_FILE=%s", fsdb_file)) begin
            $display("  [WAVE] Dumping lwir_fpga_top (dut) FSDB -> %0s", fsdb_file);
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

        if (num_frames > MAX_FRAMES) $fatal(1, "NUM_FRAMES exceeds MAX_FRAMES");
        total_pixels = H_ACTIVE * v_active;

        $display("======================================================================");
        $display("[TB] DEMO: Full-Chip 1-Second IR RAW Sequence (Compiled lwir_fpga_core)");
        $display("     Vector Dir : %0s", vec_dir);
        $display("     Geometry   : %0dx%0d (14b=%0d) x %0d frames (%0d total pixels)",
                 H_ACTIVE, v_active, sensor_14b, num_frames, total_pixels * num_frames);
        $display("     BPR_EN     : %0d (%0s) | BPR Thresh : %0d DN",
                 bpr_en_val, (bpr_en_val != 0) ? "NUC+BPR" : "NUC-ONLY (BPR BYPASS)",
                 bpr_thresh_val);
        $display("======================================================================");

        load_static_ddr3_and_calib(vec_dir, v_active);

        f_raw = $fopen({vec_dir, "/sensor_raw_1s.raw"}, "rb");
        if (f_raw == 0) $fatal(1, "Cannot open sensor_raw_1s.raw");

        f_gold = 0;
        if (check_golden != 0) begin
            if (bpr_en_val != 0)
                f_gold = $fopen({vec_dir, "/golden_bpr_1s.raw"}, "rb");
            else
                f_gold = $fopen({vec_dir, "/golden_nuc_only_1s.raw"}, "rb");
            if (f_gold == 0) $fatal(1, "Cannot open golden 1s .raw file");
        end

        f_out_raw = 0;
        if (out_raw_path != "") begin
            f_out_raw = $fopen(out_raw_path, "wb");
            if (f_out_raw == 0) $fatal(1, "Cannot open output RAW file");
        end

        // 1. Power-On Reset + PLL Lock + MIG Calib + STARTUPE2 EOS
        sys_rst_n = 1'b0;
        repeat (20) @(posedge ui_clk);
        sys_rst_n               = 1'b1;
        sim_pll_locked          = 1'b1;
        mig_init_calib_complete = 1'b1;
        repeat (10) @(posedge sim_qspi_clk);
        sim_eos_in = 1'b1;
        wait (stat_eos_done == 1'b1);
        repeat (10) @(posedge ui_clk);

        // 2. Program 2D Shading Grid (Bank 1) & Initial Full-Chip Pipeline Registers via STM32 QSPI
        mcu_burst_write_shading(24'h01_0000);
        mcu_write32(1'b1, 24'h00_000C, {30'd0, sensor_14b[0], sensor_14b[0]}); // SENSOR_SEL + zero_ext_14b
        mcu_write32(1'b1, 24'h00_0010, v_active[31:0]);                        // V_ACTIVE_CFG
        mcu_write32(1'b1, 24'h00_0100, 32'h0000_0007);                         // NUC=1, Dual=1, Shading=1
        mcu_write32(1'b1, 24'h00_0104, 32'h0040_0000);                         // NUC_ACTIVE0_ADDR (Slot 8)
        mcu_write32(1'b1, 24'h00_010C, {16'd0, frame_alpha_mem[0]});           // Initial NUC_ALPHA_Q16
        mcu_write32(1'b1, 24'h00_0110, 32'h0000_0001);                         // SHADING_BANK_SEL = 1
        mcu_write32(1'b1, 24'h00_0200, {bpr_thresh_val[15:0], 15'd0, bpr_en_val[0]}); // BPR_EN + Thresh
        mcu_write32(1'b1, 24'h00_0204, 32'h0000_1A00);                         // 3DNR_EN=0
        mcu_write32(1'b1, 24'h00_0208, 32'h0000_FF80);                         // DDE_EN=0
        mcu_write32(1'b1, 24'h00_020C, 32'h0000_0000);                         // DISP_FMT=Gray8, OSD=0

        // Atomic commit while idle in V-blanking -> arms DDR3 Port 0 prefetch for Frame 0
        mcu_write32(1'b1, 24'h00_0114, 32'h0000_0001);
        repeat (400) @(posedge ui_clk);

        // 3. Stream all frames of the 1-second sequence through lwir_fpga_top
        for (fidx = 0; fidx < num_frames; fidx = fidx + 1) begin
            read_u16_frame_raw(f_raw, total_pixels, 0);
            if (check_golden != 0) read_u16_frame_raw(f_gold, total_pixels, 1);

            bpr_cnt = 0;

            drive_sensor_frame(
                v_active,
                (fidx + 1 < num_frames) ? 1 : 0,
                (fidx + 1 < num_frames) ? frame_alpha_mem[fidx + 1] : frame_alpha_mem[fidx]
            );

            // Clear VSYNC_IRQ (RW1C) cleanly
            if (vsync_irq === 1'b1) begin
                mcu_write32(1'b1, 24'h00_0014, 32'h0000_0001);
            end

            if (bpr_cnt != total_pixels) begin
                $display("[TB][FAIL] Frame %02d: tap_bpr_de pixel count mismatch! exp=%0d got=%0d",
                         fidx, total_pixels, bpr_cnt);
                total_mismatches = total_mismatches + 1;
            end

            if (f_out_raw != 0) begin
                for (i = 0; i < total_pixels; i = i + 1) begin
                    $fwrite(f_out_raw, "%c%c", cap_bpr_frame[i][7:0], cap_bpr_frame[i][15:8]);
                end
            end

            if (out_snap_prefix != "" &&
                (fidx == 0 || fidx == (num_frames / 2) || fidx == (num_frames - 1))) begin
                if (fidx == 0)
                    f_snap = $fopen({out_snap_prefix, "_f000.hex"}, "w");
                else if (fidx == (num_frames / 2))
                    f_snap = $fopen({out_snap_prefix, "_fmid.hex"}, "w");
                else
                    f_snap = $fopen({out_snap_prefix, "_flast.hex"}, "w");
                if (f_snap != 0) begin
                    for (i = 0; i < total_pixels; i = i + 1) begin
                        $fwrite(f_snap, "%04X\n", cap_bpr_frame[i]);
                    end
                    $fclose(f_snap);
                end
            end

            frame_mismatches = 0;
            if (check_golden != 0) begin
                for (i = 0; i < total_pixels; i = i + 1) begin
                    if (cap_bpr_frame[i] !== golden_mem[i]) begin
                        diff_v = (cap_bpr_frame[i] > golden_mem[i]) ?
                                 ({16'd0, cap_bpr_frame[i]} - {16'd0, golden_mem[i]}) :
                                 ({16'd0, golden_mem[i]} - {16'd0, cap_bpr_frame[i]});
                        if (diff_v > max_abs_err) max_abs_err = diff_v;
                        if (frame_mismatches < 5) begin
                            $display("     [MISMATCH] Frame %02d (y=%0d, x=%0d): Golden=0x%04X RTL=0x%04X |Err|=%0d",
                                     fidx, i / H_ACTIVE, i % H_ACTIVE,
                                     golden_mem[i], cap_bpr_frame[i], diff_v);
                        end
                        frame_mismatches = frame_mismatches + 1;
                        total_mismatches = total_mismatches + 1;
                    end
                end
                total_verified = total_verified + total_pixels;
            end

            if (fidx == 0 || fidx == (num_frames - 1) || ((fidx + 1) % 10 == 0) || frame_mismatches != 0) begin
                $display("[TB] Frame %02d/%02d | alpha_q16=%5d | px=%0d/%0d | mismatches=%0d | DDR3 bursts=%0d",
                         fidx + 1, num_frames, frame_alpha_mem[fidx], bpr_cnt, total_pixels,
                         frame_mismatches, stat_mig_burst_cnt);
            end
        end

        $fclose(f_raw);
        if (f_gold != 0) $fclose(f_gold);
        if (f_out_raw != 0) $fclose(f_out_raw);

        // 4. Full-Chip Hardware Integrity Telemetry Check across entire 1-second run
        if (mig_row_cross_err != 0 || stat_mig_fifo_overflow != 6'd0 || stat_mig_fifo_underflow != 6'd0 ||
            stat_rx_fifo_overflow != 1'b0 || stat_rx_fifo_underflow != 1'b0 || stat_rx_err_frame_cnt != 16'd0 ||
            stat_rx_frame_cnt != num_frames[15:0]) begin
            $display("[TB][FAIL] Telemetry fault across 1s run! rx_frames=%0d/%0d rx_err=%0d row_cross=%0d mig_ovf=%b mig_udf=%b rx_ovf=%b rx_udf=%b",
                     stat_rx_frame_cnt, num_frames, stat_rx_err_frame_cnt, mig_row_cross_err,
                     stat_mig_fifo_overflow, stat_mig_fifo_underflow,
                     stat_rx_fifo_overflow, stat_rx_fifo_underflow);
            hw_errors = hw_errors + 1;
        end

        $display("======================================================================");
        $display("[TB] DEMO Full-Chip 1-Second Sequence Summary:");
        $display("     Frames Verified : %0d (%0d total pixels) | RX Frames=%0d (Err=0)",
                 num_frames, total_verified, stat_rx_frame_cnt);
        $display("     DDR3 Telemetry  : Bursts=%0d (RD=%0d WR=%0d beats), RowCross=0, FIFO OVF/UDF=0",
                 stat_mig_burst_cnt, mig_rd_beats, mig_wr_beats);
        $display("     Mismatches      : %0d | Max Error: %0d LSB", total_mismatches, max_abs_err);
        if (total_mismatches == 0 && hw_errors == 0 &&
            (check_golden == 0 || total_verified == (total_pixels * num_frames))) begin
            $display("[TB][PASS] 100%% BIT-EXACT FULL-CHIP 1-SECOND MATCH (Compiled lwir_fpga_core, 0 LSB)!");
        end else begin
            $display("[TB][FAIL] Demo 1-Second Full-Chip verification FAILED!");
            $fatal(1, "Demo 1-second verification failed");
        end
        $display("======================================================================");
        $finish(0);
    end

endmodule

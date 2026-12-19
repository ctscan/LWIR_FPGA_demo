// DESCRIPTION: Verilator generated Verilog
// Wrapper module for DPI protected library
// This module requires liblwir_fpga_core_lib.a or liblwir_fpga_core_lib.so to work
// See instructions in your simulator for how to use DPI libraries

module lwir_fpga_core_lib (
        input logic sensor_pclk
        , input logic pix_clk
        , input logic ui_clk
        , input logic ui_rst_n
        , input logic qspi_clk
        , input logic disp_clk
        , input logic mcu_sck
        , input logic mcu_cs_n
        , input logic pll_locked
        , input logic mig_init_calib_complete
        , input logic sim_eos_in
        , input logic in_vsync
        , input logic in_hsync
        , input logic in_de
        , output logic disp_vsync
        , output logic disp_hsync
        , output logic disp_de
        , input logic [3:0]  mcu_io_i
        , output logic [3:0]  mcu_io_o
        , output logic [3:0]  mcu_io_oe
        , output logic vsync_irq
        , output logic flash_cs_n
        , output logic flash_cclk_pin
        , output logic [3:0]  flash_io_o
        , output logic [3:0]  flash_io_oe
        , input logic [3:0]  flash_io_i
        , output logic [2:0]  app_cmd
        , output logic app_en
        , input logic app_rdy
        , output logic app_wdf_wren
        , output logic app_wdf_end
        , input logic app_wdf_rdy
        , input logic app_rd_data_valid
        , output logic tap_bpr_vsync
        , output logic tap_bpr_de
        , output logic tap_nr3d_de
        , output logic tap_dde_de
        , output logic tap_agc_de
        , output logic [7:0]  tap_agc_u8
        , output logic stat_rx_fifo_overflow
        , output logic stat_rx_fifo_underflow
        , output logic [5:0]  stat_mig_fifo_overflow
        , output logic [5:0]  stat_mig_fifo_underflow
        , output logic stat_eos_done
        , output logic [3:0]  stat_dummy_clk_cnt
        , input logic [15:0]  in_raw_px
        , output logic [15:0]  disp_px
        , output logic [15:0]  app_wdf_mask
        , output logic [15:0]  tap_bpr_px
        , output logic [15:0]  tap_nr3d_px
        , output logic [15:0]  tap_dde_px
        , output logic [15:0]  stat_rx_frame_cnt
        , output logic [15:0]  stat_rx_err_frame_cnt
        , output logic [27:0]  app_addr
        , output logic [127:0]  app_wdf_data
        , input logic [127:0]  app_rd_data
        , output logic [31:0]  stat_mig_burst_cnt
    );
    
    // Precision of submodule (commented out to avoid requiring timescale on all modules)
    // timeunit 1ns;
    // timeprecision 1ps;
    
    // Checks to make sure the .sv wrapper and library agree
    import "DPI-C" function void lwir_fpga_core_lib_protectlib_check_hash(int protectlib_hash__V);
    
    // Creates an instance of the library module at initial-time
    // (one for each instance in the user's design) also evaluates
    // the library module's initial process
    import "DPI-C" function chandle lwir_fpga_core_lib_protectlib_create(string scope__V);
    
    // Updates all non-clock inputs and retrieves the results
    import "DPI-C" function longint lwir_fpga_core_lib_protectlib_combo_update (
        chandle handle__V
        , input logic pll_locked
        , input logic mig_init_calib_complete
        , input logic sim_eos_in
        , input logic in_vsync
        , input logic in_hsync
        , input logic in_de
        , output logic disp_vsync
        , output logic disp_hsync
        , output logic disp_de
        , input logic [3:0]  mcu_io_i
        , output logic [3:0]  mcu_io_o
        , output logic [3:0]  mcu_io_oe
        , output logic vsync_irq
        , output logic flash_cs_n
        , output logic flash_cclk_pin
        , output logic [3:0]  flash_io_o
        , output logic [3:0]  flash_io_oe
        , input logic [3:0]  flash_io_i
        , output logic [2:0]  app_cmd
        , output logic app_en
        , input logic app_rdy
        , output logic app_wdf_wren
        , output logic app_wdf_end
        , input logic app_wdf_rdy
        , input logic app_rd_data_valid
        , output logic tap_bpr_vsync
        , output logic tap_bpr_de
        , output logic tap_nr3d_de
        , output logic tap_dde_de
        , output logic tap_agc_de
        , output logic [7:0]  tap_agc_u8
        , output logic stat_rx_fifo_overflow
        , output logic stat_rx_fifo_underflow
        , output logic [5:0]  stat_mig_fifo_overflow
        , output logic [5:0]  stat_mig_fifo_underflow
        , output logic stat_eos_done
        , output logic [3:0]  stat_dummy_clk_cnt
        , input logic [15:0]  in_raw_px
        , output logic [15:0]  disp_px
        , output logic [15:0]  app_wdf_mask
        , output logic [15:0]  tap_bpr_px
        , output logic [15:0]  tap_nr3d_px
        , output logic [15:0]  tap_dde_px
        , output logic [15:0]  stat_rx_frame_cnt
        , output logic [15:0]  stat_rx_err_frame_cnt
        , output logic [27:0]  app_addr
        , output logic [127:0]  app_wdf_data
        , input logic [127:0]  app_rd_data
        , output logic [31:0]  stat_mig_burst_cnt
    );
    
    // Updates all clocks and retrieves the results
    import "DPI-C" function longint lwir_fpga_core_lib_protectlib_seq_update(
        chandle handle__V
        , input logic sensor_pclk
        , input logic pix_clk
        , input logic ui_clk
        , input logic ui_rst_n
        , input logic qspi_clk
        , input logic disp_clk
        , input logic mcu_sck
        , input logic mcu_cs_n
        , output logic disp_vsync
        , output logic disp_hsync
        , output logic disp_de
        , output logic [3:0]  mcu_io_o
        , output logic [3:0]  mcu_io_oe
        , output logic vsync_irq
        , output logic flash_cs_n
        , output logic flash_cclk_pin
        , output logic [3:0]  flash_io_o
        , output logic [3:0]  flash_io_oe
        , output logic [2:0]  app_cmd
        , output logic app_en
        , output logic app_wdf_wren
        , output logic app_wdf_end
        , output logic tap_bpr_vsync
        , output logic tap_bpr_de
        , output logic tap_nr3d_de
        , output logic tap_dde_de
        , output logic tap_agc_de
        , output logic [7:0]  tap_agc_u8
        , output logic stat_rx_fifo_overflow
        , output logic stat_rx_fifo_underflow
        , output logic [5:0]  stat_mig_fifo_overflow
        , output logic [5:0]  stat_mig_fifo_underflow
        , output logic stat_eos_done
        , output logic [3:0]  stat_dummy_clk_cnt
        , output logic [15:0]  disp_px
        , output logic [15:0]  app_wdf_mask
        , output logic [15:0]  tap_bpr_px
        , output logic [15:0]  tap_nr3d_px
        , output logic [15:0]  tap_dde_px
        , output logic [15:0]  stat_rx_frame_cnt
        , output logic [15:0]  stat_rx_err_frame_cnt
        , output logic [27:0]  app_addr
        , output logic [127:0]  app_wdf_data
        , output logic [31:0]  stat_mig_burst_cnt
    );
    
    // Need to convince some simulators that the input to the module
    // must be evaluated before evaluating the clock edge
    import "DPI-C" function void lwir_fpga_core_lib_protectlib_combo_ignore(
        chandle handle__V
        , input logic pll_locked
        , input logic mig_init_calib_complete
        , input logic sim_eos_in
        , input logic in_vsync
        , input logic in_hsync
        , input logic in_de
        , input logic [3:0]  mcu_io_i
        , input logic [3:0]  flash_io_i
        , input logic app_rdy
        , input logic app_wdf_rdy
        , input logic app_rd_data_valid
        , input logic [15:0]  in_raw_px
        , input logic [127:0]  app_rd_data
    );
    
    // Evaluates the library module's final process
    import "DPI-C" function void lwir_fpga_core_lib_protectlib_final(chandle handle__V);
    
    // verilator tracing_off
    chandle handle__V;
    time last_combo_seqnum__V;
    time last_seq_seqnum__V;

    logic disp_vsync_combo__V;
    logic disp_hsync_combo__V;
    logic disp_de_combo__V;
    logic [3:0]  mcu_io_o_combo__V;
    logic [3:0]  mcu_io_oe_combo__V;
    logic vsync_irq_combo__V;
    logic flash_cs_n_combo__V;
    logic flash_cclk_pin_combo__V;
    logic [3:0]  flash_io_o_combo__V;
    logic [3:0]  flash_io_oe_combo__V;
    logic [2:0]  app_cmd_combo__V;
    logic app_en_combo__V;
    logic app_wdf_wren_combo__V;
    logic app_wdf_end_combo__V;
    logic tap_bpr_vsync_combo__V;
    logic tap_bpr_de_combo__V;
    logic tap_nr3d_de_combo__V;
    logic tap_dde_de_combo__V;
    logic tap_agc_de_combo__V;
    logic [7:0]  tap_agc_u8_combo__V;
    logic stat_rx_fifo_overflow_combo__V;
    logic stat_rx_fifo_underflow_combo__V;
    logic [5:0]  stat_mig_fifo_overflow_combo__V;
    logic [5:0]  stat_mig_fifo_underflow_combo__V;
    logic stat_eos_done_combo__V;
    logic [3:0]  stat_dummy_clk_cnt_combo__V;
    logic [15:0]  disp_px_combo__V;
    logic [15:0]  app_wdf_mask_combo__V;
    logic [15:0]  tap_bpr_px_combo__V;
    logic [15:0]  tap_nr3d_px_combo__V;
    logic [15:0]  tap_dde_px_combo__V;
    logic [15:0]  stat_rx_frame_cnt_combo__V;
    logic [15:0]  stat_rx_err_frame_cnt_combo__V;
    logic [27:0]  app_addr_combo__V;
    logic [127:0]  app_wdf_data_combo__V;
    logic [31:0]  stat_mig_burst_cnt_combo__V;
    logic disp_vsync_seq__V;
    logic disp_hsync_seq__V;
    logic disp_de_seq__V;
    logic [3:0]  mcu_io_o_seq__V;
    logic [3:0]  mcu_io_oe_seq__V;
    logic vsync_irq_seq__V;
    logic flash_cs_n_seq__V;
    logic flash_cclk_pin_seq__V;
    logic [3:0]  flash_io_o_seq__V;
    logic [3:0]  flash_io_oe_seq__V;
    logic [2:0]  app_cmd_seq__V;
    logic app_en_seq__V;
    logic app_wdf_wren_seq__V;
    logic app_wdf_end_seq__V;
    logic tap_bpr_vsync_seq__V;
    logic tap_bpr_de_seq__V;
    logic tap_nr3d_de_seq__V;
    logic tap_dde_de_seq__V;
    logic tap_agc_de_seq__V;
    logic [7:0]  tap_agc_u8_seq__V;
    logic stat_rx_fifo_overflow_seq__V;
    logic stat_rx_fifo_underflow_seq__V;
    logic [5:0]  stat_mig_fifo_overflow_seq__V;
    logic [5:0]  stat_mig_fifo_underflow_seq__V;
    logic stat_eos_done_seq__V;
    logic [3:0]  stat_dummy_clk_cnt_seq__V;
    logic [15:0]  disp_px_seq__V;
    logic [15:0]  app_wdf_mask_seq__V;
    logic [15:0]  tap_bpr_px_seq__V;
    logic [15:0]  tap_nr3d_px_seq__V;
    logic [15:0]  tap_dde_px_seq__V;
    logic [15:0]  stat_rx_frame_cnt_seq__V;
    logic [15:0]  stat_rx_err_frame_cnt_seq__V;
    logic [27:0]  app_addr_seq__V;
    logic [127:0]  app_wdf_data_seq__V;
    logic [31:0]  stat_mig_burst_cnt_seq__V;
    logic disp_vsync_tmp__V;
    logic disp_hsync_tmp__V;
    logic disp_de_tmp__V;
    logic [3:0]  mcu_io_o_tmp__V;
    logic [3:0]  mcu_io_oe_tmp__V;
    logic vsync_irq_tmp__V;
    logic flash_cs_n_tmp__V;
    logic flash_cclk_pin_tmp__V;
    logic [3:0]  flash_io_o_tmp__V;
    logic [3:0]  flash_io_oe_tmp__V;
    logic [2:0]  app_cmd_tmp__V;
    logic app_en_tmp__V;
    logic app_wdf_wren_tmp__V;
    logic app_wdf_end_tmp__V;
    logic tap_bpr_vsync_tmp__V;
    logic tap_bpr_de_tmp__V;
    logic tap_nr3d_de_tmp__V;
    logic tap_dde_de_tmp__V;
    logic tap_agc_de_tmp__V;
    logic [7:0]  tap_agc_u8_tmp__V;
    logic stat_rx_fifo_overflow_tmp__V;
    logic stat_rx_fifo_underflow_tmp__V;
    logic [5:0]  stat_mig_fifo_overflow_tmp__V;
    logic [5:0]  stat_mig_fifo_underflow_tmp__V;
    logic stat_eos_done_tmp__V;
    logic [3:0]  stat_dummy_clk_cnt_tmp__V;
    logic [15:0]  disp_px_tmp__V;
    logic [15:0]  app_wdf_mask_tmp__V;
    logic [15:0]  tap_bpr_px_tmp__V;
    logic [15:0]  tap_nr3d_px_tmp__V;
    logic [15:0]  tap_dde_px_tmp__V;
    logic [15:0]  stat_rx_frame_cnt_tmp__V;
    logic [15:0]  stat_rx_err_frame_cnt_tmp__V;
    logic [27:0]  app_addr_tmp__V;
    logic [127:0]  app_wdf_data_tmp__V;
    logic [31:0]  stat_mig_burst_cnt_tmp__V;
    // Hash value to make sure this file and the corresponding
    // library agree
    localparam int protectlib_hash__V = 32'd3745383650;

    initial begin
        lwir_fpga_core_lib_protectlib_check_hash(protectlib_hash__V);
        handle__V = lwir_fpga_core_lib_protectlib_create($sformatf("%m"));
    end
    
    // Combinatorialy evaluate changes to inputs
    always @* begin
        last_combo_seqnum__V = lwir_fpga_core_lib_protectlib_combo_update(
            handle__V
            , pll_locked
            , mig_init_calib_complete
            , sim_eos_in
            , in_vsync
            , in_hsync
            , in_de
            , disp_vsync_combo__V
            , disp_hsync_combo__V
            , disp_de_combo__V
            , mcu_io_i
            , mcu_io_o_combo__V
            , mcu_io_oe_combo__V
            , vsync_irq_combo__V
            , flash_cs_n_combo__V
            , flash_cclk_pin_combo__V
            , flash_io_o_combo__V
            , flash_io_oe_combo__V
            , flash_io_i
            , app_cmd_combo__V
            , app_en_combo__V
            , app_rdy
            , app_wdf_wren_combo__V
            , app_wdf_end_combo__V
            , app_wdf_rdy
            , app_rd_data_valid
            , tap_bpr_vsync_combo__V
            , tap_bpr_de_combo__V
            , tap_nr3d_de_combo__V
            , tap_dde_de_combo__V
            , tap_agc_de_combo__V
            , tap_agc_u8_combo__V
            , stat_rx_fifo_overflow_combo__V
            , stat_rx_fifo_underflow_combo__V
            , stat_mig_fifo_overflow_combo__V
            , stat_mig_fifo_underflow_combo__V
            , stat_eos_done_combo__V
            , stat_dummy_clk_cnt_combo__V
            , in_raw_px
            , disp_px_combo__V
            , app_wdf_mask_combo__V
            , tap_bpr_px_combo__V
            , tap_nr3d_px_combo__V
            , tap_dde_px_combo__V
            , stat_rx_frame_cnt_combo__V
            , stat_rx_err_frame_cnt_combo__V
            , app_addr_combo__V
            , app_wdf_data_combo__V
            , app_rd_data
            , stat_mig_burst_cnt_combo__V
        );
    end
    
    // Evaluate clock edges
    always @(posedge sensor_pclk or negedge sensor_pclk, posedge pix_clk or negedge pix_clk, posedge ui_clk or negedge ui_clk, posedge ui_rst_n or negedge ui_rst_n, posedge qspi_clk or negedge qspi_clk, posedge disp_clk or negedge disp_clk, posedge mcu_sck or negedge mcu_sck, posedge mcu_cs_n or negedge mcu_cs_n) begin
        lwir_fpga_core_lib_protectlib_combo_ignore(
            handle__V
            , pll_locked
            , mig_init_calib_complete
            , sim_eos_in
            , in_vsync
            , in_hsync
            , in_de
            , mcu_io_i
            , flash_io_i
            , app_rdy
            , app_wdf_rdy
            , app_rd_data_valid
            , in_raw_px
            , app_rd_data
        );
        last_seq_seqnum__V <= lwir_fpga_core_lib_protectlib_seq_update(
            handle__V
            , sensor_pclk
            , pix_clk
            , ui_clk
            , ui_rst_n
            , qspi_clk
            , disp_clk
            , mcu_sck
            , mcu_cs_n
            , disp_vsync_tmp__V
            , disp_hsync_tmp__V
            , disp_de_tmp__V
            , mcu_io_o_tmp__V
            , mcu_io_oe_tmp__V
            , vsync_irq_tmp__V
            , flash_cs_n_tmp__V
            , flash_cclk_pin_tmp__V
            , flash_io_o_tmp__V
            , flash_io_oe_tmp__V
            , app_cmd_tmp__V
            , app_en_tmp__V
            , app_wdf_wren_tmp__V
            , app_wdf_end_tmp__V
            , tap_bpr_vsync_tmp__V
            , tap_bpr_de_tmp__V
            , tap_nr3d_de_tmp__V
            , tap_dde_de_tmp__V
            , tap_agc_de_tmp__V
            , tap_agc_u8_tmp__V
            , stat_rx_fifo_overflow_tmp__V
            , stat_rx_fifo_underflow_tmp__V
            , stat_mig_fifo_overflow_tmp__V
            , stat_mig_fifo_underflow_tmp__V
            , stat_eos_done_tmp__V
            , stat_dummy_clk_cnt_tmp__V
            , disp_px_tmp__V
            , app_wdf_mask_tmp__V
            , tap_bpr_px_tmp__V
            , tap_nr3d_px_tmp__V
            , tap_dde_px_tmp__V
            , stat_rx_frame_cnt_tmp__V
            , stat_rx_err_frame_cnt_tmp__V
            , app_addr_tmp__V
            , app_wdf_data_tmp__V
            , stat_mig_burst_cnt_tmp__V
        );
        disp_vsync_seq__V <= disp_vsync_tmp__V;
        disp_hsync_seq__V <= disp_hsync_tmp__V;
        disp_de_seq__V <= disp_de_tmp__V;
        mcu_io_o_seq__V <= mcu_io_o_tmp__V;
        mcu_io_oe_seq__V <= mcu_io_oe_tmp__V;
        vsync_irq_seq__V <= vsync_irq_tmp__V;
        flash_cs_n_seq__V <= flash_cs_n_tmp__V;
        flash_cclk_pin_seq__V <= flash_cclk_pin_tmp__V;
        flash_io_o_seq__V <= flash_io_o_tmp__V;
        flash_io_oe_seq__V <= flash_io_oe_tmp__V;
        app_cmd_seq__V <= app_cmd_tmp__V;
        app_en_seq__V <= app_en_tmp__V;
        app_wdf_wren_seq__V <= app_wdf_wren_tmp__V;
        app_wdf_end_seq__V <= app_wdf_end_tmp__V;
        tap_bpr_vsync_seq__V <= tap_bpr_vsync_tmp__V;
        tap_bpr_de_seq__V <= tap_bpr_de_tmp__V;
        tap_nr3d_de_seq__V <= tap_nr3d_de_tmp__V;
        tap_dde_de_seq__V <= tap_dde_de_tmp__V;
        tap_agc_de_seq__V <= tap_agc_de_tmp__V;
        tap_agc_u8_seq__V <= tap_agc_u8_tmp__V;
        stat_rx_fifo_overflow_seq__V <= stat_rx_fifo_overflow_tmp__V;
        stat_rx_fifo_underflow_seq__V <= stat_rx_fifo_underflow_tmp__V;
        stat_mig_fifo_overflow_seq__V <= stat_mig_fifo_overflow_tmp__V;
        stat_mig_fifo_underflow_seq__V <= stat_mig_fifo_underflow_tmp__V;
        stat_eos_done_seq__V <= stat_eos_done_tmp__V;
        stat_dummy_clk_cnt_seq__V <= stat_dummy_clk_cnt_tmp__V;
        disp_px_seq__V <= disp_px_tmp__V;
        app_wdf_mask_seq__V <= app_wdf_mask_tmp__V;
        tap_bpr_px_seq__V <= tap_bpr_px_tmp__V;
        tap_nr3d_px_seq__V <= tap_nr3d_px_tmp__V;
        tap_dde_px_seq__V <= tap_dde_px_tmp__V;
        stat_rx_frame_cnt_seq__V <= stat_rx_frame_cnt_tmp__V;
        stat_rx_err_frame_cnt_seq__V <= stat_rx_err_frame_cnt_tmp__V;
        app_addr_seq__V <= app_addr_tmp__V;
        app_wdf_data_seq__V <= app_wdf_data_tmp__V;
        stat_mig_burst_cnt_seq__V <= stat_mig_burst_cnt_tmp__V;
    end
    
    // Select between combinatorial and sequential results
    always @* begin
        if (last_seq_seqnum__V > last_combo_seqnum__V) begin
            disp_vsync = disp_vsync_seq__V;
            disp_hsync = disp_hsync_seq__V;
            disp_de = disp_de_seq__V;
            mcu_io_o = mcu_io_o_seq__V;
            mcu_io_oe = mcu_io_oe_seq__V;
            vsync_irq = vsync_irq_seq__V;
            flash_cs_n = flash_cs_n_seq__V;
            flash_cclk_pin = flash_cclk_pin_seq__V;
            flash_io_o = flash_io_o_seq__V;
            flash_io_oe = flash_io_oe_seq__V;
            app_cmd = app_cmd_seq__V;
            app_en = app_en_seq__V;
            app_wdf_wren = app_wdf_wren_seq__V;
            app_wdf_end = app_wdf_end_seq__V;
            tap_bpr_vsync = tap_bpr_vsync_seq__V;
            tap_bpr_de = tap_bpr_de_seq__V;
            tap_nr3d_de = tap_nr3d_de_seq__V;
            tap_dde_de = tap_dde_de_seq__V;
            tap_agc_de = tap_agc_de_seq__V;
            tap_agc_u8 = tap_agc_u8_seq__V;
            stat_rx_fifo_overflow = stat_rx_fifo_overflow_seq__V;
            stat_rx_fifo_underflow = stat_rx_fifo_underflow_seq__V;
            stat_mig_fifo_overflow = stat_mig_fifo_overflow_seq__V;
            stat_mig_fifo_underflow = stat_mig_fifo_underflow_seq__V;
            stat_eos_done = stat_eos_done_seq__V;
            stat_dummy_clk_cnt = stat_dummy_clk_cnt_seq__V;
            disp_px = disp_px_seq__V;
            app_wdf_mask = app_wdf_mask_seq__V;
            tap_bpr_px = tap_bpr_px_seq__V;
            tap_nr3d_px = tap_nr3d_px_seq__V;
            tap_dde_px = tap_dde_px_seq__V;
            stat_rx_frame_cnt = stat_rx_frame_cnt_seq__V;
            stat_rx_err_frame_cnt = stat_rx_err_frame_cnt_seq__V;
            app_addr = app_addr_seq__V;
            app_wdf_data = app_wdf_data_seq__V;
            stat_mig_burst_cnt = stat_mig_burst_cnt_seq__V;
        end
        else begin
            disp_vsync = disp_vsync_combo__V;
            disp_hsync = disp_hsync_combo__V;
            disp_de = disp_de_combo__V;
            mcu_io_o = mcu_io_o_combo__V;
            mcu_io_oe = mcu_io_oe_combo__V;
            vsync_irq = vsync_irq_combo__V;
            flash_cs_n = flash_cs_n_combo__V;
            flash_cclk_pin = flash_cclk_pin_combo__V;
            flash_io_o = flash_io_o_combo__V;
            flash_io_oe = flash_io_oe_combo__V;
            app_cmd = app_cmd_combo__V;
            app_en = app_en_combo__V;
            app_wdf_wren = app_wdf_wren_combo__V;
            app_wdf_end = app_wdf_end_combo__V;
            tap_bpr_vsync = tap_bpr_vsync_combo__V;
            tap_bpr_de = tap_bpr_de_combo__V;
            tap_nr3d_de = tap_nr3d_de_combo__V;
            tap_dde_de = tap_dde_de_combo__V;
            tap_agc_de = tap_agc_de_combo__V;
            tap_agc_u8 = tap_agc_u8_combo__V;
            stat_rx_fifo_overflow = stat_rx_fifo_overflow_combo__V;
            stat_rx_fifo_underflow = stat_rx_fifo_underflow_combo__V;
            stat_mig_fifo_overflow = stat_mig_fifo_overflow_combo__V;
            stat_mig_fifo_underflow = stat_mig_fifo_underflow_combo__V;
            stat_eos_done = stat_eos_done_combo__V;
            stat_dummy_clk_cnt = stat_dummy_clk_cnt_combo__V;
            disp_px = disp_px_combo__V;
            app_wdf_mask = app_wdf_mask_combo__V;
            tap_bpr_px = tap_bpr_px_combo__V;
            tap_nr3d_px = tap_nr3d_px_combo__V;
            tap_dde_px = tap_dde_px_combo__V;
            stat_rx_frame_cnt = stat_rx_frame_cnt_combo__V;
            stat_rx_err_frame_cnt = stat_rx_err_frame_cnt_combo__V;
            app_addr = app_addr_combo__V;
            app_wdf_data = app_wdf_data_combo__V;
            stat_mig_burst_cnt = stat_mig_burst_cnt_combo__V;
        end
    end
    
    final lwir_fpga_core_lib_protectlib_final(handle__V);
    
endmodule

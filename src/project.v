`default_nettype none

module tt_um_mxfp4_quant (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);

  localparam [1:0] OP_CLEAR = 2'b00;
  localparam [1:0] OP_PASS1 = 2'b01;
  localparam [1:0] OP_PASS2 = 2'b10;
  localparam [1:0] OP_META  = 2'b11;

  wire [1:0] op_mode    = ui_in[1:0];
  wire       cfg_oas    = ui_in[2];
  wire       cfg_rnd    = ui_in[3];
  wire       bus_dir    = ui_in[5];
  wire       bus_strobe = ui_in[6];
  wire       blk_commit = ui_in[7];

  reg [6:0] absmax;
  reg [2:0] shift_reg;
  reg [7:0] sat_count;
  reg [3:0] q_e2m1;
  reg       q_valid;
  reg       q_sat;
  reg       scale_ready;
  reg [1:0] meta_idx;
  reg       bus_strobe_d;
  reg       blk_commit_d;

  wire bus_strobe_rise = bus_strobe && !bus_strobe_d;
  wire blk_commit_rise = blk_commit && !blk_commit_d;

  wire       in_sign = uio_in[7];
  wire [6:0] neg_mag = 7'd0 - uio_in[6:0];
  wire [6:0] in_mag  = (uio_in == 8'h80) ? 7'd127 : (in_sign ? neg_mag : uio_in[6:0]);

  reg [2:0] lead_idx;
  reg [1:0] oas_hi2;
  always @(*) begin
    if (absmax[6]) begin
      lead_idx = 3'd6;
      oas_hi2  = absmax[5:4];
    end else if (absmax[5]) begin
      lead_idx = 3'd5;
      oas_hi2  = absmax[4:3];
    end else if (absmax[4]) begin
      lead_idx = 3'd4;
      oas_hi2  = absmax[3:2];
    end else if (absmax[3]) begin
      lead_idx = 3'd3;
      oas_hi2  = absmax[2:1];
    end else if (absmax[2]) begin
      lead_idx = 3'd2;
      oas_hi2  = absmax[1:0];
    end else if (absmax[1]) begin
      lead_idx = 3'd1;
      oas_hi2  = 2'b00;
    end else begin
      lead_idx = 3'd0;
      oas_hi2  = 2'b00;
    end
  end

  wire [2:0] base_shift = (lead_idx >= 3'd2) ? (lead_idx - 3'd2) : 3'd0;
  wire       oas_bump   = cfg_oas && (lead_idx >= 3'd2) && (oas_hi2 == 2'b11);
  wire [2:0] calc_shift = base_shift + {2'b00, oas_bump};

  wire [8:0] scaled = {in_mag, 2'b00} >> shift_reg;

  reg sticky;
  always @(*) begin
    case (shift_reg)
      3'd3:    sticky = in_mag[0];
      3'd4:    sticky = |in_mag[1:0];
      3'd5:    sticky = |in_mag[2:0];
      default: sticky = 1'b0;
    endcase
  end

  wire quant_sat = (scaled > 9'd24) || ((scaled == 9'd24) && sticky);

  reg [2:0] e2m1_mag;
  always @(*) begin
    if (cfg_rnd) begin
      if (scaled < 9'd2)
        e2m1_mag = 3'b000;
      else if (scaled < 9'd4)
        e2m1_mag = 3'b001;
      else if (scaled < 9'd6)
        e2m1_mag = 3'b010;
      else if (scaled < 9'd8)
        e2m1_mag = 3'b011;
      else if (scaled < 9'd12)
        e2m1_mag = 3'b100;
      else if (scaled < 9'd16)
        e2m1_mag = 3'b101;
      else if (scaled < 9'd24)
        e2m1_mag = 3'b110;
      else
        e2m1_mag = 3'b111;
    end else begin
      if ((scaled == 9'd0) || ((scaled == 9'd1) && !sticky))
        e2m1_mag = 3'b000;
      else if (((scaled == 9'd1) && sticky) || (scaled == 9'd2))
        e2m1_mag = 3'b001;
      else if (((scaled >= 9'd3) && (scaled <= 9'd4)) || ((scaled == 9'd5) && !sticky))
        e2m1_mag = 3'b010;
      else if (((scaled == 9'd5) && sticky) || (scaled == 9'd6))
        e2m1_mag = 3'b011;
      else if (((scaled >= 9'd7) && (scaled <= 9'd9)) || ((scaled == 9'd10) && !sticky))
        e2m1_mag = 3'b100;
      else if (((scaled == 9'd10) && sticky) || ((scaled >= 9'd11) && (scaled <= 9'd13)))
        e2m1_mag = 3'b101;
      else if (((scaled >= 9'd14) && (scaled <= 9'd19)) || ((scaled == 9'd20) && !sticky))
        e2m1_mag = 3'b110;
      else
        e2m1_mag = 3'b111;
    end
  end

  always @(posedge clk) begin
    if (!rst_n) begin
      absmax       <= 7'd0;
      shift_reg    <= 3'd0;
      sat_count    <= 8'd0;
      q_e2m1       <= 4'd0;
      q_valid      <= 1'b0;
      q_sat        <= 1'b0;
      scale_ready  <= 1'b0;
      meta_idx     <= 2'd0;
      bus_strobe_d <= 1'b0;
      blk_commit_d <= 1'b0;
    end else begin
      bus_strobe_d <= bus_strobe;
      blk_commit_d <= blk_commit;

      if (op_mode == OP_CLEAR) begin
        absmax      <= 7'd0;
        shift_reg   <= 3'd0;
        sat_count   <= 8'd0;
        q_e2m1      <= 4'd0;
        q_valid     <= 1'b0;
        q_sat       <= 1'b0;
        scale_ready <= 1'b0;
        meta_idx    <= 2'd0;
      end else begin
        if (op_mode != OP_META)
          meta_idx <= 2'd0;

        if (blk_commit_rise) begin
          shift_reg   <= calc_shift;
          sat_count   <= 8'd0;
          scale_ready <= 1'b1;
          q_valid     <= 1'b0;
          q_sat       <= 1'b0;
          meta_idx    <= 2'd0;
        end else if (op_mode == OP_PASS1) begin
          q_valid <= 1'b0;
          q_sat   <= 1'b0;
          if (bus_strobe_rise && !bus_dir) begin
            if (in_mag > absmax)
              absmax <= in_mag;
          end
        end else if (op_mode == OP_PASS2) begin
          if (bus_strobe_rise && !bus_dir) begin
            q_e2m1  <= {in_sign, e2m1_mag};
            q_valid <= 1'b1;
            q_sat   <= quant_sat;
            if (quant_sat && (sat_count != 8'hFF))
              sat_count <= sat_count + 8'd1;
          end
        end else begin
          if (bus_strobe_rise && bus_dir)
            meta_idx <= (meta_idx == 2'd2) ? 2'd0 : (meta_idx + 2'd1);
        end
      end
    end
  end

  wire [7:0] e8m0 = 8'd127 + {5'd0, shift_reg};

  assign uo_out[3:0] = q_e2m1;
  assign uo_out[4]   = q_valid;
  assign uo_out[5]   = q_sat;
  assign uo_out[6]   = (absmax == 7'd0);
  assign uo_out[7]   = scale_ready;

  assign uio_out = (meta_idx == 2'd0) ? e8m0 :
                   (meta_idx == 2'd1) ? {1'b0, absmax} :
                                        sat_count;
  assign uio_oe  = {8{bus_dir}};

  wire _unused = &{ena, ui_in[4], 1'b0};

endmodule

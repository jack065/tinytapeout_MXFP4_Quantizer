## How it works

`tt_um_mxfp4_quant` is a zero-buffer, two-pass streaming OCP Microscaling (MXFP4) block quantizer.

1. **Pass 1 (`op_mode = 2'b01`):** Streams signed `INT8` activations on `uio[7:0]` with `bus_strobe` (`ui_in[6]`) to track the block `absmax` (clamping `-128` to `127`). Pulsing `blk_commit` (`ui_in[7]`) computes the shared `E8M0` exponent (with optional Overflow-Aware Scaling via `cfg_oas = ui_in[2]`).
2. **Pass 2 (`op_mode = 2'b10`):** Streams the same `INT8` block a second time. Each element is scaled by the latched `E8M0` shift and quantized on the fly to 4-bit `E2M1` on `uo_out[3:0]` (`q_e2m1`) with either Round-to-Nearest-Even (`cfg_rnd = 0`) or Truncate-toward-zero (`cfg_rnd = 1`).
3. **Metadata Readback (`op_mode = 2'b11`, `bus_dir = 1`):** Reads `E8M0` (Byte 0), `absmax` (Byte 1), and `sat_count` (Byte 2) over `uio[7:0]` on successive `bus_strobe` rising edges.

## How to test

1. Drive a 10–25 MHz clock on `clk` and pulse `rst_n` low then high.
2. Clear state with `op_mode = 2'b00` (`ui_in[1:0]`).
3. Set `op_mode = 2'b01`, `bus_dir = 0`, and strobe each `INT8` sample on `uio[7:0]` using `bus_strobe`.
4. Pulse `blk_commit` (`ui_in[7]`) for 1 cycle; `scale_ready` (`uo_out[7]`) asserts high.
5. Set `op_mode = 2'b10` and strobe the `INT8` samples again, capturing `q_e2m1[3:0]` (`uo_out[3:0]`), `q_valid` (`uo_out[4]`), and `q_sat` (`uo_out[5]`).
6. Set `op_mode = 2'b11` and `bus_dir = 1` to read `E8M0`, `absmax`, and `sat_count` from `uio[7:0]`.

## External hardware

None

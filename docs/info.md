## How it works

`tt_um_mxfp4_quant` is a zero-buffer, two-pass streaming front-end quantizer and Ozaki limb slicer.

1. **Pass 1 (`op_mode = 2'b01`):** Streams signed `INT8` activations on `uio[7:0]` to track block `absmax` (`-128` clamped to `127`). Pulsing `blk_commit` latches the `E8M0` scale (with optional `Midmax` via `cfg_midmax = ui_in[2]`).
2. **Pass 2 (`op_mode = 2'b10`, `cfg_ozaki = 0`):** Evaluates `E2M1` and symmetric `INT4` (`[-7, +7]`) in parallel, accumulating L1 quantization error (`err_e2m1`, `err_int4`) to drive `best_fmt` (`uo_out[5]`) while outputting the selected format (`cfg_fmt = ui_in[3]`) on `q_nibble[3:0]`.
3. **Ozaki Limb-Slice Mode (`op_mode = 2'b10`, `cfg_ozaki = 1`):** Outputs signed high limb `x[7:4]` (`cfg_fmt = 0`) or unsigned low limb `x[3:0]` (`cfg_fmt = 1`).
4. **Metadata Readback (`op_mode = 2'b11`, `bus_dir = 1`):** Reads `E8M0` (Byte 0), `absmax` (Byte 1), `sat_count` (Byte 2), and `{7'b0, best_fmt}` (Byte 3) over `uio[7:0]`.

## How to test

1. Drive 10–25 MHz on `clk` and reset with `rst_n`.
2. Clear with `op_mode = 2'b00`, stream `INT8` samples in `op_mode = 2'b01`, and pulse `blk_commit`.
3. Stream the same block in `op_mode = 2'b10` to capture `q_nibble[3:0]` and `best_fmt`, then read 4 metadata bytes in `op_mode = 2'b11`, `bus_dir = 1`.

## External hardware

None.

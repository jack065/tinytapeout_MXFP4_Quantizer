import random
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles

from golden import quantize_block

OP_CLEAR = 0
OP_PASS1 = 1
OP_PASS2 = 2
OP_META = 3


def set_ui(dut, op_mode=0, cfg_midmax=0, cfg_fmt=0, cfg_ozaki=0, bus_dir=0, bus_strobe=0, blk_commit=0):
    dut.ui_in.value = (
        (op_mode & 0x3)
        | ((cfg_midmax & 1) << 2)
        | ((cfg_fmt & 1) << 3)
        | ((cfg_ozaki & 1) << 4)
        | ((bus_dir & 1) << 5)
        | ((bus_strobe & 1) << 6)
        | ((blk_commit & 1) << 7)
    )


async def reset_dut(dut):
    dut.ena.value = 1
    dut.uio_in.value = 0
    set_ui(dut)
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 2)


async def run_block(dut, samples, cfg_midmax=0, cfg_fmt=0, cfg_ozaki=0):
    set_ui(dut, op_mode=OP_CLEAR)
    await ClockCycles(dut.clk, 2)

    if not cfg_ozaki:
        for x in samples:
            dut.uio_in.value = x & 0xFF
            set_ui(dut, op_mode=OP_PASS1, cfg_midmax=cfg_midmax, bus_strobe=0)
            await ClockCycles(dut.clk, 1)
            set_ui(dut, op_mode=OP_PASS1, cfg_midmax=cfg_midmax, bus_strobe=1)
            await ClockCycles(dut.clk, 1)

        set_ui(dut, op_mode=OP_PASS1, cfg_midmax=cfg_midmax, blk_commit=1)
        await ClockCycles(dut.clk, 2)
        set_ui(dut, op_mode=OP_PASS1, cfg_midmax=cfg_midmax, blk_commit=0)
        await ClockCycles(dut.clk, 1)
        assert ((int(dut.uo_out.value) >> 7) & 1) == 1

    blk_zero = (int(dut.uo_out.value) >> 6) & 1
    q_nibs = []
    for x in samples:
        dut.uio_in.value = x & 0xFF
        set_ui(dut, op_mode=OP_PASS2, cfg_midmax=cfg_midmax, cfg_fmt=cfg_fmt, cfg_ozaki=cfg_ozaki, bus_strobe=0)
        await ClockCycles(dut.clk, 1)
        set_ui(dut, op_mode=OP_PASS2, cfg_midmax=cfg_midmax, cfg_fmt=cfg_fmt, cfg_ozaki=cfg_ozaki, bus_strobe=1)
        await ClockCycles(dut.clk, 2)
        uo = int(dut.uo_out.value)
        assert ((uo >> 4) & 1) == 1
        q_nibs.append(uo & 0xF)

    best_fmt_pin = (int(dut.uo_out.value) >> 5) & 1

    meta = []
    for _ in range(5):
        set_ui(dut, op_mode=OP_META, bus_dir=1, bus_strobe=0)
        await ClockCycles(dut.clk, 1)
        assert int(dut.uio_oe.value) == 0xFF
        meta.append(int(dut.uio_out.value))
        set_ui(dut, op_mode=OP_META, bus_dir=1, bus_strobe=1)
        await ClockCycles(dut.clk, 2)

    set_ui(dut, op_mode=OP_META, bus_dir=0, bus_strobe=0)
    await ClockCycles(dut.clk, 1)
    assert int(dut.uio_oe.value) == 0x00

    return meta[0], meta[1], meta[2], meta[3], meta[4], blk_zero, best_fmt_pin, q_nibs


@cocotb.test()
async def test_gpu_quant_zero_and_ozaki(dut):
    cocotb.start_soon(Clock(dut.clk, 40, unit="ns").start())
    await reset_dut(dut)

    e8m0, absmax, sat_cnt, best_m, wrap_e8m0, blk_zero, best_p, q_nibs = await run_block(dut, [0] * 16)
    assert (e8m0, absmax, sat_cnt, best_m, wrap_e8m0, blk_zero, best_p) == (127, 0, 0, 0, 127, 1, 0)
    assert q_nibs == [0] * 16

    samples = [-128, -1, 0, 1, 15, 16, 127, -45]
    for cfg_fmt in (0, 1):
        exp = quantize_block(samples, cfg_fmt=cfg_fmt, cfg_ozaki=1)
        _, _, _, _, _, _, _, q = await run_block(dut, samples, cfg_fmt=cfg_fmt, cfg_ozaki=1)
        assert q == exp[5]


@cocotb.test()
async def test_gpu_quant_exhaustive_int8(dut):
    cocotb.start_soon(Clock(dut.clk, 40, unit="ns").start())
    await reset_dut(dut)

    all_int8 = list(range(-128, 128))
    for cfg_midmax in (0, 1):
        for cfg_fmt in (0, 1):
            exp_e8m0, exp_abs, exp_sat, exp_zero, exp_best, exp_q = quantize_block(
                all_int8, cfg_midmax=cfg_midmax, cfg_fmt=cfg_fmt, cfg_ozaki=0
            )
            e8m0, absmax, sat_cnt, best_m, wrap_e8m0, blk_zero, best_p, q_nibs = await run_block(
                dut, all_int8, cfg_midmax=cfg_midmax, cfg_fmt=cfg_fmt, cfg_ozaki=0
            )
            assert (e8m0, absmax, sat_cnt, best_m, wrap_e8m0, blk_zero, best_p) == (
                exp_e8m0, exp_abs, exp_sat, exp_best, exp_e8m0, exp_zero, exp_best
            )
            assert q_nibs == exp_q


@cocotb.test()
async def test_gpu_quant_if4_and_streaming(dut):
    cocotb.start_soon(Clock(dut.clk, 40, unit="ns").start())
    await reset_dut(dut)

    rng = random.Random(77)
    for k in (16, 32):
        samples = [rng.randint(-128, 127) for _ in range(k)]
        exp = quantize_block(samples, cfg_midmax=1, cfg_fmt=0)
        e8m0, absmax, sat_cnt, best_m, wrap_e8m0, blk_zero, best_p, q_nibs = await run_block(
            dut, samples, cfg_midmax=1, cfg_fmt=0
        )
        assert (e8m0, absmax, sat_cnt, blk_zero, best_m, q_nibs) == exp
        assert best_p == exp[4]
        assert wrap_e8m0 == exp[0]

import random
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles

from golden import quantize_block


OP_CLEAR = 0
OP_PASS1 = 1
OP_PASS2 = 2
OP_META = 3


def set_ui(dut, op_mode=0, cfg_oas=0, cfg_rnd=0, bus_dir=0, bus_strobe=0, blk_commit=0):
    dut.ui_in.value = (
        (op_mode & 0x3)
        | ((cfg_oas & 1) << 2)
        | ((cfg_rnd & 1) << 3)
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


async def clear_block(dut):
    set_ui(dut, op_mode=OP_CLEAR)
    await ClockCycles(dut.clk, 2)


async def run_block(dut, samples, cfg_oas=0, cfg_rnd=0):
    await clear_block(dut)

    for x in samples:
        dut.uio_in.value = x & 0xFF
        set_ui(dut, op_mode=OP_PASS1, cfg_oas=cfg_oas, cfg_rnd=cfg_rnd, bus_dir=0, bus_strobe=0)
        await ClockCycles(dut.clk, 1)
        set_ui(dut, op_mode=OP_PASS1, cfg_oas=cfg_oas, cfg_rnd=cfg_rnd, bus_dir=0, bus_strobe=1)
        await ClockCycles(dut.clk, 1)

    set_ui(dut, op_mode=OP_PASS1, cfg_oas=cfg_oas, cfg_rnd=cfg_rnd, bus_dir=0, bus_strobe=0, blk_commit=1)
    await ClockCycles(dut.clk, 2)
    set_ui(dut, op_mode=OP_PASS1, cfg_oas=cfg_oas, cfg_rnd=cfg_rnd, bus_dir=0, bus_strobe=0, blk_commit=0)
    await ClockCycles(dut.clk, 1)

    assert ((int(dut.uo_out.value) >> 7) & 1) == 1
    blk_zero = (int(dut.uo_out.value) >> 6) & 1

    q_nibbles = []
    q_sats = []
    for x in samples:
        dut.uio_in.value = x & 0xFF
        set_ui(dut, op_mode=OP_PASS2, cfg_oas=cfg_oas, cfg_rnd=cfg_rnd, bus_dir=0, bus_strobe=0)
        await ClockCycles(dut.clk, 1)
        set_ui(dut, op_mode=OP_PASS2, cfg_oas=cfg_oas, cfg_rnd=cfg_rnd, bus_dir=0, bus_strobe=1)
        await ClockCycles(dut.clk, 2)
        uo = int(dut.uo_out.value)
        assert ((uo >> 4) & 1) == 1
        q_nibbles.append(uo & 0xF)
        q_sats.append((uo >> 5) & 1)

    meta = []
    for _ in range(4):
        set_ui(dut, op_mode=OP_META, cfg_oas=cfg_oas, cfg_rnd=cfg_rnd, bus_dir=1, bus_strobe=0)
        await ClockCycles(dut.clk, 1)
        assert int(dut.uio_oe.value) == 0xFF
        meta.append(int(dut.uio_out.value))
        set_ui(dut, op_mode=OP_META, cfg_oas=cfg_oas, cfg_rnd=cfg_rnd, bus_dir=1, bus_strobe=1)
        await ClockCycles(dut.clk, 2)

    set_ui(dut, op_mode=OP_META, bus_dir=0, bus_strobe=0)
    await ClockCycles(dut.clk, 1)
    assert int(dut.uio_oe.value) == 0x00

    return meta[0], meta[1], meta[2], meta[3], blk_zero, q_nibbles, q_sats


@cocotb.test()
async def test_mxfp4_quant_reset_and_zero_block(dut):
    cocotb.start_soon(Clock(dut.clk, 40, unit="ns").start())
    await reset_dut(dut)

    assert int(dut.uio_oe.value) == 0x00
    assert (int(dut.uo_out.value) & 0xFF) == 0x40

    e8m0, absmax, sat_cnt, wrap_e8m0, blk_zero, q_nibs, q_sats = await run_block(dut, [0] * 16)
    assert e8m0 == 127
    assert absmax == 0
    assert sat_cnt == 0
    assert wrap_e8m0 == 127
    assert blk_zero == 1
    assert q_nibs == [0] * 16
    assert q_sats == [0] * 16


@cocotb.test()
async def test_mxfp4_quant_exhaustive_int8(dut):
    cocotb.start_soon(Clock(dut.clk, 40, unit="ns").start())
    await reset_dut(dut)

    all_int8 = list(range(-128, 128))
    for cfg_oas in (0, 1):
        for cfg_rnd in (0, 1):
            exp_e8m0, exp_absmax, exp_sat, exp_zero, exp_q, exp_qs = quantize_block(
                all_int8, cfg_oas=cfg_oas, cfg_rnd=cfg_rnd
            )
            e8m0, absmax, sat_cnt, wrap_e8m0, blk_zero, q_nibs, q_sats = await run_block(
                dut, all_int8, cfg_oas=cfg_oas, cfg_rnd=cfg_rnd
            )
            assert e8m0 == exp_e8m0
            assert wrap_e8m0 == exp_e8m0
            assert absmax == exp_absmax == 127
            assert sat_cnt == exp_sat
            assert blk_zero == exp_zero == 0
            assert q_nibs == exp_q
            assert q_sats == exp_qs


@cocotb.test()
async def test_mxfp4_quant_oas_boundaries(dut):
    cocotb.start_soon(Clock(dut.clk, 40, unit="ns").start())
    await reset_dut(dut)

    boundaries = [6, 7, 12, 13, 14, 15, 27, 28, 31, 55, 56, 63, 111, 112, 127]
    for b in boundaries:
        samples = [b, -b, b // 2, -(b // 3), 0, 1, -1, 2]
        for cfg_oas in (0, 1):
            exp = quantize_block(samples, cfg_oas=cfg_oas, cfg_rnd=0)
            e8m0, absmax, sat_cnt, wrap_e8m0, blk_zero, q_nibs, q_sats = await run_block(
                dut, samples, cfg_oas=cfg_oas, cfg_rnd=0
            )
            assert (e8m0, absmax, sat_cnt, blk_zero, q_nibs, q_sats) == exp
            assert wrap_e8m0 == exp[0]


@cocotb.test()
async def test_mxfp4_quant_streaming_blocks(dut):
    cocotb.start_soon(Clock(dut.clk, 40, unit="ns").start())
    await reset_dut(dut)

    rng = random.Random(42)
    for k in (16, 32, 64):
        samples = [rng.randint(-128, 127) for _ in range(k)]
        cfg_oas = k == 32
        cfg_rnd = k == 64
        exp = quantize_block(samples, cfg_oas=int(cfg_oas), cfg_rnd=int(cfg_rnd))
        e8m0, absmax, sat_cnt, wrap_e8m0, blk_zero, q_nibs, q_sats = await run_block(
            dut, samples, cfg_oas=int(cfg_oas), cfg_rnd=int(cfg_rnd)
        )
        assert (e8m0, absmax, sat_cnt, blk_zero, q_nibs, q_sats) == exp
        assert wrap_e8m0 == exp[0]

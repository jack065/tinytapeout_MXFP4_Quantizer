def int8_mag(x: int) -> tuple[int, int]:
    x_s = ((x + 128) % 256) - 128
    sign = 1 if x_s < 0 else 0
    if x_s == -128:
        return sign, 127
    return sign, abs(x_s)


def calc_shift(absmax: int, cfg_midmax: int) -> int:
    lead_idx = 0 if absmax <= 1 else absmax.bit_length() - 1
    base_shift = (lead_idx - 2) if lead_idx >= 2 else 0
    bump = 0
    if cfg_midmax and lead_idx >= 2:
        hi2 = (absmax >> (lead_idx - 2)) & 0x3
        if hi2 == 0x3:
            bump = 1
    return base_shift + bump


def quantize_elem(x: int, shift: int):
    sign, mag = int8_mag(x)
    scaled = (mag << 2) >> shift
    sticky = 1 if (shift >= 3 and (mag & ((1 << (shift - 2)) - 1)) != 0) else 0

    e2m1_sat = 1 if (scaled > 24 or (scaled == 24 and sticky)) else 0
    if scaled == 0 or (scaled == 1 and not sticky):
        e2m1_mag, deq_e2 = 0, 0
    elif (scaled == 1 and sticky) or scaled == 2:
        e2m1_mag, deq_e2 = 1, 2
    elif (3 <= scaled <= 4) or (scaled == 5 and not sticky):
        e2m1_mag, deq_e2 = 2, 4
    elif (scaled == 5 and sticky) or scaled == 6:
        e2m1_mag, deq_e2 = 3, 6
    elif (7 <= scaled <= 9) or (scaled == 10 and not sticky):
        e2m1_mag, deq_e2 = 4, 8
    elif (scaled == 10 and sticky) or (11 <= scaled <= 13):
        e2m1_mag, deq_e2 = 5, 12
    elif (14 <= scaled <= 19) or (scaled == 20 and not sticky):
        e2m1_mag, deq_e2 = 6, 16
    else:
        e2m1_mag, deq_e2 = 7, 24
    e2m1_nib = (sign << 3) | e2m1_mag

    frac = scaled & 0x3
    int4_up = 1 if (frac > 2 or (frac == 2 and (sticky or ((scaled >> 2) & 1)))) else 0
    int4_rnd = (scaled >> 2) + int4_up
    int4_sat = 1 if int4_rnd > 7 else 0
    int4_mag = 7 if int4_sat else int4_rnd
    int4_nib = 0 if int4_mag == 0 else ((-int4_mag) & 0xF if sign else int4_mag)
    deq_i4 = int4_mag << 2

    x_fp = 31 if scaled > 31 else scaled
    err_e2 = abs(x_fp - deq_e2)
    err_i4 = abs(x_fp - deq_i4)
    return e2m1_nib, int4_nib, e2m1_sat, int4_sat, err_e2, err_i4


def quantize_block(samples: list[int], cfg_midmax: int = 0, cfg_fmt: int = 0, cfg_ozaki: int = 0):
    if cfg_ozaki:
        nibs = [((x & 0xF) if cfg_fmt else ((x >> 4) & 0xF)) for x in samples]
        return 127, 0, 0, 1, 0, nibs

    absmax = 0
    for x in samples:
        _, mag = int8_mag(x)
        if mag > absmax:
            absmax = mag

    shift = calc_shift(absmax, cfg_midmax)
    e8m0 = 127 + shift
    blk_zero = 1 if absmax == 0 else 0

    q_nibs = []
    sat_count = 0
    err_e2_sum = 0
    err_i4_sum = 0
    for x in samples:
        e2_n, i4_n, e2_s, i4_s, de2, di4 = quantize_elem(x, shift)
        q_nibs.append(i4_n if cfg_fmt else e2_n)
        sat = i4_s if cfg_fmt else e2_s
        if sat and sat_count < 255:
            sat_count += 1
        err_e2_sum = min(0xFFF, err_e2_sum + de2)
        err_i4_sum = min(0xFFF, err_i4_sum + di4)

    best_fmt = 1 if err_i4_sum < err_e2_sum else 0
    return e8m0, absmax, sat_count, blk_zero, best_fmt, q_nibs

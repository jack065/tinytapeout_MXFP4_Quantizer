def int8_mag(x: int) -> tuple[int, int]:
    x_s = ((x + 128) % 256) - 128
    sign = 1 if x_s < 0 else 0
    if x_s == -128:
        return sign, 127
    return sign, abs(x_s)


def calc_shift(absmax: int, cfg_oas: int) -> int:
    if absmax <= 1:
        lead_idx = 0
    else:
        lead_idx = absmax.bit_length() - 1
    base_shift = (lead_idx - 2) if lead_idx >= 2 else 0
    oas_bump = 0
    if cfg_oas and lead_idx >= 2:
        hi2 = (absmax >> (lead_idx - 2)) & 0x3
        if hi2 == 0x3:
            oas_bump = 1
    return base_shift + oas_bump


def quantize_elem(x: int, shift: int, cfg_rnd: int) -> tuple[int, int]:
    sign, mag = int8_mag(x)
    scaled = (mag << 2) >> shift
    if shift >= 3:
        sticky = 1 if (mag & ((1 << (shift - 2)) - 1)) != 0 else 0
    else:
        sticky = 0

    q_sat = 1 if (scaled > 24 or (scaled == 24 and sticky)) else 0

    if cfg_rnd:
        if scaled < 2:
            e2m1_mag = 0
        elif scaled < 4:
            e2m1_mag = 1
        elif scaled < 6:
            e2m1_mag = 2
        elif scaled < 8:
            e2m1_mag = 3
        elif scaled < 12:
            e2m1_mag = 4
        elif scaled < 16:
            e2m1_mag = 5
        elif scaled < 24:
            e2m1_mag = 6
        else:
            e2m1_mag = 7
    else:
        if scaled == 0 or (scaled == 1 and not sticky):
            e2m1_mag = 0
        elif (scaled == 1 and sticky) or scaled == 2:
            e2m1_mag = 1
        elif (3 <= scaled <= 4) or (scaled == 5 and not sticky):
            e2m1_mag = 2
        elif (scaled == 5 and sticky) or scaled == 6:
            e2m1_mag = 3
        elif (7 <= scaled <= 9) or (scaled == 10 and not sticky):
            e2m1_mag = 4
        elif (scaled == 10 and sticky) or (11 <= scaled <= 13):
            e2m1_mag = 5
        elif (14 <= scaled <= 19) or (scaled == 20 and not sticky):
            e2m1_mag = 6
        else:
            e2m1_mag = 7

    return (sign << 3) | e2m1_mag, q_sat


def quantize_block(samples: list[int], cfg_oas: int = 0, cfg_rnd: int = 0):
    absmax = 0
    for x in samples:
        _, mag = int8_mag(x)
        if mag > absmax:
            absmax = mag

    shift = calc_shift(absmax, cfg_oas)
    e8m0 = 127 + shift
    blk_zero = 1 if absmax == 0 else 0

    q_nibbles = []
    q_sats = []
    sat_count = 0
    for x in samples:
        q, sat = quantize_elem(x, shift, cfg_rnd)
        q_nibbles.append(q)
        q_sats.append(sat)
        if sat and sat_count < 255:
            sat_count += 1

    return e8m0, absmax, sat_count, blk_zero, q_nibbles, q_sats

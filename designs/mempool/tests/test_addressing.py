"""The address map (ADDR-INT-001, ADDR-HYB-001, ADDR-BIJ-001 / VER-ADDR-001):
the hybrid scrambler composed with the interleaved decode is a bijection
for every legal s, transcribed from the clause's bit indices exactly as
mp_tile.sv implements them."""
import pytest

B, T, R = 4, 6, 8          # the design point: 16 banks, 64 tiles, 256 rows


def decode(a: int, s: int):
    if s and (a >> (T + s + B + 2)) == 0:
        o = a
        for i in range(s):
            o = (o & ~(1 << (B + 2 + T + i))) | (((a >> (B + 2 + i)) & 1) << (B + 2 + T + i))
        for i in range(T):
            o = (o & ~(1 << (B + 2 + i))) | (((a >> (B + 2 + s + i)) & 1) << (B + 2 + i))
        a = o
    return (a >> (2 + B)) & ((1 << T) - 1), (a >> 2) & ((1 << B) - 1), (a >> (2 + B + T)) & ((1 << R) - 1)


@pytest.mark.parametrize("s", range(R))
def test_bijection(s):
    seen = {decode(w << 2, s) for w in range(1 << (B + T + R))}
    assert len(seen) == 1 << (B + T + R)


@pytest.mark.parametrize("s", [1, 4, 7])
def test_sequential_region_stays_in_its_tile(s):
    region = 1 << (s + B + 2)
    for tile in (0, 1, 37, 63):
        tiles = {decode(tile * region + 4 * w, s)[0] for w in range(region // 4)}
        assert tiles == {tile}

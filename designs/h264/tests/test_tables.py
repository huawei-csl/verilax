"""VER-TAB-001: this tree's H.264 tables against the vendored design's.

Every table is read out of the clause's normative block by h264_ndf — never
copied into this file — and compared with the same table as the vendored
Bluespec computes it (h264_bsv). A disagreement means one of the two
transcriptions of the standard is wrong; which one is VER-XDEC-001's to settle.
"""

from __future__ import annotations

import h264_bsv as bsv
import h264_ndf as ndf
import pytest

# The two codes the vendored design decodes that the standard (and so the tree)
# does not have: VER-TAB-001 names them, and nothing else may be extra.
LENIENT_TZ = {(16, 1): {"000000000": 15}}
LENIENT_RB = {"00000000000": 14}


def _prefix_free(codes):
    codes = sorted(codes)
    return all(not b.startswith(a) for a, b in zip(codes, codes[1:]))


def test_coeff_token():
    tree = ndf.coeff_token()
    assert [len(tree[c]) for c in ("0", "2", "4", "8", "-1")] == [62, 62, 62, 62, 14]
    assert all(_prefix_free(col) for col in tree.values())
    assert bsv.coeff_token() == tree


def test_total_zeros():
    tree = ndf.total_zeros()
    assert sorted(tree) == [(4, n) for n in (1, 2, 3)] + [(16, n) for n in range(1, 16)]
    for (n, tc), table in tree.items():
        assert sorted(table.values()) == list(range(n - tc + 1)), (n, tc)   # one code per value
        assert _prefix_free(table), (n, tc)
    vendored = bsv.total_zeros()
    for key in tree:
        assert vendored[key] == {**tree[key], **LENIENT_TZ.get(key, {})}, key


def test_run_before():
    tree = ndf.run_before()
    vendored = bsv.run_before()
    for zl in range(1, 15):
        expect = list(range(zl + 1)) if zl <= 6 else list(range(15))
        assert sorted(tree[zl].values()) == expect, zl
        assert _prefix_free(tree[zl]), zl
        assert vendored[zl] == {**tree[zl], **(LENIENT_RB if zl > 6 else {})}, zl


def test_coded_block_pattern():
    tree = ndf.coded_block_pattern()
    for name, values in tree.items():
        assert sorted(values) == list(range(48)), name          # a permutation of 0..47
    assert bsv.coded_block_pattern() == {k: list(v) for k, v in tree.items()}


def test_deblocking_thresholds():
    alpha, beta, tc0 = ndf.deblocking()
    v_alpha, v_beta, v_tc = bsv.deblocking_tables()
    assert v_alpha == list(alpha)
    assert v_beta == list(beta)
    assert v_tc == list(tc0)


def test_chroma_qp():
    assert bsv.qpc() == list(ndf.qpc())


@pytest.mark.parametrize("clause", ["DEC-CT-001", "DEC-TZ-001", "DEC-RB-001", "DEC-CBP-001",
                                    "DEC-DBT-001", "DEC-QP-001"])
def test_every_table_clause_has_its_block(clause):
    assert ndf.blocks(clause), clause

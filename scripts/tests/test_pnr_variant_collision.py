"""A second config of a design must not write into the flat run's build (#144e).

ORFS puts a run's results, logs, reports and objects under
`<WORK_HOME>/<kind>/<platform>/<DESIGN_NICKNAME>/<FLOW_VARIANT>`. A design's
`pnr/<Sub>/config.mk` that includes `../config.mk` keeps the design's own
nickname, and so, unless it names a FLOW_VARIANT of its own, the same `base`
directories as the flat run: XSTop's assembly over its five blocks would have
overwritten the flat XSTop's synthesis, and its cluster fetch would have moved
the flat run's directories aside.

Pinned here:

  * every such config either gives itself a nickname of its own (a block,
    `<design>_<Block>`) or sets a FLOW_VARIANT other than `base`;
  * `offload-route.sh` reads the top's variant from its config and refuses a
    top config without one. Its path block is lifted verbatim out of the script
    and executed, as `test_pnr_gate.py` does, so a moved anchor fails loudly.
"""
from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def _design_module():
    """`scripts/design.py`, whose `tracked_paths` is the one list of design files."""
    if "design_manifest" not in sys.modules:
        spec = importlib.util.spec_from_file_location("design_manifest",
                                                      REPO_ROOT / "scripts" / "design.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
    return sys.modules["design_manifest"]


SUB_CONFIGS = sorted(c for c in _design_module().tracked_paths(REPO_ROOT, "pnr/*/config.mk")
                     if re.search(r"^\s*-?include\s+.*\.\./config\.mk", c.read_text(), re.M))
OFFLOAD_SH = REPO_ROOT / "designs" / "xiangshan" / "hw" / "pnr" / "offload-route.sh"
BEGIN = "# --- the block ---"
END = 'OBJ_REL="$WORK_REL/objects/asap7/$NICK/$VARIANT"'


def _var(text: str, name: str) -> str | None:
    """The last `export NAME = value` (any assignment operator) in a config."""
    hits = re.findall(rf"^\s*export\s+{name}\s*[:?]?=\s*(.*?)\s*$", text, re.M)
    return hits[-1] if hits else None


def test_there_are_sub_configs_to_check() -> None:
    assert SUB_CONFIGS, "no designs/*/pnr/*/config.mk includes ../config.mk — the glob is wrong"


@pytest.mark.parametrize("config", SUB_CONFIGS,
                         ids=[c.parent.name for c in SUB_CONFIGS])
def test_sub_config_has_its_own_build_directory(config: Path) -> None:
    text = config.read_text()
    parent = (config.parent.parent / "config.mk").read_text()
    nick, parent_nick = _var(text, "DESIGN_NICKNAME"), _var(parent, "DESIGN_NICKNAME")
    variant = _var(text, "FLOW_VARIANT") or _var(parent, "FLOW_VARIANT") or "base"
    if nick is not None and nick != parent_nick:
        return
    assert variant != "base", (
        f"{config.relative_to(REPO_ROOT)} keeps the nickname {parent_nick} and the "
        "base variant, so its results overwrite the flat run's; set a FLOW_VARIANT")


def _offload_paths(tmp_path: Path, config_text: str) -> subprocess.CompletedProcess:
    src = OFFLOAD_SH.read_text()
    assert BEGIN in src and END in src, "offload-route.sh's path block moved"
    block = src[src.index(BEGIN):src.index(END) + len(END)]
    cfg = tmp_path / "designs" / "xiangshan" / "pnr" / "XSTop" / "config.mk"
    cfg.parent.mkdir(parents=True)
    cfg.write_text(config_text)
    script = ("fail() { echo \"FAIL: $*\"; exit 2; }\n"
              f"REPO_DIR={tmp_path}\nBLOCK=XSTop\n{block}\necho \"$RES_REL\"\n")
    return subprocess.run(["bash", "-c", script], capture_output=True, text=True)


def test_offload_fetches_the_assembly_into_its_variant(tmp_path: Path) -> None:
    top = REPO_ROOT / "designs" / "xiangshan" / "pnr" / "XSTop" / "config.mk"
    r = _offload_paths(tmp_path, top.read_text())
    assert r.returncode == 0, r.stdout + r.stderr
    variant = _var(top.read_text(), "FLOW_VARIANT")
    assert r.stdout.strip() == f"designs/xiangshan/build/pnr/results/asap7/xiangshan/{variant}"


def test_offload_refuses_a_top_without_a_variant(tmp_path: Path) -> None:
    r = _offload_paths(tmp_path, "XS_BLOCKS = Frontend\n")
    assert r.returncode == 2 and "FLOW_VARIANT" in r.stdout, r.stdout + r.stderr

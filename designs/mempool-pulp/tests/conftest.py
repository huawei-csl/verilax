import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "needs_sim: drives a gate netlist the flow writes (synth, pnr); "
                   "not part of the unit stage")

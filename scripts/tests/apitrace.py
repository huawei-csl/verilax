"""Log every attribute read from outside on harness.py, design.py, flow_report.py."""
import atexit, importlib.util, json, os, sys, types
TARGETS = ("scripts/harness.py", "scripts/design.py", "scripts/flow_report.py", "scripts/ndf2manifest.py")
USED = {}
OUT = os.environ["APITRACE_OUT"]

class Traced(types.ModuleType):
    def __getattribute__(self, name):
        d = types.ModuleType.__getattribute__(self, "__dict__")
        origin = d.get("__file__", "")
        f = sys._getframe(1)
        if f.f_globals is not d and not name.startswith("__"):
            for t in TARGETS:
                if origin.endswith(t):
                    caller = f.f_code.co_filename.rsplit("/", 1)[-1]
                    USED.setdefault(t, {}).setdefault(name, set()).add(caller)
        return types.ModuleType.__getattribute__(self, name)

_orig = importlib.util.module_from_spec
def module_from_spec(spec):
    m = _orig(spec)
    if spec.origin and spec.origin.endswith(TARGETS):
        m.__class__ = Traced
    return m
importlib.util.module_from_spec = module_from_spec

@atexit.register
def dump():
    json.dump({t: {n: sorted(c) for n, c in u.items()} for t, u in USED.items()},
              open(OUT, "w"), indent=1, sort_keys=True)

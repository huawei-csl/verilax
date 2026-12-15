"""Log every attribute read from outside on the scripts python-api.md tables."""
import atexit, importlib.util, json, os, sys, types
TARGETS = ("scripts/harness.py", "scripts/design.py", "scripts/flow_report.py", "scripts/ndf2manifest.py",
           "scripts/verdict.py")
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


# ---- source anchors: what the suite looks for INSIDE a script's text ---------
#
# Several tests read a script's source and lift a span out of it by a literal
# or a regex (`rc_word() {` … `exit "${worst}"`), so a rebuilt script must keep
# those anchors as well as its names. Text read from a script is returned as a
# TracedStr, and every `index`/`find`/`split`/`in` on it, and every regex run
# over it, is recorded against the file it came from.
import pathlib
import re as _re

SCRIPT_DIRS = ("/scripts/", "/hdl/scripts/")
ANCHORS = {}


class TracedStr(str):
    origin = ""

    def _log(self, how, needle):
        if isinstance(needle, str) and needle:
            ANCHORS.setdefault(self.origin, {}).setdefault(f"{how}\t{needle}", set()).add(
                sys._getframe(2).f_code.co_filename.rsplit("/", 1)[-1])

    def index(self, sub, *a):
        self._log("literal", sub); return str.index(self, sub, *a)

    def find(self, sub, *a):
        self._log("literal", sub); return str.find(self, sub, *a)

    def split(self, sep=None, *a):
        self._log("literal", sep); return str.split(self, sep, *a)

    def __contains__(self, sub):
        self._log("literal", sub); return str.__contains__(self, sub)


_read_text = pathlib.Path.read_text


def read_text(self, *a, **k):
    text = _read_text(self, *a, **k)
    where = str(self.resolve())
    caller = sys._getframe(1).f_code.co_filename
    if (where.endswith((".sh", ".py")) and any(d in where for d in SCRIPT_DIRS)
            and "/scripts/tests/" in caller):
        out = TracedStr(text)
        out.origin = where.split("/scripts/", 1)[0].rsplit("/", 1)[-1] + "/scripts/" + where.split("/scripts/", 1)[1] if "/hdl/" in where else "scripts/" + where.rsplit("/scripts/", 1)[1]
        return out
    return text


pathlib.Path.read_text = read_text

_compile = _re.compile


class _Pattern:
    def __init__(self, p):
        self._p = p

    def __getattr__(self, name):
        attr = getattr(self._p, name)
        if name in ("search", "match", "findall", "finditer", "fullmatch", "sub"):
            def wrapped(*a, **k):
                for arg in a:
                    if isinstance(arg, TracedStr):
                        arg._log("regex", self._p.pattern)
                return attr(*a, **k)
            return wrapped
        return attr


def compile(pattern, flags=0):
    return _Pattern(_compile(pattern, flags))


_re.compile = compile
for _fn in ("search", "match", "findall", "finditer", "fullmatch"):
    def _make(fn):
        orig = getattr(_re, fn)

        def wrapped(pattern, string, *a, **k):
            if isinstance(string, TracedStr):
                string._log("regex", pattern if isinstance(pattern, str) else pattern.pattern)
            return orig(pattern, string, *a, **k)
        return wrapped
    setattr(_re, _fn, _make(_fn))


@atexit.register
def dump_anchors():
    out = OUT.replace(".json", "") + ".anchors.json"
    json.dump({f: {k: sorted(v) for k, v in a.items()} for f, a in ANCHORS.items()},
              open(out, "w"), indent=1, sort_keys=True)

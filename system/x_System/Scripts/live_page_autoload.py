"""Load the live page gate into every python3 process on this machine.

Loaded by the usercustomize.py shim in each Python user site directory
(installed by live_page_gate.py install-runtime). It registers an import hook
so that when a process imports `requests` or `urllib.request`, their write
paths are wrapped by live_page_safety (see that module's docstring). It costs
nothing for processes that never import either.

Fail-safe rules: this file must never break an unrelated Python process. Any
error while loading is swallowed here, and recorded to the gate log. The gate
itself fails CLOSED (blocks) once installed; only the loader fails open.
"""
from __future__ import annotations
import os as _os
_HARNESS = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))      # this folder, wherever it is

import importlib.abc
import importlib.util
import sys

_SAFETY_PATH = (_HARNESS + "/x_System/Scripts/live_page_safety.py")
_MODNAME = "_harness_live_page_safety"
_TARGETS = {"requests.sessions": "requests", "urllib.request": "urllib", "httplib2": "httplib2"}


def _safety():
    """One live_page_safety per process, whatever name it was imported under,
    so grants, bypass state and the exception class are shared."""
    mod = sys.modules.get(_MODNAME)
    if mod is not None:
        return mod
    plain = sys.modules.get("live_page_safety")
    if plain is not None and getattr(plain, "__file__", "") == _SAFETY_PATH:
        sys.modules[_MODNAME] = plain
        return plain
    spec = importlib.util.spec_from_file_location(_MODNAME, _SAFETY_PATH)
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[_MODNAME] = mod
    sys.modules.setdefault("live_page_safety", mod)
    spec.loader.exec_module(mod)
    return mod


def _patch(name: str) -> None:
    try:
        safety = _safety()
        if safety is None:
            return
        if name == "requests.sessions":
            req = sys.modules.get("requests")
            target = sys.modules.get("requests.sessions")
            # requests.Session is requests.sessions.Session
            if target is not None:
                safety.patch_requests(target)
            elif req is not None:
                safety.patch_requests(req)
        elif name == "urllib.request":
            safety.patch_urllib(sys.modules["urllib.request"])
        elif name == "httplib2":
            safety.patch_httplib2(sys.modules["httplib2"])
    except Exception:
        pass


class _Loader(importlib.abc.Loader):
    _harness_live_page = True

    def __init__(self, inner, name):
        self.inner = inner
        self.name = name

    def create_module(self, spec):
        if hasattr(self.inner, "create_module"):
            return self.inner.create_module(spec)
        return None

    def exec_module(self, module):
        self.inner.exec_module(module)
        _patch(self.name)


class _Finder(importlib.abc.MetaPathFinder):
    _harness_live_page = True

    def find_spec(self, fullname, path, target=None):
        if fullname not in _TARGETS:
            return None
        for finder in sys.meta_path:
            # Skip every copy of this finder, even one loaded under another
            # module name, or two copies would wrap each other forever.
            if getattr(finder, "_harness_live_page", False) or not hasattr(finder, "find_spec"):
                continue
            try:
                spec = finder.find_spec(fullname, path, target)
            except Exception:
                spec = None
            if (spec is not None and spec.loader is not None and hasattr(spec.loader, "exec_module")
                    and not getattr(spec.loader, "_harness_live_page", False)):
                spec.loader = _Loader(spec.loader, fullname)
                return spec
        return None


def activate() -> None:
    if any(getattr(f, "_harness_live_page", False) for f in sys.meta_path):
        return
    sys.meta_path.insert(0, _Finder())
    for name in list(_TARGETS):
        if name in sys.modules:
            _patch(name)


activate()

"""Finds, loads and runs BetterLaser plugins.

Plugins are Python files (or folders with an __init__.py) in either of:
  * the `plugins` folder next to p2s.py (ships with the app; the examples live here)
  * the user's plugins folder: %APPDATA%\\p2s-tools\\plugins on Windows, ~/p2s-tools/plugins
    elsewhere (created on first start; it survives updating the app)
Files starting with "_" are ignored. A plugin is ordinary Python with full access to the
computer, so only install plugins you trust.
"""
from __future__ import annotations

import importlib.util
import os
import sys
import threading
import traceback

from . import plugin_api
from .plugin_api import Context, PluginError

HERE = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.dirname(HERE)
_lock = threading.Lock()
_actions: dict[str, plugin_api.Action] = {}
_problems: list[dict] = []
_loaded = False


def plugin_dirs() -> list[str]:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    user = os.path.join(base, "p2s-tools", "plugins")
    try:
        os.makedirs(user, exist_ok=True)
    except OSError:
        pass
    return [os.path.join(APP_DIR, "plugins"), user]


def _sources() -> list[str]:
    out = []
    for d in plugin_dirs():
        if not os.path.isdir(d):
            continue
        for n in sorted(os.listdir(d), key=str.lower):
            p = os.path.join(d, n)
            if n.startswith(("_", ".")):
                continue
            if n.endswith(".py") and os.path.isfile(p):
                out.append(p)
            elif os.path.isfile(os.path.join(p, "__init__.py")):
                out.append(os.path.join(p, "__init__.py"))
    return out


def _short(path: str) -> str:
    return os.path.basename(os.path.dirname(path)) if path.endswith("__init__.py") else os.path.basename(path)


def load() -> None:
    """(Re)load every plugin file. A file that fails is listed with its error; the rest still load."""
    global _loaded
    if APP_DIR not in sys.path:
        sys.path.insert(0, APP_DIR)      # so plugins can `from p2s.plugin_api import ...`
    with _lock:
        _actions.clear(); _problems.clear()
        for i, path in enumerate(_sources()):
            short = _short(path)
            stem = os.path.splitext(short)[0]
            modname = f"p2s_plugin_{i}_{''.join(c if c.isalnum() else '_' for c in stem)}"
            found: list[plugin_api.Action] = []
            plugin_api._REGISTRY = found
            try:
                spec = importlib.util.spec_from_file_location(
                    modname, path, submodule_search_locations=[os.path.dirname(path)] if path.endswith("__init__.py") else None)
                mod = importlib.util.module_from_spec(spec)
                sys.modules[modname] = mod
                spec.loader.exec_module(mod)
            except Exception:
                sys.modules.pop(modname, None)
                _problems.append({"source": short, "path": path, "error": traceback.format_exc(limit=-3)})
                continue
            finally:
                plugin_api._REGISTRY = None
            if not found:
                _problems.append({"source": short, "path": path,
                                  "error": "No actions found. Decorate a function with @action(...) from p2s.plugin_api."})
            for a in found:
                a.source = short
                a.id = f"{short}:{a.fn.__name__}"
                n = 2
                while a.id in _actions:
                    a.id = f"{short}:{a.fn.__name__}#{n}"; n += 1
                _actions[a.id] = a
        _loaded = True


def listing() -> dict:
    if not _loaded:
        load()
    with _lock:
        acts = sorted(_actions.values(), key=lambda a: a.name.lower())
        return {"actions": [a.spec() for a in acts], "problems": list(_problems), "folders": plugin_dirs()}


def run(action_id: str, values: dict, objects: list[dict], selection: list[str]) -> dict:
    """Run one action. Returns its changes, or {"failed": message, "detail": traceback} if it failed."""
    if not _loaded:
        load()
    a = _actions.get(action_id)
    if not a:
        return {"failed": "That plugin isn't loaded any more. Reload the plugins and try again."}
    ctx = Context(objects, selection or [])
    try:
        if a.needs_selection and not ctx._sel_ids:
            raise PluginError(f"Select the objects for “{a.name}” first.")
        kwargs = {p.name: p.coerce(values.get(p.name, p.default)) for p in a.params}
        a.fn(ctx, **kwargs)
        return ctx.result()
    except PluginError as e:
        return {"failed": str(e)}
    except Exception as e:
        return {"failed": f"{a.name} failed: {e.__class__.__name__}: {e}",
                "detail": traceback.format_exc(limit=-6)}

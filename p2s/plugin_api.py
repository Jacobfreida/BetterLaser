"""The API for BetterLaser plugins.

A plugin is a Python file in a plugins folder (see p2s/plugins.py for where those are). It
registers one or more *actions* with the @action decorator. Each action shows up under the
Plugins button; BetterLaser builds a form from its parameters, runs the function when you
press Run, and adds the results to the design as one undoable step.

    from p2s.plugin_api import action, Number, Choice

    @action("Grid of circles", "Cut a grid of circles.",
            params=[Number("rows", "Rows", 3, min=1, max=50, step=1),
                    Number("size", "Diameter", 20, unit="mm", min=1)])
    def grid(ctx, rows, size):
        for r in range(int(rows)):
            ctx.add_ellipse(10, 10 + r * (size + 5), size, size, op="cut")

Everything is in millimetres, x to the right and y down from the bed's back-left corner
(the same as the rulers on the bed). See plugins/README.md for the full guide.
"""
from __future__ import annotations

import copy
import inspect
import math
import uuid

# Filled by the loader while a plugin file is being imported.
_REGISTRY: list["Action"] | None = None

BED_W, BED_H = 600.0, 305.0
OP_MODES = ("score", "cut", "fill", "image", "off")


class PluginError(Exception):
    """Raise this from an action to show the user a plain message (no traceback)."""


# ---------------------------------------------------------------- parameters
class Param:
    kind = "text"

    def __init__(self, name: str, label: str | None = None, default=None, help: str = ""):
        if not name.isidentifier():
            raise ValueError(f"parameter name {name!r} must be a valid Python name")
        self.name, self.label, self.default, self.help = name, label or name, default, help

    def spec(self) -> dict:
        return {"name": self.name, "label": self.label, "kind": self.kind, "default": self.default,
                "help": self.help}

    def coerce(self, v):
        return v


class Number(Param):
    kind = "number"

    def __init__(self, name, label=None, default=0, *, min=None, max=None, step=None, unit="", help=""):
        super().__init__(name, label, default, help)
        self.min, self.max, self.step, self.unit = min, max, step, unit

    def spec(self):
        return {**super().spec(), "min": self.min, "max": self.max, "step": self.step, "unit": self.unit}

    def coerce(self, v):
        try:
            v = float(v)
        except (TypeError, ValueError):
            raise PluginError(f"{self.label}: enter a number")
        if not math.isfinite(v):
            raise PluginError(f"{self.label}: enter a number")
        if self.min is not None and v < self.min:
            raise PluginError(f"{self.label}: must be at least {self.min:g}")
        if self.max is not None and v > self.max:
            raise PluginError(f"{self.label}: must be at most {self.max:g}")
        whole = self.step is not None and float(self.step).is_integer() and float(self.default or 0).is_integer()
        return int(round(v)) if whole else v


class Text(Param):
    kind = "text"

    def __init__(self, name, label=None, default="", *, multiline=False, help=""):
        super().__init__(name, label, default, help)
        self.multiline = multiline

    def spec(self):
        return {**super().spec(), "multiline": self.multiline}

    def coerce(self, v):
        return "" if v is None else str(v)


class Choice(Param):
    kind = "choice"

    def __init__(self, name, label=None, options=(), default=None, help=""):
        opts = [o if isinstance(o, (list, tuple)) else (o, str(o)) for o in options]
        if not opts:
            raise ValueError("Choice needs at least one option")
        super().__init__(name, label, opts[0][0] if default is None else default, help)
        self.options = [(v, str(lbl)) for v, lbl in opts]

    def spec(self):
        return {**super().spec(), "options": [[v, lbl] for v, lbl in self.options]}

    def coerce(self, v):
        for val, _ in self.options:
            if v == val or str(v) == str(val):
                return val
        raise PluginError(f"{self.label}: pick one of the options")


class Toggle(Param):
    kind = "toggle"

    def __init__(self, name, label=None, default=False, help=""):
        super().__init__(name, label, bool(default), help)

    def coerce(self, v):
        return v in (True, 1, "1", "true", "on", "yes")


class Font(Param):
    """An installed font, picked from a list. The action receives its family name."""
    kind = "font"

    def __init__(self, name, label=None, default="Arial", help=""):
        super().__init__(name, label, default, help)

    def coerce(self, v):
        return str(v or self.default)


class OpMode(Choice):
    """Score / Cut / Fill / Off, as the laser operation for what the action makes."""

    def __init__(self, name="op", label="Laser operation", default="score", help=""):
        super().__init__(name, label, [("score", "Score"), ("cut", "Cut"), ("fill", "Fill"),
                                       ("off", "Off (don't burn)")], default, help)


# ---------------------------------------------------------------- actions
class Action:
    def __init__(self, fn, name, description, params, needs_selection):
        self.fn, self.name, self.description = fn, name, description
        self.params = list(params or [])
        self.needs_selection = needs_selection
        self.id = ""          # set by the loader: "<file>:<function>"
        self.source = ""
        names = [p.name for p in self.params]
        if len(set(names)) != len(names):
            raise ValueError(f"{name}: two parameters share a name")
        sig = inspect.signature(fn)
        takes_all = any(p.kind == p.VAR_KEYWORD for p in sig.parameters.values())
        missing = [n for n in names if n not in sig.parameters and not takes_all]
        if missing:
            raise ValueError(f"{name}: function {fn.__name__} has no argument for {', '.join(missing)}")

    def spec(self) -> dict:
        return {"id": self.id, "name": self.name, "description": self.description,
                "needs_selection": self.needs_selection, "params": [p.spec() for p in self.params],
                "source": self.source}


def action(name: str, description: str = "", *, params=(), needs_selection: bool = False):
    """Register the decorated function as a plugin action.

    The function is called as fn(ctx, **values), one keyword argument per parameter.
    needs_selection: the action works on the selected objects (Run is refused without any).
    """
    def deco(fn):
        a = Action(fn, name, description, params, needs_selection)
        if _REGISTRY is not None:
            _REGISTRY.append(a)
        fn.plugin_action = a
        return fn
    return deco


# ---------------------------------------------------------------- what an action works with
def _op(op) -> dict:
    if op is None:
        return {"mode": "score"}
    if isinstance(op, str):
        op = {"mode": op}
    op = dict(op)
    if op.get("mode", "score") not in OP_MODES:
        raise PluginError(f"unknown laser operation {op.get('mode')!r}; use one of {', '.join(OP_MODES)}")
    op.setdefault("mode", "score")
    return op


class Context:
    """Passed to every action as its first argument."""

    def __init__(self, objects: list[dict], selection: list[str]):
        self.bed = (BED_W, BED_H)
        self._objects = objects
        self._by_id = {o.get("id"): o for o in objects}
        self._sel_ids = [i for i in selection if i in self._by_id]
        self._add, self._update, self._remove = [], {}, []
        self._select = None
        self._messages = []

    # -- reading the design
    @property
    def objects(self) -> list[dict]:
        """Copies of every object in the design (change them and pass to update())."""
        return [copy.deepcopy(o) for o in self._objects]

    @property
    def selection(self) -> list[dict]:
        """Copies of the selected objects, in the order they were picked."""
        return [copy.deepcopy(self._by_id[i]) for i in self._sel_ids]

    def outline(self, o: dict) -> list[list[tuple[float, float]]]:
        """An object's outline as polylines in bed mm (with its size and rotation applied).

        Works for rectangles, ellipses, shapes, text and imported paths; pictures have none ([]).
        """
        from . import design
        try:
            return design.place(*design.local_geometry(o), o)
        except Exception:
            return []

    def bounds(self, objs) -> tuple[float, float, float, float] | None:
        """(x0, y0, x1, y1) in bed mm around the outlines of the objects (or polylines)."""
        pts = []
        for o in objs:
            if isinstance(o, dict):
                if o.get("type") == "image":
                    x, y, w, h = (float(o[k]) for k in ("x", "y", "w", "h"))
                    pts += [(x, y), (x + w, y + h)]
                else:
                    pts += [p for q in self.outline(o) for p in q]
            else:
                pts += list(o)
        if not pts:
            return None
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return min(xs), min(ys), max(xs), max(ys)

    def font(self, family: str, bold: bool = False, italic: bool = False) -> str:
        """The font id BetterLaser uses for an installed font family ('Arial', 'Forte', ...)."""
        from . import fonts
        f = fonts.match_font(family, "700" if bold else "400", "italic" if italic else "normal")
        if not f:
            raise PluginError(f"The font {family!r} isn't installed on this computer")
        return f["id"]

    def fonts(self) -> list[str]:
        """Family names of the installed fonts."""
        from . import fonts
        return sorted({f["family"] for f in fonts.list_fonts()}, key=str.lower)

    # -- changing the design
    def add(self, obj: dict) -> dict:
        """Add an object in BetterLaser's own format (see p2s/design.py). Returns it."""
        o = copy.deepcopy(obj)
        o.setdefault("id", uuid.uuid4().hex[:8])
        o.setdefault("rot", 0)
        o["op"] = _op(o.get("op"))
        self._add.append(o)
        return o

    def add_rect(self, x, y, w, h, *, op="score", corner_radius=0.0, rot=0.0, name=None) -> dict:
        o = {"type": "rect", "x": x, "y": y, "w": w, "h": h, "rot": rot, "op": op}
        if corner_radius:
            o["corners"] = {"style": "round", "r": [corner_radius] * 4}
        if name:
            o["name"] = name
        return self.add(o)

    def add_ellipse(self, x, y, w, h, *, op="score", rot=0.0, name=None) -> dict:
        o = {"type": "ellipse", "x": x, "y": y, "w": w, "h": h, "rot": rot, "op": op}
        if name:
            o["name"] = name
        return self.add(o)

    def add_circle(self, cx, cy, d, *, op="score", name=None) -> dict:
        """A circle of diameter d centred on (cx, cy)."""
        return self.add_ellipse(cx - d / 2, cy - d / 2, d, d, op=op, name=name)

    def add_path(self, paths, *, op="score", name=None, closed=False) -> dict:
        """Lines through points in bed mm: a list of polylines [[(x, y), ...], ...].

        One polyline on its own ([(x, y), ...]) is fine too. closed=True joins each back to its start.
        """
        paths = [list(p) for p in paths]
        if paths and paths[0] and isinstance(paths[0][0], (int, float)):
            paths = [paths]
        paths = [[(float(x), float(y)) for x, y in p] for p in paths if len(p) >= 2]
        if not paths:
            raise PluginError("add_path needs at least one line with two points")
        if closed:
            paths = [p + [p[0]] if p[0] != p[-1] else p for p in paths]
        xs = [x for p in paths for x, _ in p]; ys = [y for p in paths for _, y in p]
        x0, y0 = min(xs), min(ys)
        w, h = max(max(xs) - x0, 0.01), max(max(ys) - y0, 0.01)
        o = {"type": "path", "x": round(x0, 4), "y": round(y0, 4), "w": round(w, 4), "h": round(h, 4),
             "nat_w": w, "nat_h": h, "op": op, "name": name or "Plugin shape",
             "paths": [[[round(x - x0, 4), round(y - y0, 4)] for x, y in p] for p in paths]}
        return self.add(o)

    def measure_text(self, content, *, size=10.0, font="Arial", bold=False, italic=False,
                     box_width=None) -> tuple[float, float]:
        """(width, height) in mm of the text's outline, without adding it."""
        from . import design
        fid = font if "|" in str(font) else self.font(font, bold, italic)
        t = {"content": str(content), "font": fid, "size": float(size)}
        if box_width:
            t["box_width"] = float(box_width)
        _, w, h = design.text_geometry(t)
        return w, h

    def add_text(self, content, x, y, *, size=10.0, font="Arial", align="left", op="score",
                 bold=False, italic=False, box_width=None, anchor="top-left") -> dict:
        """Text placed at (x, y). size is the font's em height in mm (capitals are about 0.7 of it).

        font: a family name ('Arial') or a font id from font(). box_width wraps the lines to
        that width in mm. anchor: what (x, y) is: "top-left" or "center" of the text's outline.
        The returned object has its real w and h, so you can line other things up with it.
        """
        from . import design
        fid = font if "|" in str(font) else self.font(font, bold, italic)
        t = {"content": str(content), "font": fid, "size": float(size), "align": align}
        if box_width:
            t["box_width"] = float(box_width)
        _, w, h = design.text_geometry(t)
        if anchor == "center":
            x, y = x - w / 2, y - h / 2
        elif anchor != "top-left":
            raise PluginError('add_text anchor must be "top-left" or "center"')
        return self.add({"type": "text", "x": round(x, 4), "y": round(y, 4), "w": round(w, 4), "h": round(h, 4),
                         "nat_w": w, "nat_h": h, "text": t, "op": op})

    def update(self, obj: dict) -> None:
        """Change an existing object: pass a copy (from objects/selection) with your changes.

        Only the keys you pass are changed, so {"id": o["id"], "rot": 45} is enough.
        """
        oid = obj.get("id")
        if oid not in self._by_id:
            raise PluginError(f"no object with id {oid!r} in the design")
        u = copy.deepcopy(obj)
        if "op" in u:
            u["op"] = _op(u["op"])
        self._update.setdefault(oid, {}).update(u)

    def remove(self, obj) -> None:
        """Delete an object (the object or its id)."""
        oid = obj.get("id") if isinstance(obj, dict) else obj
        if oid in self._by_id and oid not in self._remove:
            self._remove.append(oid)

    def select(self, objs) -> None:
        """Choose what is selected afterwards (objects or ids). By default, what you added."""
        self._select = [o.get("id") if isinstance(o, dict) else o for o in objs]

    def message(self, text: str) -> None:
        """Show a short note to the user when the action finishes."""
        self._messages.append(str(text))

    def result(self) -> dict:
        return {"add": self._add, "update": list(self._update.values()), "remove": self._remove,
                "select": self._select if self._select is not None else [o["id"] for o in self._add],
                "messages": self._messages}

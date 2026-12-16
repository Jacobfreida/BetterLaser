"""Plugins: loading (good, broken and empty files), parameters, running and the results."""
import os, sys, tempfile
HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))

tmp = tempfile.mkdtemp()
os.environ["APPDATA"] = tmp                  # the user's plugins folder goes here
user = os.path.join(tmp, "p2s-tools", "plugins")
os.makedirs(user)
open(os.path.join(user, "mine.py"), "w").write('''
from p2s.plugin_api import action, Number, Choice, Toggle, Text, PluginError

@action("Spin", "Rotate the selection.", needs_selection=True,
        params=[Number("angle", "Angle", 15, min=-360, max=360)])
def spin(ctx, angle):
    for o in ctx.selection:
        ctx.update({"id": o["id"], "rot": (o.get("rot", 0) + angle) % 360})

@action("Zigzag", params=[Number("n", "Teeth", 4, min=1, step=1), Toggle("close", "Close", False),
                          Choice("mode", "Mode", ["score", "cut"]), Text("label", "Label", "z")])
def zigzag(ctx, n, close, mode, label):
    assert isinstance(n, int) and isinstance(close, bool)
    pts = [(10 + i * 5, 10 + (i % 2) * 5) for i in range(2 * n + 1)]
    ctx.add_path(pts, op={"mode": mode, "power": 42}, closed=close, name=label)

@action("Refuse")
def refuse(ctx):
    raise PluginError("not today")

@action("Delete all")
def delete_all(ctx):
    for o in ctx.objects:
        ctx.remove(o)
    ctx.message("gone")
''')
open(os.path.join(user, "broken.py"), "w").write("def broken(:\n")
open(os.path.join(user, "empty.py"), "w").write("x = 1\n")
open(os.path.join(user, "_helper.py"), "w").write("raise SystemExit('should be ignored')\n")

from p2s import plugins
L = plugins.listing()
ids = {a["id"] for a in L["actions"]}
assert {"mine.py:spin", "mine.py:zigzag", "mine.py:refuse", "mine.py:delete_all"} <= ids
assert {"grid_of_shapes.py:grid", "frame_selection.py:frame", "name_tags.py:name_tags"} <= ids
bad = {p["source"]: p["error"] for p in L["problems"]}
assert "SyntaxError" in bad["broken.py"] and "No actions" in bad["empty.py"] and "_helper.py" not in bad
zz = next(a for a in L["actions"] if a["id"] == "mine.py:zigzag")
assert [p["kind"] for p in zz["params"]] == ["number", "toggle", "choice", "text"]

objs = [{"id": "a", "type": "rect", "x": 10, "y": 20, "w": 30, "h": 10, "rot": 350},
        {"id": "b", "type": "ellipse", "x": 100, "y": 100, "w": 20, "h": 20, "rot": 0}]

# selection-only action: refused without a selection, updates only what's selected
assert "Select" in plugins.run("mine.py:spin", {}, objs, [])["failed"]
r = plugins.run("mine.py:spin", {"angle": "20"}, objs, ["a"])
assert r["update"] == [{"id": "a", "rot": 10.0}] and not r["add"] and objs[0]["rot"] == 350

# values are coerced; paths are placed by their bounding box, closed on request
r = plugins.run("mine.py:zigzag", {"n": "3", "close": "true", "mode": "cut"}, objs, [])
p = r["add"][0]
assert p["type"] == "path" and (p["x"], p["y"], p["w"], p["h"]) == (10, 10, 30, 5)
assert p["paths"][0][0] == p["paths"][0][-1] and p["op"] == {"mode": "cut", "power": 42}
assert r["select"] == [p["id"]]

# bad values and PluginError give a plain message; other exceptions give a traceback
assert "at least 1" in plugins.run("mine.py:zigzag", {"n": 0}, objs, [])["failed"]
assert "pick one" in plugins.run("mine.py:zigzag", {"mode": "laser"}, objs, [])["failed"]
assert plugins.run("mine.py:refuse", {}, objs, []) == {"failed": "not today"}
open(os.path.join(user, "mine.py"), "a").write('''
@action("Crash")
def crash(ctx):
    return 1 / 0
''')
plugins.load()
r = plugins.run("mine.py:crash", {}, objs, [])
assert "ZeroDivisionError" in r["failed"] and "mine.py" in r["detail"]
r = plugins.run("mine.py:delete_all", {}, objs, [])
assert sorted(r["remove"]) == ["a", "b"] and r["messages"] == ["gone"]

# the examples
r = plugins.run("grid_of_shapes.py:grid", {"rows": 2, "cols": 3, "shape": "rounded", "op": "cut"}, [], [])
assert len(r["add"]) == 6 and all(o["type"] == "rect" and o["corners"]["style"] == "round" for o in r["add"])
r = plugins.run("frame_selection.py:frame", {"margin": 5, "radius": 0}, objs, ["a", "b"])
f = r["add"][0]
ctx = plugins.Context(objs, [])
x0, y0, x1, y1 = ctx.bounds(objs)
assert abs(f["x"] - (x0 - 5)) < 1e-6 and abs(f["w"] - (x1 - x0 + 10)) < 1e-6
from p2s import fonts
fam = next((f["family"] for f in fonts.list_fonts() if f["family"] == "DejaVu Sans"),
           fonts.list_fonts()[0]["family"] if fonts.list_fonts() else None)
if fam:
    r = plugins.run("name_tags.py:name_tags", {"names": "Ava\nA very long name indeed", "font": fam,
                                               "width": 60, "height": 20}, [], [])
    texts = [o for o in r["add"] if o["type"] == "text"]
    tags = [o for o in r["add"] if o["type"] == "rect"]
    assert len(texts) == 2 and len(tags) == 2
    for t, tag in zip(texts, tags):        # every name stays inside its tag
        assert tag["x"] < t["x"] and t["x"] + t["w"] < tag["x"] + tag["w"]
        assert tag["y"] < t["y"] and t["y"] + t["h"] < tag["y"] + tag["h"]
# topographic lines: everything stays inside the shape, same seed gives the same map
import math
ell = {"id": "e", "type": "ellipse", "x": 10, "y": 10, "w": 120, "h": 80, "rot": 30}
for terrain in ("hills", "island", "ridges"):
    r1 = plugins.run("topo_lines.py:topo_lines", {"seed": 9, "terrain": terrain, "lines": 8}, [ell], ["e"])
    r2 = plugins.run("topo_lines.py:topo_lines", {"seed": 9, "terrain": terrain, "lines": 8}, [ell], ["e"])
    t = r1["add"][0]
    assert t["type"] == "path" and t["paths"] and t["paths"] == r2["add"][0]["paths"]
    cx, cy, a = 70, 50, math.radians(-30)
    for q in t["paths"]:
        for x, y in q:
            dx, dy = t["x"] + x - cx, t["y"] + y - cy
            u, v = dx * math.cos(a) - dy * math.sin(a), dx * math.sin(a) + dy * math.cos(a)
            assert (u / 60) ** 2 + (v / 40) ** 2 <= 1.01, (terrain, u, v)
assert "Select" in plugins.run("topo_lines.py:topo_lines", {}, [ell], [])["failed"]
line = {"id": "l", "type": "path", "x": 0, "y": 0, "w": 10, "h": 0.01, "nat_w": 10, "nat_h": 0.01, "rot": 0, "paths": [[[0, 0], [10, 0]]]}
r = plugins.run("topo_lines.py:topo_lines", {}, [line], ["l"])
assert not r["add"] and "closed shape" in r["messages"][0]
# text in a shape: fills the shape, stays inside it, both modes, multi-line
hexpts = [[30 + 30 * math.cos(math.pi / 6 + k * math.pi / 3), 26 + 30 * math.sin(math.pi / 6 + k * math.pi / 3)] for k in range(7)]
hexa = {"id": "h", "type": "path", "x": 0, "y": 0, "w": 60, "h": 60, "nat_w": 60, "nat_h": 60, "rot": 0, "paths": [hexpts]}
ctx = plugins.Context([hexa], [])
poly = ctx.outline(hexa)[0]
def _inside(x, y):
    c = False
    for (ax, ay), (bx, by) in zip(poly, poly[1:]):
        if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay): c = not c
    return c
if fam:
    for vals in ({"text": "O"}, {"text": "JFD"}, {"text": "A\nB", "smooth": 0}, {"text": "JFD", "mode": "fit"}):
        r = plugins.run("text_in_shape.py:text_in_shape", {**vals, "font": fam, "bold": False, "margin": 3}, [hexa], ["h"])
        assert "failed" not in r, r
        t = r["add"][0]
        pts = [(t["x"] + x, t["y"] + y) for q in t["paths"] for x, y in q]
        assert all(math.isfinite(x) and math.isfinite(y) and _inside(x, y) for x, y in pts), vals
        ys = [y for _, y in pts]
        if vals["text"] == "O":                # an O warped into the hexagon reaches its top and bottom points
            py = [y for _, y in poly]
            assert min(ys) < min(py) + 3 + 3 and max(ys) > max(py) - 3 - 3, (min(ys), max(ys), min(py), max(py))
    assert "Type the text" in plugins.run("text_in_shape.py:text_in_shape", {"text": "  ", "font": fam}, [hexa], ["h"])["failed"]
print("plugins ok")

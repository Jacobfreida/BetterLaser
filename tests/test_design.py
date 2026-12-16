"""Geometry checks for the app's design model: fill, rotation, text sizing, image power."""
import base64, glob, math, os, sys
HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))
from p2s import design, gcode, bgc, fonts
from p2s.raster import fill_rows

def close(a, b, tol=1e-6): return abs(a - b) <= tol

# 1. fill: a 10 x 10 square at 10 lines/mm covers exactly 10 mm per line, 100 lines
sq = [[(0, 0), (10, 0), (10, 10), (0, 10), (0, 0)]]
rows = fill_rows(sq, 0.1)
assert len(rows) == 100 and all(close(b - a, 10) for _, segs in rows for a, b in segs)

# 2. nonzero rule: two overlapping squares fill as their union (no hole in the overlap)
two = sq + [[(5, 0), (15, 0), (15, 10), (5, 10), (5, 0)]]
assert all(len(segs) == 1 and close(segs[0][1] - segs[0][0], 15) for _, segs in fill_rows(two, 0.5))
# ...and a reversed inner contour (a letter "O") does leave a hole
ring = sq + [[(3, 3), (3, 7), (7, 7), (7, 3), (3, 3)]]
mid = [segs for y, segs in fill_rows(ring, 0.5) if 3 < y < 7]
assert mid and all(len(s) == 2 for s in mid)

# 3. rotation about the centre: a 40 x 10 rect rotated 90 degrees spans 10 x 40
o = {"type": "rect", "x": 100, "y": 100, "w": 40, "h": 10, "rot": 90}
pts = [p for path in design.place(*design.local_geometry(o), o) for p in path]
xs, ys = [p[0] for p in pts], [p[1] for p in pts]
assert close(max(xs) - min(xs), 10, 1e-6) and close(max(ys) - min(ys), 40, 1e-6)
assert close((max(xs) + min(xs)) / 2, 120) and close((max(ys) + min(ys)) / 2, 105)

# 4. text fills its box exactly (outline bbox == object box)
font = next(iter(glob.glob("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf") + [f["id"] for f in fonts.list_fonts()]))
if "|" not in font:
    font += "|0"
o = {"type": "text", "x": 20, "y": 30, "w": 70, "h": 15, "rot": 0, "text": {"content": "Hello", "font": font, "size": 20}}
pts = [p for path in design.place(*design.local_geometry(o), o) for p in path]
assert close(min(p[0] for p in pts), 20, 1e-6) and close(max(p[0] for p in pts), 90, 1e-6)
assert close(min(p[1] for p in pts), 30, 1e-6) and close(max(p[1] for p in pts), 45, 1e-6)

# 5. image power: black -> max, white -> nothing, grey -> between min and max
px = bytes([0, 128, 255, 0])
d = {"focal": 15.5, "objects": [{"id": "i", "type": "image", "x": 10, "y": 10, "w": 4, "h": 1,
     "image": {"cols": 4, "rows": 1, "data": base64.b64encode(px).decode()},
     "op": {"mode": "image", "power": 50, "min_power": 10, "speed": 100, "density": 10, "image_mode": "grayscale"}}]}
job = design.build_job(d)
(_, runs), = job.elements[0].rows
assert [s for _, _, s in runs] == [500, round(100 + 400 * 127 / 255), 500], runs
assert close(runs[0][0], 10) and close(runs[-1][1], 14)

# 6. a full mixed job encodes to BGC and back, cuts come last, one focus move
d = {"focal": 12.0, "objects": [
    {"id": "c", "type": "ellipse", "x": 50, "y": 50, "w": 30, "h": 30, "op": {"mode": "cut", "power": 80, "speed": 15}},
    {"id": "f", "type": "rect", "x": 10, "y": 10, "w": 20, "h": 5, "op": {"mode": "fill", "power": 20, "speed": 200, "density": 50}}]}
g = gcode.generate(design.build_job(d))
assert bgc.decode(bgc.encode(g)) == bgc.normalize(g)
lines = g.splitlines()
assert lines.index("M2519S4T0") < lines.index("M2519S3T0")
assert [l for l in lines if l.startswith("G0Z")] == ["G0Z12"]
assert lines[-15:].count("# END") == 1

# 7. text wrapped round a circle sits outside it, centred over the top; inside text along the bottom
circ = {"id": "c", "type": "ellipse", "x": 100, "y": 100, "w": 100, "h": 100, "op": {"mode": "off"}}
top = design.wrap_text_paths({"content": "HELLO", "font": font, "size": 10, "wrap": {"target": "c", "side": "outside", "gap": 2}}, circ)
pts = [p for q in top for p in q]
r = [math.dist(p, (150, 150)) for p in pts]
assert min(r) >= 50 + 2 - 0.3 and max(r) <= 50 + 2 + 10.5, (min(r), max(r))
assert abs((min(p[0] for p in pts) + max(p[0] for p in pts)) / 2 - 150) < 1.5 and max(p[1] for p in pts) < 110
bot = design.wrap_text_paths({"content": "HELLO", "font": font, "size": 10, "wrap": {"target": "c", "side": "inside", "gap": 2}}, circ)
pts = [p for q in bot for p in q]
assert max(math.dist(p, (150, 150)) for p in pts) <= 50 - 2 + 0.3 and min(p[1] for p in pts) > 180
d = {"focal": 10, "objects": [circ, {"id": "t", "type": "text", "x": 0, "y": 0, "w": 1, "h": 1,
     "text": {"content": "HELLO", "font": font, "size": 10, "wrap": {"target": "c"}}, "op": {"mode": "score", "power": 10, "speed": 100}}]}
assert len(design.build_job(d).elements[0].paths) == len(top)

# 8. a line is an open path: scored end to end, never closed
line = {"id": "l", "type": "path", "shape": {"kind": "line"}, "x": 10, "y": 10, "w": 50, "h": 0.01, "nat_w": 50, "nat_h": 0.01,
        "paths": [[[0, 0], [50, 0.01]]], "op": {"mode": "score", "power": 10, "speed": 100}}
g = gcode.generate(design.build_job({"focal": 10, "objects": [line]})).splitlines()
assert [l for l in g if l.startswith(("G0X", "G1X"))] == ["G0X10Y10", "G0X10Y10", "G1X60Y10.01S100F6000"], g
# 9. job order: pictures, fills, scores, then cuts; inner (smaller) cuts before the outline
px1 = base64.b64encode(bytes([0, 0])).decode()
mixed = {"focal": 10, "objects": [
    {"id": "outline", "type": "rect", "x": 10, "y": 10, "w": 100, "h": 80, "op": {"mode": "cut", "power": 80, "speed": 15}},
    {"id": "label", "type": "rect", "x": 20, "y": 20, "w": 30, "h": 10, "op": {"mode": "score", "power": 10, "speed": 100}},
    {"id": "hole", "type": "ellipse", "x": 70, "y": 40, "w": 10, "h": 10, "op": {"mode": "cut", "power": 80, "speed": 15}},
    {"id": "logo", "type": "image", "x": 20, "y": 50, "w": 2, "h": 1, "image": {"cols": 2, "rows": 1, "data": px1},
     "op": {"mode": "image", "power": 30, "speed": 200, "density": 100}},
    {"id": "band", "type": "rect", "x": 20, "y": 35, "w": 30, "h": 5, "op": {"mode": "fill", "power": 20, "speed": 200}}]}
assert [e.id for e in design.build_job(mixed).elements] == ["logo", "band", "label", "hole", "outline"]
g = gcode.generate(design.build_job(mixed)).splitlines()
kinds = [l for l in g if l.startswith("M2519")]
assert kinds == ["M2519S2T0", "M2519S4T0", "M2519S1T0", "M2519S3T0", "M2519S3T0"], kinds
# 10. text box: lines wrap to the box width at the chosen size; height follows the lines
long = {"content": "The quick brown fox jumps over the lazy dog again and again", "font": font, "size": 8}
_, w1, h1 = design.text_geometry(long)
pb, w2, h2 = design.text_geometry({**long, "box_width": 60})
assert w1 > 60 and close(w2, 60) and h2 > 3 * h1 and max(x for q in pb for x, _ in q) <= 60 + 1e-6
pc, _, _ = design.text_geometry({**long, "box_width": 60, "align": "center"})
assert min(x for q in pc for x, _ in q) > 0.5        # centred lines move in from the left edge
_, _, h3 = design.text_geometry({**long, "box_width": 60, "size": 4})
assert h3 < h2 / 2                                    # smaller letters, fewer and shorter lines
# 11. rectangle corners: fillets are true arcs, chamfers are straight cuts, oversize corners shrink to fit
sq = design.rect_outline(10, 10, {"style": "round", "r": [5, 5, 5, 5]})
assert max(abs(math.dist(q, (5, 5)) - 5) for q in sq) < 1e-9          # r = half the side: a circle
ch = design.rect_outline(20, 10, {"style": "chamfer", "r": [2, 0, 3, 0]})
assert (20, 0) in ch and (0, 10) in ch and len(ch) == 7
big = design.rect_outline(20, 10, {"style": "round", "r": [20, 20, 0, 0]})   # 20 + 20 on a 20 mm side
assert min(y for _, y in big) >= -1e-9 and max(x for x, _ in big) <= 20 + 1e-9
assert design.rect_outline(5, 5, {"style": "round", "r": [0, 0, 0, 0]}) == design.rect_outline(5, 5)
job = design.build_job({"objects": [{"id": "r", "type": "rect", "x": 10, "y": 10, "w": 30, "h": 20,
                                      "corners": {"style": "round", "r": [4, 4, 4, 4]},
                                      "op": {"mode": "cut", "power": 50, "speed": 10}}]})
pts = [p for path in job.elements[0].paths for p in path]
assert not any(close(x, 10) and close(y, 10) for x, y in pts)          # the sharp corner is gone
assert any(close(x, 10) and close(y, 14) for x, y in pts)              # the fillet meets the edge 4 mm down
# 12. resume a stopped job: skip what came before, the picture's lines above y, keep what follows
def pic(i, x, y):
    return {"id": i, "type": "image", "x": x, "y": y, "w": 10, "h": 10,
            "image": {"cols": 10, "rows": 10, "data": base64.b64encode(bytes(100)).decode()},
            "op": {"mode": "image", "power": 30, "speed": 100, "density": 10}}
two = {"objects": [pic("a", 0, 0), pic("b", 0, 20),
                   {"id": "c", "type": "rect", "x": 0, "y": 0, "w": 30, "h": 30, "op": {"mode": "cut", "power": 50, "speed": 10}}]}
full = design.build_job(two)
assert [e.id for e in full.elements] == ["a", "b", "c"] and len(full.elements[1].rows) == 10
res = design.build_job({**two, "resume": {"id": "b", "y": 25}})
assert [e.id for e in res.elements] == ["b", "c"]                        # picture a was finished
assert [round(y, 2) for y, _ in res.elements[0].rows] == [25.5, 26.5, 27.5, 28.5, 29.5]
assert res.elements[1].paths == full.elements[2].paths                    # the cut still runs in full
for bad in ({"id": "c", "y": 5}, {"id": "zz", "y": 5}, {"id": "b", "y": 40}):
    try:
        design.build_job({**two, "resume": bad}); raise AssertionError(bad)
    except design.DesignError:
        pass
print("design checks passed: fill, nonzero holes/overlaps, rotation, text box, image power, job order, "
      "text wrapped round shapes, lines, text boxes, rectangle corners, resume")

# mirroring: flip_x mirrors within the box before rotation, so a mirrored object rotated by -a
# is the exact mirror image of the original rotated by a
import math as _m
src = {"type": "rect", "x": 50, "y": 40, "w": 40, "h": 20, "rot": 30, "corners": {"style": "round", "r": [8, 0, 0, 0]}}
mir = {**src, "rot": 330, "flip_x": True}
A = sorted((round(2 * 70 - x, 3), round(y, 3)) for q in design.place(*design.local_geometry(src), src) for x, y in q)
B = sorted((round(x, 3), round(y, 3)) for q in design.place(*design.local_geometry(mir), mir) for x, y in q)
assert max(abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in zip(A, B)) < 1e-6
both = {**src, "rot": 0, "flip_x": True, "flip_y": True}
plain = {**src, "rot": 180}
P = sorted((round(x, 6), round(y, 6)) for q in design.place(*design.local_geometry(both), both) for x, y in q)
Q = sorted((round(x, 6), round(y, 6)) for q in design.place(*design.local_geometry(plain), plain) for x, y in q)
assert P == Q                     # mirrored both ways = turned half way round
print("mirror ok")

# rotary outline speed limit: Score/Cut slowed to the limit, fills and slower lines untouched,
# no limit on the flat bed
def _job(rot):
    d = {"objects": [
        {"id": "s", "type": "rect", "x": 10, "y": 100, "w": 30, "h": 20, "rot": 0, "op": {"mode": "score", "power": 15, "speed": 150}},
        {"id": "c", "type": "rect", "x": 50, "y": 100, "w": 30, "h": 20, "rot": 0, "op": {"mode": "cut", "power": 80, "speed": 15}},
        {"id": "f", "type": "rect", "x": 90, "y": 100, "w": 30, "h": 20, "rot": 0, "op": {"mode": "fill", "power": 30, "speed": 300}}]}
    if rot is not None:
        d["rotary"] = rot
    return {e.id: e.speed for e in design.build_job(d).elements}
assert _job({"type": "roller", "axis_y": 110, "max_speed": 50}) == {"s": 50, "c": 15, "f": 300}
assert _job({"type": "roller", "axis_y": 110, "max_speed": None}) == {"s": 150, "c": 15, "f": 300}
assert _job({"type": "roller", "axis_y": 110}) == {"s": 150, "c": 15, "f": 300}
assert _job(None) == {"s": 150, "c": 15, "f": 300}
print("rotary speed limit ok")

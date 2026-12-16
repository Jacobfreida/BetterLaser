"""Topographic (contour) lines inside a shape.

Draw any closed shape (rectangle, ellipse, star, heart, text, imported SVG...), select it and
run "Topographic lines". The plugin makes a random terrain inside the shape and traces its
contour lines, clipped exactly to the shape's edge. Pure Python, no extra packages.
"""
import math
import random

from p2s.plugin_api import action, Choice, Number, OpMode, Toggle

MAX_CELLS = 250_000          # keeps a run to a few seconds on big shapes


# ---------------------------------------------------------------- terrain (Perlin fBm)
class Noise:
    def __init__(self, seed):
        rnd = random.Random(seed)
        p = list(range(256)); rnd.shuffle(p)
        self.p = p + p
        self.g = [(math.cos(a), math.sin(a)) for a in (rnd.random() * 2 * math.pi for _ in range(256))]

    def __call__(self, x, y):
        xi, yi = math.floor(x), math.floor(y)
        xf, yf = x - xi, y - yi
        xi &= 255; yi &= 255
        p, g = self.p, self.g
        u = xf * xf * xf * (xf * (xf * 6 - 15) + 10)
        v = yf * yf * yf * (yf * (yf * 6 - 15) + 10)

        def dot(h, dx, dy):
            gx, gy = g[h]; return gx * dx + gy * dy
        a = p[p[xi] + yi]; b = p[p[xi + 1] + yi]; c = p[p[xi] + yi + 1]; d = p[p[xi + 1] + yi + 1]
        x1 = dot(a, xf, yf) + u * (dot(b, xf - 1, yf) - dot(a, xf, yf))
        x2 = dot(c, xf, yf - 1) + u * (dot(d, xf - 1, yf - 1) - dot(c, xf, yf - 1))
        return x1 + v * (x2 - x1)


def fbm(noise, x, y, octaves):
    total, amp, freq, norm = 0.0, 1.0, 1.0, 0.0
    for _ in range(octaves):
        total += amp * noise(x * freq, y * freq)
        norm += amp; amp *= 0.5; freq *= 2.0
    return total / norm


# ---------------------------------------------------------------- the shape
def polygons(ctx, objs):
    """Closed outlines (bed mm) of the selected objects; lines and pictures are skipped."""
    out = []
    for o in objs:
        for q in ctx.outline(o):
            pts = [tuple(p) for p in q]
            if len(pts) > 2 and pts[0] == pts[-1]:
                pts = pts[:-1]
            if len(pts) < 3:
                continue
            area = sum(pts[i][0] * pts[i - 1][1] - pts[i - 1][0] * pts[i][1] for i in range(len(pts))) / 2
            if abs(area) > 0.5:
                out.append(pts)
    return out


class Region:
    """Even-odd inside test against all outlines (so letters keep their holes)."""

    def __init__(self, polys, y0, step):
        self.edges = [(a, b) for poly in polys for a, b in zip(poly, poly[1:] + poly[:1]) if a[1] != b[1]]
        self.y0, self.step = y0, step
        self.bins = {}
        for e in self.edges:
            lo, hi = sorted((e[0][1], e[1][1]))
            for r in range(int((lo - y0) // step), int((hi - y0) // step) + 1):
                self.bins.setdefault(r, []).append(e)

    def crossings(self, y):
        xs = []
        for (ax, ay), (bx, by) in self.bins.get(int((y - self.y0) // self.step), ()):
            if (ay > y) != (by > y):
                xs.append(ax + (y - ay) * (bx - ax) / (by - ay))
        return sorted(xs)

    def inside(self, x, y):
        return sum(1 for cx in self.crossings(y) if cx > x) % 2 == 1

    def cut(self, p, q):
        """Where segment p->q first crosses an edge (as t in 0..1), or None."""
        best = None
        rows = range(int((min(p[1], q[1]) - self.y0) // self.step) - 1, int((max(p[1], q[1]) - self.y0) // self.step) + 2)
        seen = set()
        for r in rows:
            for e in self.bins.get(r, ()):
                if id(e) in seen:
                    continue
                seen.add(id(e))
                (ax, ay), (bx, by) = e
                dx, dy, ex, ey = q[0] - p[0], q[1] - p[1], bx - ax, by - ay
                den = dx * ey - dy * ex
                if abs(den) < 1e-15:
                    continue
                t = ((ax - p[0]) * ey - (ay - p[1]) * ex) / den
                s = ((ax - p[0]) * dy - (ay - p[1]) * dx) / den
                if 0 <= t <= 1 and 0 <= s <= 1 and (best is None or t < best):
                    best = t
        return best


def clip_segment(region, p, q, pin, qin):
    """The part(s) of a short segment inside the region."""
    if pin and qin:
        return [(p, q)]
    if not pin and not qin:
        return []
    if not pin:
        p, q = q, p                     # walk out from the inside end
    t = region.cut(p, q)
    if t is None:
        return []
    return [(p, (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))]


# ---------------------------------------------------------------- contours
def contour_segments(H, inside, nx, ny, x0, y0, cell, levels, region):
    """Marching squares over the grid for every level; segments clipped to the region."""
    segs = []

    def pt(i, j):
        return (x0 + i * cell, y0 + j * cell)
    for j in range(ny - 1):
        r0, r1 = H[j], H[j + 1]
        m0, m1 = inside[j], inside[j + 1]
        for i in range(nx - 1):
            a, b, c, d = r0[i], r0[i + 1], r1[i + 1], r1[i]          # tl, tr, br, bl
            ins = (m0[i], m0[i + 1], m1[i + 1], m1[i])
            if not any(ins):
                continue
            lo, hi = min(a, b, c, d), max(a, b, c, d)
            for L in levels:
                if L <= lo or L > hi:
                    continue
                idx = (a > L) | ((b > L) << 1) | ((c > L) << 2) | ((d > L) << 3)
                if idx in (0, 15):
                    continue

                def edge(k):
                    if k == 0:   # top: tl -> tr
                        t = (L - a) / (b - a); return (x0 + (i + t) * cell, y0 + j * cell)
                    if k == 1:   # right: tr -> br
                        t = (L - b) / (c - b); return (x0 + (i + 1) * cell, y0 + (j + t) * cell)
                    if k == 2:   # bottom: bl -> br
                        t = (L - d) / (c - d); return (x0 + (i + t) * cell, y0 + (j + 1) * cell)
                    t = (L - a) / (d - a); return (x0 + i * cell, y0 + (j + t) * cell)   # left: tl -> bl
                centre_high = (a + b + c + d) / 4 > L
                pairs = {1: [(3, 0)], 2: [(0, 1)], 3: [(3, 1)], 4: [(1, 2)], 6: [(0, 2)], 7: [(3, 2)],
                         8: [(2, 3)], 9: [(2, 0)], 11: [(2, 1)], 12: [(1, 3)], 13: [(1, 0)], 14: [(0, 3)],
                         5: [(3, 2), (1, 0)] if centre_high else [(3, 0), (1, 2)],
                         10: [(0, 1), (2, 3)] if centre_high else [(0, 3), (2, 1)]}[idx]
                for e1, e2 in pairs:
                    p, q = edge(e1), edge(e2)
                    if all(ins):
                        segs.append((p, q))
                    else:
                        segs += clip_segment(region, p, q, region.inside(*p), region.inside(*q))
    return segs


def chain(segs):
    """Join segments that share ends into polylines."""
    key = lambda p: (round(p[0], 5), round(p[1], 5))
    ends = {}
    for n, (p, q) in enumerate(segs):
        ends.setdefault(key(p), []).append(n); ends.setdefault(key(q), []).append(n)
    used = [False] * len(segs)
    lines = []

    def grow(line):
        while True:
            k = key(line[-1])
            nxt = next((n for n in ends.get(k, ()) if not used[n]), None)
            if nxt is None:
                return
            used[nxt] = True
            p, q = segs[nxt]
            line.append(q if key(p) == k else p)
    for n, (p, q) in enumerate(segs):
        if used[n]:
            continue
        used[n] = True
        line = [p, q]
        grow(line)
        line.reverse()
        grow(line)
        lines.append(line)
    return lines


def smooth(line, rounds):
    """Chaikin corner cutting; open lines keep their ends on the shape's edge."""
    closed = len(line) > 3 and math.dist(line[0], line[-1]) < 1e-6
    for _ in range(rounds):
        pts = line[:-1] if closed else line
        if len(pts) < 3:
            return line
        n = len(pts) if closed else len(pts) - 1
        out = [] if closed else [pts[0]]
        for k in range(n):
            p, q = pts[k], pts[(k + 1) % len(pts)]
            out.append((0.75 * p[0] + 0.25 * q[0], 0.75 * p[1] + 0.25 * q[1]))
            out.append((0.25 * p[0] + 0.75 * q[0], 0.25 * p[1] + 0.75 * q[1]))
        out.append(out[0] if closed else pts[-1])
        line = out
    return line


def length(line):
    return sum(math.dist(a, b) for a, b in zip(line, line[1:]))


def thin(line, tol=0.02):
    """Drop points that sit on a straight run (keeps paths short for the laser)."""
    if len(line) < 3:
        return line
    out = [line[0]]
    for k in range(1, len(line) - 1):
        a, b, c = out[-1], line[k], line[k + 1]
        cross = abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))
        if cross > tol * max(math.dist(a, c), 1e-9):
            out.append(b)
    out.append(line[-1])
    return out


# ---------------------------------------------------------------- distance to the edge
def _edt_1d(f):
    """Squared distance transform of one row (Felzenszwalb & Huttenlocher)."""
    n = len(f)
    d, v, z = [0.0] * n, [0] * n, [0.0] * (n + 1)
    k, z[0], z[1] = 0, -1e20, 1e20
    for q in range(1, n):
        s = ((f[q] + q * q) - (f[v[k]] + v[k] * v[k])) / (2 * q - 2 * v[k])
        while s <= z[k]:
            k -= 1
            s = ((f[q] + q * q) - (f[v[k]] + v[k] * v[k])) / (2 * q - 2 * v[k])
        k += 1; v[k] = q; z[k] = s; z[k + 1] = 1e20
    k = 0
    for q in range(n):
        while z[k + 1] < q:
            k += 1
        d[q] = (q - v[k]) ** 2 + f[v[k]]
    return d


def edge_distance(inside, nx, ny, cell):
    """Distance (mm) from each grid point to the nearest outside point (exact, Euclidean)."""
    big = 1e12
    rows = [_edt_1d([big if inside[j][i] else 0.0 for i in range(nx)]) for j in range(ny)]
    cols = [_edt_1d([rows[j][i] for j in range(ny)]) for i in range(nx)]
    return [[math.sqrt(cols[i][j]) * cell for i in range(nx)] for j in range(ny)]


# ---------------------------------------------------------------- the action
@action("Topographic lines",
        "Fill the selected shape with contour lines, like a topo map. Draw any closed shape "
        "(or text), select it, then run this.",
        needs_selection=True,
        params=[Number("lines", "Number of contour lines", 14, min=2, max=200, step=1),
                Number("feature", "Hill size", 40, unit="mm", min=2, max=1000,
                       help="Roughly how wide the hills and valleys are"),
                Choice("terrain", "Terrain", [("hills", "Rolling hills"), ("island", "Island (rises from the edge)"),
                                              ("ridges", "Ridges")], "hills"),
                Number("roughness", "Roughness", 3, min=1, max=6, step=1,
                       help="More adds smaller bumps on top of the big hills"),
                Number("seed", "Seed (0 = new random map)", 0, min=0, max=999999, step=1,
                       help="Use the same seed to get the same map again"),
                Number("smoothing", "Smoothing", 2, min=0, max=4, step=1),
                Number("min_length", "Drop lines shorter than", 2, unit="mm", min=0, max=100),
                Number("detail", "Detail (grid size)", 0.5, unit="mm", min=0.1, max=5,
                       help="Smaller follows the terrain more closely but takes longer"),
                Toggle("keep_selection", "Keep the shape selected", False),
                OpMode(default="score")])
def topo_lines(ctx, lines, feature, terrain, roughness, seed, smoothing, min_length, detail,
               keep_selection, op):
    sel = ctx.selection
    polys = polygons(ctx, sel)
    if not polys:
        ctx.message("Select a closed shape (rectangle, ellipse, star, text, imported shape...).")
        return
    if seed == 0:
        seed = random.randint(1, 999999)
    xs = [x for p in polys for x, _ in p]; ys = [y for p in polys for _, y in p]
    bx0, by0, bx1, by1 = min(xs), min(ys), max(xs), max(ys)
    cell = max(detail, math.sqrt((bx1 - bx0) * (by1 - by0) / MAX_CELLS))
    x0, y0 = bx0 - cell, by0 - cell
    nx = int(math.ceil((bx1 - bx0) / cell)) + 3
    ny = int(math.ceil((by1 - by0) / cell)) + 3
    region = Region(polys, y0, cell * 4)

    # which grid points are inside (one scanline per row)
    inside = []
    for j in range(ny):
        y = y0 + j * cell
        xs_ = region.crossings(y)
        row, k = [False] * nx, 0
        for a, b in zip(xs_[0::2], xs_[1::2]):
            i0 = max(0, int(math.ceil((a - x0) / cell))); i1 = min(nx - 1, int(math.floor((b - x0) / cell)))
            for i in range(i0, i1 + 1):
                row[i] = True
        inside.append(row)
    if not any(any(r) for r in inside):
        ctx.message("The shape is too small for this detail setting.")
        return

    noise = Noise(seed)
    f = 0.5 / feature          # one noise period is a hill plus a valley
    oct_ = int(roughness)
    dist = edge_distance(inside, nx, ny, cell) if terrain == "island" else None
    H = []
    for j in range(ny):
        y = y0 + j * cell
        row = []
        for i in range(nx):
            x = x0 + i * cell
            h = fbm(noise, x * f, y * f, oct_)
            if terrain == "ridges":
                h = 1 - abs(h) * 2
            elif terrain == "island":
                e = min(dist[j][i] / (feature * 0.6), 1.0)
                h = (0.55 + 0.45 * h) * (e * e * (3 - 2 * e))
            row.append(h)
        H.append(row)

    vals = [H[j][i] for j in range(ny) for i in range(nx) if inside[j][i]]
    lo, hi = (0.0 if terrain == "island" else min(vals)), max(vals)
    if hi - lo < 1e-9:
        ctx.message("The terrain came out flat; try another seed.")
        return
    levels = [lo + (hi - lo) * (k + 1) / (lines + 1) for k in range(lines)]
    # nudge levels off exact grid values so no contour passes exactly through a grid point
    levels = [L + (hi - lo) * 1e-7 for L in levels]

    segs = contour_segments(H, inside, nx, ny, x0, y0, cell, levels, region)
    out = [thin(smooth(l, smoothing)) for l in chain(segs)]
    out = [l for l in out if len(l) >= 2 and length(l) >= max(min_length, 1e-6)]
    if not out:
        ctx.message("No contour lines fit inside the shape; try a smaller hill size.")
        return
    made = ctx.add_path(out, op=op, name=f"Topo lines (seed {seed})")
    ctx.message(f"{len(out)} lines, seed {seed}. Run again with this seed to get the same map.")
    if keep_selection:
        ctx.select([o["id"] for o in sel])
    else:
        ctx.select([made])

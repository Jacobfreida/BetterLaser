"""Text that takes the shape of the shape it sits in.

Select a closed shape (hexagon, circle, heart, shield...), run "Text in a shape", type the
text. The letters are warped like an envelope: at each point across the shape the text
stretches to the shape's top and bottom edges (less a margin), so initials in a hexagon grow
tall in the middle and taper at the points. "Fit without warping" just sizes the text as big
as it fits. Several lines (one per line of the text box) warp together as a block.
"""
import math

from p2s import design
from p2s.plugin_api import action, Choice, Font, Number, OpMode, PluginError, Text, Toggle

COLUMNS = 600                 # how finely the shape's top and bottom edges are sampled


def shape_polygons(ctx, objs):
    out = []
    for o in objs:
        for q in ctx.outline(o):
            pts = [tuple(p) for p in q]
            if len(pts) > 2 and pts[0] == pts[-1]:
                pts = pts[:-1]
            if len(pts) >= 3:
                out.append(pts)
    return out


class Envelope:
    """The shape's top and bottom edge at every x, pulled in by a margin."""

    def __init__(self, polys, margin, smooth=0.0):
        xs = [x for p in polys for x, _ in p]
        self.x0, self.x1 = min(xs), max(xs)
        self.n = COLUMNS
        self.dx = (self.x1 - self.x0) / self.n
        edges = [(a, b) for p in polys for a, b in zip(p, p[1:] + p[:1])]
        top, bot = [], []
        for i in range(self.n + 1):
            x = self.x0 + i * self.dx
            x = min(max(x, self.x0 + 1e-7), self.x1 - 1e-7)
            ys = sorted(ay + (x - ax) * (by - ay) / (bx - ax)
                        for (ax, ay), (bx, by) in edges if (ax <= x) != (bx <= x))
            spans = [(a, b) for a, b in zip(ys[0::2], ys[1::2])]
            if spans:                                   # the tallest inside stretch of this column
                a, b = max(spans, key=lambda s: s[1] - s[0])
                top.append(a); bot.append(b)
            else:
                top.append(math.inf); bot.append(-math.inf)
        if margin > 0:
            # pull the edges in by a circle of radius margin, so the gap is even on sloped sides
            k = int(math.ceil(margin / self.dx))
            t2, b2 = [], []
            for i in range(self.n + 1):
                if i - k < 0 or i + k > self.n:         # within margin of the far left/right
                    t2.append(math.inf); b2.append(-math.inf); continue
                t, b = -math.inf, math.inf
                for j in range(i - k, i + k + 1):
                    d = (j - i) * self.dx
                    h = math.sqrt(max(margin * margin - d * d, 0.0))
                    t = max(t, top[j] + h); b = min(b, bot[j] - h)
                t2.append(t); b2.append(b)
            top, bot = t2, b2
        if smooth > 0:
            # round off kinks (a heart's dip, a star's notches) without leaving the shape: take
            # the lowest top / highest bottom over a window, then average over the same window
            k = max(1, int(self.n * smooth / 2))
            def run(a, pick):
                m = [pick(a[max(0, i - k):i + k + 1]) for i in range(self.n + 1)]
                return [sum(m[max(0, i - k):i + k + 1]) / len(m[max(0, i - k):i + k + 1]) if math.isfinite(a[i]) else a[i]
                        for i in range(self.n + 1)]
            ok = [math.isfinite(t) and math.isfinite(b) and b > t for t, b in zip(top, bot)]
            top = [v if o else math.inf for v, o in zip(run(top, max), ok)]
            bot = [v if o else -math.inf for v, o in zip(run(bot, min), ok)]
        self.top, self.bot = top, bot

    def at(self, x):
        f = (x - self.x0) / self.dx
        i = max(0, min(self.n - 1, int(f)))
        t = min(max(f - i, 0.0), 1.0)

        def lerp(a):
            u, v = a[i], a[i + 1]
            if not math.isfinite(v):        # at the end of the usable part: hold the last value
                return u
            if not math.isfinite(u):
                return v
            return u + (v - u) * t
        return lerp(self.top), lerp(self.bot)

    def span(self, i):
        return self.bot[i] - self.top[i]

    def usable(self, min_frac):
        """x range where the shape is at least min_frac of its tallest, around the tallest point."""
        spans = [self.span(i) for i in range(self.n + 1)]
        best = max(range(self.n + 1), key=lambda i: spans[i])
        if spans[best] <= 0:
            return None
        lim = max(spans[best] * min_frac, 1e-6)
        a = b = best
        while a > 0 and spans[a - 1] >= lim:
            a -= 1
        while b < self.n and spans[b + 1] >= lim:
            b += 1
        return self.x0 + a * self.dx, self.x0 + b * self.dx

    def inside(self, x, y):
        if not (self.x0 <= x <= self.x1):
            return False
        t, b = self.at(x)
        return t <= y <= b


def densify(path, step):
    out = [path[0]]
    for (ax, ay), (bx, by) in zip(path, path[1:]):
        n = max(1, int(math.ceil(math.hypot(bx - ax, by - ay) / step)))
        out += [(ax + (bx - ax) * k / n, ay + (by - ay) * k / n) for k in range(1, n + 1)]
    return out


@action("Text in a shape",
        "Put text inside the selected shape, warped so the letters take on the shape's outline "
        "(initials in a hexagon, a name in a heart...). Select the shape first.",
        needs_selection=True,
        params=[Text("text", "Text (one line per row)", "ABC", multiline=True),
                Font("font", "Font", "Arial"),
                Choice("mode", "Fit", [("warp", "Warp to the shape"), ("fit", "Fit without warping")], "warp"),
                Toggle("bold", "Bold", True),
                Toggle("italic", "Italic", False),
                Number("margin", "Gap from the edge", 4, unit="mm", min=0, max=200),
                Number("reach", "How far into the corners", 50, unit="%", min=0, max=100, step=1,
                       help="Higher stretches the text further toward the narrow ends of the shape "
                            "(where it gets squashed); lower keeps it in the wider middle"),
                Number("smooth", "Smooth the warp", 25, unit="%", min=0, max=100, step=1,
                       help="Rounds off sharp bends in the shape (like the dip of a heart) so the "
                            "letters bend gently; 0 follows the outline exactly"),
                Number("spacing", "Letter spacing", 0, unit="% of size", min=-30, max=100),
                Number("line_spacing", "Line spacing", 1.0, min=0.6, max=3,
                       help="Distance between lines of text, as a multiple of the letter size"),
                Choice("align", "Line alignment", [("center", "Centre"), ("left", "Left"), ("right", "Right")]),
                OpMode(default="fill")])
def text_in_shape(ctx, text, font, bold, italic, mode, margin, reach, smooth, spacing, line_spacing, align, op):
    text = "\n".join(line.strip() for line in text.strip("\n").splitlines())
    if not text.strip():
        raise PluginError("Type the text to put in the shape.")
    polys = shape_polygons(ctx, ctx.selection)
    if not polys:
        raise PluginError("Select a closed shape (hexagon, circle, star, heart, imported outline...).")
    env = Envelope(polys, margin, smooth / 100 * 0.3 if mode == "warp" else 0)
    rng = env.usable(1 - reach / 100 * 0.9)
    if rng is None or rng[1] - rng[0] < 0.5:
        raise PluginError("The gap from the edge leaves no room inside the shape.")

    # the text's outlines at a large size, so warping doesn't show the flattening
    fid = ctx.font(font, bold, italic)
    t = {"content": text, "font": fid, "size": 100.0, "align": align, "letter_spacing": spacing,
         "line_spacing": line_spacing}
    paths, tw, th = design.text_geometry(t)
    if not paths or tw <= 0 or th <= 0:
        raise PluginError("That text has nothing to draw.")

    out = []
    if mode == "warp":
        X0, X1 = rng
        step = tw / 400
        for p in paths:
            q = []
            for x, y in densify([tuple(v) for v in p], step):
                X = X0 + (x / tw) * (X1 - X0)
                top, bot = env.at(X)
                q.append((X, top + (y / th) * (bot - top)))
            out.append(q)
    else:
        # largest uniform size whose outline stays inside, centred in the shape's usable middle
        pts = [v for p in paths for v in densify([tuple(v) for v in p], tw / 200)]
        cx = (rng[0] + rng[1]) / 2
        tc, bc = env.at(cx)
        cy = (tc + bc) / 2

        def fits(s):
            return all(env.inside(cx + (x - tw / 2) * s, cy + (y - th / 2) * s) for x, y in pts)
        lo, hi = 0.0, max(rng[1] - rng[0], bc - tc) / min(tw, th) * 2
        if not fits(1e-4):
            raise PluginError("The text can't fit in the middle of this shape.")
        for _ in range(40):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if fits(mid) else (lo, mid)
        out = [[(cx + (x - tw / 2) * lo, cy + (y - th / 2) * lo) for x, y in p] for p in paths]

    made = ctx.add_path(out, op=op, name=f"Text in shape: {text.splitlines()[0]}")
    ctx.select([made])

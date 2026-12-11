"""Job time estimate: step through the G-code the laser runs, the way the machine moves.

The old estimate was distance / speed. That's far off on a P2S:

* Scores and cuts accelerate slowly (Studio's timeConfig: vectorAccel 420 mm/s^2) and the
  head stops at every corner sharper than thresholdAngle (174 degrees, i.e. a 6 degree
  turn). Text and curves are hundreds of tiny segments, so the head rarely reaches the set
  speed, and the job takes several times longer than distance / speed.
* Pictures and fills accelerate quickly (bitmapAccel 3200 mm/s^2) and run each row straight,
  only stopping at the row ends.

Studio writes these numbers into every job header ("# timeConfig=..."), so they're the
machine's own. On top of that, learned factors (from timing real jobs, see JobTimer in
app.py) correct what the model still gets wrong.
"""
import math
import re

VECTOR_ACCEL = 420.0       # mm/s^2, Studio timeConfig.vectorAccel (flat bed)
BITMAP_ACCEL = 3200.0      # mm/s^2, timeConfig.bitmapAccel
THRESHOLD_ANGLE = 174.0    # a turn sharper than 180 - this stops the head
TRAVEL_ACCEL = 3200.0      # rapid moves between shapes (not in timeConfig; the fast axis setting)
Z_SPEED = 10.0             # mm/s for focus moves
ROTARY_VECTOR_ACCEL = 100.0  # the rotary job's timeConfig

_WORD = re.compile(r"([A-Z])(-?[\d.]+)")


def _trapezoid(d, v0, v1, vmax, a):
    """Time to cover d with entry speed v0, exit v1, top speed vmax, acceleration a."""
    if d <= 0:
        return 0.0
    vmax = max(vmax, 1e-6)
    # distance to reach vmax from v0 and to brake from vmax to v1
    da = max(0.0, (vmax * vmax - v0 * v0) / (2 * a))
    db = max(0.0, (vmax * vmax - v1 * v1) / (2 * a))
    if da + db <= d:
        return (vmax - v0) / a + (vmax - v1) / a + (d - da - db) / vmax
    # never reaches vmax: peak speed where the two ramps meet
    vp = math.sqrt(max(0.0, (2 * a * d + v0 * v0 + v1 * v1) / 2))
    return max(0.0, (vp - v0) / a) + max(0.0, (vp - v1) / a)


def _chain_time(segs, a):
    """segs: [(length, top speed, unit dx, unit dy)] driven without stopping between them
    unless the turn is too sharp; the head starts and ends at rest."""
    n = len(segs)
    if not n:
        return 0.0
    cos_lim = math.cos(math.radians(180.0 - THRESHOLD_ANGLE))
    # the fastest the head may pass each joint (0 at sharp corners and the two ends)
    j = [0.0] * (n + 1)
    for i in range(1, n):
        (_, v1, x1, y1), (_, v2, x2, y2) = segs[i - 1], segs[i]
        j[i] = min(v1, v2) if x1 * x2 + y1 * y2 >= cos_lim else 0.0
    # limit by what acceleration allows over each segment, forwards and backwards
    for i in range(n):
        j[i + 1] = min(j[i + 1], math.sqrt(j[i] ** 2 + 2 * a * segs[i][0]))
    for i in range(n - 1, -1, -1):
        j[i] = min(j[i], math.sqrt(j[i + 1] ** 2 + 2 * a * segs[i][0]))
    return sum(_trapezoid(d, j[i], j[i + 1], v, a) for i, (d, v, _, _) in enumerate(segs))


def simulate(text: str) -> dict:
    """Seconds the laser spends on a job, split into {"vector", "bitmap", "travel", "other"}."""
    out = {"vector": 0.0, "bitmap": 0.0, "travel": 0.0, "other": 0.0}
    x = y = z = u = 0.0
    feed = {"G0": 3000 / 60, "G1": 1000 / 60}
    vaccel, block = VECTOR_ACCEL, "travel"
    chain, chain_kind, chain_a = [], None, None

    def flush():
        nonlocal chain
        if chain:
            out[chain_kind] += _chain_time(chain, chain_a)
            chain = []

    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("#"):
            if "timeConfig=" in line:
                m = re.search(r'"vectorAccel":\s*([\d.]+)', line)
                if m:
                    vaccel = float(m[1])
            elif "BITMAP HEAD" in line:
                flush(); block = "bitmap"
            elif "VECTOR HEAD" in line:
                flush(); block = "vector"
            elif "TAIL" in line:
                flush(); block = "travel"
            continue
        if not line:
            continue
        cmd = line[:2] if line[:2] in ("G0", "G1", "G4") else None
        if cmd is None or (len(line) > 2 and line[2].isdigit()):
            continue
        w = {k: float(v) for k, v in _WORD.findall(line[2:])}
        if cmd == "G4":
            flush(); out["other"] += w.get("P", 0.0); continue
        if "F" in w:
            feed[cmd] = w["F"] / 60.0
        if "Z" in w:
            flush(); out["other"] += abs(w["Z"] - z) / Z_SPEED; z = w["Z"]
        nx, ny, nu = w.get("X", x), w.get("Y", y), w.get("U", u)
        dx, dy = nx - x, (ny - y) + (nu - u)       # U is the rotary's turn, in surface mm
        d = math.hypot(dx, dy)
        x, y, u = nx, ny, nu
        if d < 1e-9:
            continue
        if cmd == "G0":
            kind, a, v = "travel", TRAVEL_ACCEL, feed["G0"]
        else:
            kind = block if block != "travel" else "vector"
            a, v = (BITMAP_ACCEL if kind == "bitmap" else vaccel), feed["G1"]
        if chain and (kind != chain_kind or a != chain_a):
            flush()
        chain_kind, chain_a = kind, a
        chain.append((d, v, dx / d, dy / d))
    flush()
    return out


def estimate(text: str, factors: dict | None = None) -> dict:
    """{"seconds": total, "parts": raw seconds by kind} with learned factors applied."""
    parts = simulate(text)
    f = factors or {}
    total = (parts["vector"] * f.get("vector", 1.0) + parts["bitmap"] * f.get("bitmap", 1.0)
             + parts["travel"] + parts["other"] + f.get("overhead", 0.0))
    return {"seconds": total, "parts": parts}


def learn(records: list) -> dict:
    """Correction from timed jobs: [{"parts": {...}, "actual": s}, ...].

    A job counts for vector or bitmap when that kind is 80%+ of its burning time. With
    three or more such jobs of different lengths, a straight-line fit separates a fixed
    start-up time ("overhead", the same for every job) from how much faster or slower the
    machine really burns ("vector"/"bitmap" factor). With fewer, it's the median ratio.
    Factors stay between 0.2 and 5, the start-up time between 0 and 3 minutes.
    """
    def med(v):
        v = sorted(v)
        return v[len(v) // 2] if len(v) % 2 else (v[len(v) // 2 - 1] + v[len(v) // 2]) / 2

    out, intercepts = {}, []
    for kind in ("vector", "bitmap"):
        pts = []
        for r in records[-20:]:
            p, act = r.get("parts") or {}, r.get("actual") or 0
            tot = sum(p.values())
            burn = p.get("vector", 0) + p.get("bitmap", 0)
            if act > 5 and p.get(kind, 0) > 1 and p[kind] >= 0.8 * burn:
                pts.append((p[kind], act - (tot - p[kind])))
        if not pts:
            continue
        xs = [x for x, _ in pts]
        f, c = None, 0.0
        if len(pts) >= 3 and max(xs) > 2 * min(xs):
            mx, my = sum(xs) / len(xs), sum(y for _, y in pts) / len(pts)
            sxx = sum((x - mx) ** 2 for x in xs)
            f = sum((x - mx) * (y - my) for x, y in pts) / sxx
            c = my - f * mx
            if not (0.2 <= f <= 5 and 0 <= c <= 180):
                f, c = None, 0.0
        if f is None:
            f = med([max(0.0, y) / x for x, y in pts])
        else:
            intercepts.append(c)
        out[kind] = min(5.0, max(0.2, f))
        out[kind + "_jobs"] = len(pts)
    if intercepts:
        out["overhead"] = sum(intercepts) / len(intercepts)
    return out

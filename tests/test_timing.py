"""Job time model and learning from timed jobs."""
import math, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from p2s import timing, design, gcode

close = lambda a, b, tol=0.02: abs(a - b) <= tol * max(1, abs(b))

# 1. one straight 100 mm move at 50 mm/s, 420 mm/s^2: ramps of 50/420 s each way
t = timing._chain_time([(100, 50, 1, 0)], 420)
ramp = 50 / 420; dist_ramp = 50 ** 2 / 420
assert close(t, 2 * ramp + (100 - dist_ramp) / 50), t
# 2. a square stops at every corner; a 1-degree polyline doesn't
sq = timing._chain_time([(25, 100, 1, 0), (25, 100, 0, 1), (25, 100, -1, 0), (25, 100, 0, -1)], 420)
line = timing._chain_time([(25, 100, math.cos(math.radians(i)), math.sin(math.radians(i))) for i in range(4)], 420)
assert sq > 1.5 * line, (sq, line)
# 3. text-like scores take longer than distance / speed; a picture row runs at full speed
job = design.build_job({"focal": 20, "objects": [{"id": "s", "type": "path", "x": 10, "y": 10, "w": 60, "h": 60, "paths": [[[30,0],[37,20],[60,22],[42,36],[48,60],[30,46],[12,60],[18,36],[0,22],[23,20],[30,0]]],
        "op": {"mode": "score", "power": 20, "speed": 200}}]})
parts = timing.simulate(gcode.generate(job))
length = sum(math.dist(a, b) for p in job.elements[0].paths for a, b in zip(p, p[1:]))
assert parts["vector"] > 1.5 * length / 200, (parts, length)
# 4. learning: 60 s start-up and 1.5x slower vector burning are recovered
recs = [{"parts": {"vector": v, "bitmap": 0, "travel": 1, "other": 2}, "actual": 60 + 1.5 * v + 3} for v in (10, 40, 200)]
f = timing.learn(recs)
assert close(f["vector"], 1.5) and close(f["overhead"], 60), f
# few jobs: median ratio; nothing learned for a kind with no jobs
f = timing.learn([{"parts": {"vector": 0, "bitmap": 100, "travel": 0, "other": 0}, "actual": 50}])
assert close(f["bitmap"], 0.5) and "vector" not in f and "overhead" not in f, f
# 5. the job timer: paused time left out, stopped jobs ignored, factors saved
from p2s import app
d = tempfile.mkdtemp(); app.settings_path = lambda: os.path.join(d, "s.json")
clock = [1000.0]; app.time.time = lambda: clock[0]
jt = app.JobTimer()
def run(dur, pause=0, end="P_WORK_DONE"):
    jt.loaded("x", {"vector": 0, "bitmap": 100, "travel": 0, "other": 0}, 100); got = None
    for m, sub in [("P_WORK", "workReady")] * 3 + [("P_WORK", "working")] * dur + [("P_WORK", "workPause")] * pause + [(end, None)]:
        got = jt.seen(m, sub) or got; clock[0] += 1
    return got
assert run(50, pause=20)["actual"] == 50
assert run(30, end="P_IDLE") is None
assert close(app.load_settings()["time_factors"]["bitmap"], 0.5)
print("timing checks passed: motion model, corners, learning, job timer")

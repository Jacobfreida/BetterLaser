"""Text in imported SVGs: font matching and placement of the outlines."""
import os, sys
HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))
from p2s import design, fonts

installed = fonts.list_fonts()
plain = [f for f in installed if f["style"] in ("Regular", "Book")]
regular = next((f for f in plain if f["family"] == "DejaVu Sans"), plain[0] if plain else None)
if regular is None:
    print("SKIP: no TrueType fonts installed")
    sys.exit(0)
fam = regular["family"]

# 1. matching: family names, quotes, generic fallbacks, PostScript-style names
assert fonts.match_font(f"'{fam}', sans-serif")["family"] == fam
assert fonts.match_font(fam.upper())["family"] == fam
assert fonts.match_font(fam.replace(" ", "") + "-Regular")["family"] == fam
assert fonts.match_font("NoSuchFont123, serif") is None
assert fonts.family_names("'Forte', cursive") == ["Forte"]
bold = [f for f in installed if f["family"] == fam and f["style"] == "Bold"]
if bold:
    assert fonts.match_font(fam, "700")["style"] == "Bold"
    assert fonts.match_font(fam.replace(" ", "") + "-Bold")["style"] == "Bold"
    assert fonts.match_font(fam, "400")["style"] != "Bold"


def bbox(paths):
    xs = [x for p in paths for x, _ in p]; ys = [y for p in paths for _, y in p]
    return min(xs), min(ys), max(xs), max(ys)


# 2. placement: the anchor sits on the baseline; middle/end shift by the line's width
run = {"content": "Hello", "family": fam, "size": 10, "x": 50, "y": 20, "anchor": "start", "matrix": [1, 0, 0, 1, 0, 0]}
r = design.svg_text_paths([run])
assert not r["missing"] and r["paths"]
x0, y0, x1, y1 = bbox(r["paths"])
assert 49 < x0 < 52 and 19.5 < y1 < 20.5 and 12 < y0 < 19   # letters sit on the baseline, start at x
width = x1 - x0
mid = bbox(design.svg_text_paths([{**run, "anchor": "middle"}])["paths"])
assert abs((mid[0] + mid[2]) / 2 - 50) < 1.0
end = bbox(design.svg_text_paths([{**run, "anchor": "end"}])["paths"])
assert end[2] <= 50.01 and end[2] > 48

# 3. the matrix maps SVG units to mm (here 2x) and every outline is closed
r2 = design.svg_text_paths([{**run, "matrix": [2, 0, 0, 2, 0, 0]}])
b2 = bbox(r2["paths"])
assert abs((b2[2] - b2[0]) - 2 * width) < 0.05
assert all(p[0] == p[-1] for p in r2["paths"])

# 4. missing fonts are reported, not drawn in something else
r3 = design.svg_text_paths([{**run, "family": "'Forte', cursive"}])
assert r3["paths"] == [] and r3["missing"] == ["Forte"]
print("svg text ok")

# font previews: the app serves only installed fonts, and a face inside a .ttc comes out standalone
import struct as _st
assert fonts.face_bytes("/etc/passwd|0") is None and fonts.face_bytes("") is None
plain = next(f for f in installed if not f["path"].lower().endswith(".ttc"))
assert fonts.face_bytes(plain["id"]) == open(plain["path"], "rb").read()
for f in [f for f in installed if f["path"].lower().endswith(".ttc")][:3]:
    b = fonts.face_bytes(f["id"])
    assert b[:4] in (b"\x00\x01\x00\x00", b"OTTO", b"true")
    n = _st.unpack(">H", b[4:6])[0]
    for k in range(n):                          # every table points inside the new file
        tag, _, off, ln = _st.unpack(">4sIII", b[12 + 16 * k:28 + 16 * k])
        assert off % 4 == 0 and off + ln <= len(b)
    assert fonts._quick_names(__import__("io").BytesIO(b), 0)[:2] == (f["family"], f["style"])
print("font files ok")

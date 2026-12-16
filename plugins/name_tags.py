"""Example plugin: one tag per name, each with the name engraved and an outline to cut.

Shows text, fonts and multi-line input. Handy for ornaments, place cards and gift tags.
"""
from p2s.plugin_api import action, Choice, Font, Number, Text, Toggle


@action("Name tags", "One tag per line of names: the name is scored and the tag is cut out.",
        params=[Text("names", "Names (one per line)", "Ava\nBen\nCharlie", multiline=True),
                Font("font", "Font", "Arial"),
                Number("text_size", "Letter height", 10, unit="mm", min=2, max=100),
                Number("width", "Tag width", 70, unit="mm", min=10, max=600),
                Number("height", "Tag height", 25, unit="mm", min=5, max=305),
                Choice("shape", "Tag shape", [("rounded", "Rounded rectangle"), ("ellipse", "Oval")]),
                Toggle("hole", "Hanging hole", True),
                Number("cols", "Tags per row", 3, min=1, max=20, step=1),
                Number("gap", "Gap between tags", 4, unit="mm", min=0, max=100)])
def name_tags(ctx, names, font, text_size, width, height, shape, hole, cols, gap):
    lines = [n.strip() for n in names.splitlines() if n.strip()]
    if not lines:
        ctx.message("Type at least one name.")
        return
    fid = ctx.font(font)                     # raises a clear message if it isn't installed
    for i, name in enumerate(lines):
        x = 10 + (i % cols) * (width + gap)
        y = 10 + (i // cols) * (height + gap)
        if shape == "ellipse":
            ctx.add_ellipse(x, y, width, height, op="cut")
        else:
            ctx.add_rect(x, y, width, height, op="cut", corner_radius=min(5, height / 3))
        left = x + 4
        if hole:
            d = min(5, height * 0.3)
            ctx.add_circle(x + 4 + d / 2, y + height / 2, d, op="cut")
            left = x + 4 + d + 2
        # centre the name in the space right of the hole, smaller if it's too long to fit
        room = x + width - 4 - left
        size = text_size
        w, _ = ctx.measure_text(name, size=size, font=fid)
        if w > room:
            size *= room / w
        ctx.add_text(name, (left + x + width - 4) / 2, y + height / 2, size=size, font=fid,
                     anchor="center", op="score")

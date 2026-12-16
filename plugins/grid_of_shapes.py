"""Example plugin: make a grid of circles, squares or rounded squares.

A starting point for your own generators: it only adds new objects.
"""
from p2s.plugin_api import action, Choice, Number, OpMode


@action("Grid of shapes", "Lay out rows and columns of circles or squares, for coasters, "
        "test cuts or jigs.",
        params=[Choice("shape", "Shape", [("circle", "Circle"), ("square", "Square"),
                                          ("rounded", "Rounded square")]),
                Number("rows", "Rows", 3, min=1, max=100, step=1),
                Number("cols", "Columns", 4, min=1, max=100, step=1),
                Number("size", "Size", 25, unit="mm", min=1, max=600),
                Number("gap", "Gap between", 5, unit="mm", min=0, max=300),
                Number("x", "Left edge", 10, unit="mm", min=0, max=600),
                Number("y", "Top edge", 10, unit="mm", min=0, max=305),
                OpMode(default="cut")])
def grid(ctx, shape, rows, cols, size, gap, x, y, op):
    pitch = size + gap
    right, bottom = x + cols * pitch - gap, y + rows * pitch - gap
    if right > ctx.bed[0] or bottom > ctx.bed[1]:
        ctx.message(f"The grid reaches {right:.0f} × {bottom:.0f} mm, past the edge of the bed.")
    for r in range(rows):
        for c in range(cols):
            px, py = x + c * pitch, y + r * pitch
            if shape == "circle":
                ctx.add_ellipse(px, py, size, size, op=op)
            else:
                ctx.add_rect(px, py, size, size, op=op, corner_radius=size * 0.15 if shape == "rounded" else 0)

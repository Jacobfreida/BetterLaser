"""Example plugin: draw a rectangle around whatever is selected.

A starting point for plugins that read the selection: ctx.selection and ctx.bounds().
"""
from p2s.plugin_api import action, Number, OpMode


@action("Frame around selection", "Add a rectangle around the selected objects, "
        "with a margin, e.g. to cut out an engraved sign.",
        needs_selection=True,
        params=[Number("margin", "Margin", 5, unit="mm", min=0, max=100),
                Number("radius", "Corner radius", 3, unit="mm", min=0, max=100),
                OpMode(default="cut")])
def frame(ctx, margin, radius, op):
    box = ctx.bounds(ctx.selection)
    if box is None:
        ctx.message("Nothing in the selection has an outline.")
        return
    x0, y0, x1, y1 = box
    w, h = x1 - x0 + 2 * margin, y1 - y0 + 2 * margin
    ctx.add_rect(x0 - margin, y0 - margin, w, h, op=op, corner_radius=min(radius, w / 2, h / 2))

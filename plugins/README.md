# BetterLaser plugins

Plugins add abilities to BetterLaser with plain Python. A plugin is one `.py` file (or a folder
with an `__init__.py`) holding one or more **actions**. Each action shows up under the
**Plugins** button (the puzzle piece on the left), gets a settings form built from its
parameters, and adds or changes objects in the design when you press **Run**. Everything an
action does is one undo step.

## Where plugins live

- `plugins/` next to `p2s.py`: the examples that ship with the app.
- Your own folder: `%APPDATA%\p2s-tools\plugins` on Windows (`~/p2s-tools/plugins` elsewhere).
  It's made the first time the app starts and survives app updates, so put your plugins here.

After adding or editing a file, open **Plugins** and press **Reload**. You don't need to
restart the app. A file that fails to load is listed in red with its error, and the rest
still work. Files starting with `_` are ignored, which is handy for shared helper modules.

> Plugins are ordinary Python running on your computer with full access to it. Only install
> plugins from people you trust.

## A first plugin

```python
from p2s.plugin_api import action, Number, OpMode

@action("Row of circles", "A row of circles across the bed.",
        params=[Number("count", "How many", 5, min=1, max=50, step=1),
                Number("size", "Diameter", 20, unit="mm", min=1),
                OpMode(default="cut")])
def row(ctx, count, size, op):
    for i in range(count):
        ctx.add_circle(20 + i * (size + 5), 40, size, op=op)
```

Save it as `row_of_circles.py` in your plugins folder, press **Reload**, then **Run…**.

## Coordinates

Millimetres, with x to the right and y **down** from the bed's back-left corner, the same as
the rulers on the bed. The bed is `ctx.bed`, which is `(600, 305)`.

## `@action(name, description, *, params=[...], needs_selection=False)`

The function is called as `fn(ctx, **values)`, with one keyword argument per parameter.
Set `needs_selection=True` for actions that work on the selected objects. Run is then refused
until something is selected. One file can define as many actions as you like.

## Parameters (the form)

| Parameter | Form field | Your function gets |
|---|---|---|
| `Number(name, label, default, min=, max=, step=, unit=)` | number box | `float`, or `int` when `step` and `default` are whole numbers |
| `Text(name, label, default, multiline=False)` | text box | `str` |
| `Choice(name, label, [(value, "Label"), ...], default)` | drop-down | the chosen value |
| `Toggle(name, label, default)` | checkbox | `bool` |
| `Font(name, label, default="Arial")` | installed fonts | the family name |
| `OpMode(name="op", default="score")` | Score / Cut / Fill / Off | `"score"`, `"cut"`, `"fill"` or `"off"` |

Every parameter also takes `help="..."`, shown when you hover over the field. The form
remembers the last values used for each action. If a value is out of range, the user gets a
plain message and the action doesn't run.

## The `ctx` object

**Reading the design**

- `ctx.objects`: copies of every object. `ctx.selection`: copies of the selected ones.
- `ctx.outline(obj)`: the object's outline as polylines in bed mm, with its size and rotation
  applied. Works for rectangles, ellipses, shapes, text and imported paths. Pictures give `[]`.
- `ctx.bounds(objs)`: `(x0, y0, x1, y1)` around objects (or polylines), or `None`.
- `ctx.fonts()`: installed font families. `ctx.font("Arial", bold=False, italic=False)`: the
  font id BetterLaser uses. Raises a clear message if the font isn't installed.
- `ctx.measure_text(text, size=, font=)`: `(width, height)` in mm, without adding it.

**Adding** (each returns the new object, with an `id`)

- `ctx.add_rect(x, y, w, h, op="score", corner_radius=0, rot=0)`
- `ctx.add_ellipse(x, y, w, h, op=...)`, `ctx.add_circle(cx, cy, diameter, op=...)`
- `ctx.add_path(polylines, op=..., closed=False, name=None)`: any lines, as
  `[[(x, y), ...], ...]` in bed mm. This is the way to make custom shapes.
- `ctx.add_text(text, x, y, size=10, font="Arial", align="left", anchor="top-left", box_width=None, op=...)`:
  `size` is the font's em height (capitals are about 0.7 of it). Use `anchor="center"` to centre
  the text on `(x, y)`. The returned object has its real `w` and `h`.
- `ctx.add(obj)`: any object in BetterLaser's own format (described at the top of `p2s/design.py`).

**Changing**

- `ctx.update({"id": o["id"], "rot": 45})`: only the keys you pass change. Take objects from
  `ctx.selection`, edit the copy and pass it back.
- `ctx.remove(obj_or_id)`
- `ctx.select([...])`: what's selected afterwards. By default, everything the action added.
- `ctx.message("text")`: a short note shown when the action finishes.

**Laser settings.** `op` can be a mode (`"score"`, `"cut"`, `"fill"`, `"off"`), which uses the
app's defaults for that mode, or a dict such as `{"mode": "cut", "power": 60, "speed": 10, "passes": 2}`.

**Errors.** `raise PluginError("Pick a smaller size")` (from `p2s.plugin_api`) shows the user
that message. Any other exception shows the error and traceback, with a button to copy them.

## The examples

- `grid_of_shapes.py`: a generator. Rows and columns of circles or squares.
- `frame_selection.py`: works on the selection. A cut frame around whatever is selected.
- `topo_lines.py`: fills the selected shape (or text) with topographic contour lines, clipped to
  the shape's edge. Choose rolling hills, an island that rises from the edge, or ridges. A seed
  number brings back the same map.
- `text_in_shape.py`: text inside the selected shape, warped so the letters take on its outline
  (initials in a hexagon, a name in a heart). It can also fit the text without warping.
- `name_tags.py`: text and fonts. One tag per name, with the name centred and shrunk to fit.

Copy one into your own plugins folder and change it. That's the quickest way to start.

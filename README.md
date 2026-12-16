# BetterLaser
A better laser software compared to the XTool software. Only for the P2S at the moment. Runs in browser.

Design and run jobs on an xTool P2S without xTool Studio.
Not affiliated with or endorsed by xTool. Pure Python 3.9+, nothing to install.
Close xTool Studio first: only one program can control the laser at a time.

## Start the app
Double-click **p2s-app.bat** (or run `p2s gui`). A small window opens, plus the app in your
browser at http://127.0.0.1:8765. Keep the small window open while you work, and close it to quit.
The app only listens on this computer.

Then click **Connect** (the address box says `usb` for the USB-C cable).

## What it does
- **Shapes:** rectangles, ellipses, lines (Shift snaps to 45°), polygons, stars, rounded
  rectangles and hearts, text from any installed TrueType font, imported SVG files,
  and rectangles/circles from xTool .xcs projects. Text in an imported SVG is drawn with the
  installed font it names (family names like `Forte` and Illustrator's names like `Forte-Regular`
  both work); text in a font that isn't installed is skipped with a note, so convert it to paths
  before exporting if the font isn't on this computer. Text on a path isn't supported yet.
- **Material profiles:** the *Material* menu in the Laser panel holds your tested settings
  (power, speed, passes, air assist, line density, picture style) for each operation: Score,
  Cut, Fill and Image. Set an object up, click *Save…* and name the material; pick it on any
  object to load its settings, and switching Score/Cut/Fill/Image loads that operation's
  settings. Edited values show "(changed)". *Manage…* renames, deletes, exports and imports
  (materials.json, to copy them to another computer). Air assist now defaults to 100%.
- **Picture clean-up:** in the picture panel, *Remove background* clears a plain background
  from the picture's edges inward (set how strict with *Colour match*); *Remove area* removes one
  clicked region of similar colour; *Eraser* and *Restore* are brushes (size in mm). Removed parts
  never burn. Undo works on every step and *Reset* brings the whole picture back. Only the parts
  that will burn are drawn on the bed; the rest of the picture box is see-through.
- **Crop:** click *Crop* in the picture panel, drag the yellow handles (or the box) to the part to
  keep, and press Enter. Shift keeps the box's shape. The kept part stays where it was on the bed,
  and *Uncrop* brings the whole picture back.
- **Rectangle corners:** a rectangle's *Corners* setting rounds them (fillet) or cuts them off
  (chamfer), with one size for all four or each corner set separately. Corners keep their size when
  the rectangle is resized, and text wrapped round it follows the new outline.
- **Resume a stopped job:** if a picture or fill stops part way (power cut, error), leave the
  material where it is, tick *Resume a stopped job* in the Job panel and click the last line that
  burned (or put the head's red dot on it and press *Use the red dot*). Only the rest of the
  engraving, then any scores and cuts, are loaded. The setting turns itself off once the job loads
  and isn't saved with the project.
- **Time estimate:** worked out by stepping through the job the way the P2S moves (its own
  acceleration settings, stopping at sharp corners). Every job loaded from the app is timed when
  it finishes (pauses left out, stopped jobs ignored), and the estimate learns the machine's
  start-up time and real speed from those, so it gets closer after a few jobs.
- **Offset outline:** select a shape, text or line and click *Offset outline…* to make a new
  outline a set distance outside (positive) or inside (negative) it, around the same centre:
  rounded or sharp corners, one or several rings, outer edge only (a cut line around text), and
  the new outline can be Cut, Score or a guide. A line becomes a rounded slot.
- **Text boxes:** tick *Text box: wrap lines to fit the width* in the text panel and long text
  breaks onto new lines inside the box. Drag the box's side (or type W) to set the width; *Size*
  sets the letter height; the box's height follows the lines. *Align* works within the box.
- **Text around a shape:** pick *Wrap around* in the text panel to set text over the top of a
  circle, ellipse, rectangle or any drawn shape (or inside, along the bottom). Drag the text to
  slide it round; it follows the shape when you move or resize it. Set the shape to *Off* to
  use it only as a guide. Move, resize, rotate; Ctrl+Z undo; Ctrl+D duplicate.
- **Per-object laser settings:** Score, Cut, Fill, Image or Off, with power, speed, passes,
  air assist, and lines per cm for fill/pictures. Jobs always run pictures, then fills, then
  scores, then cuts; smaller cuts (holes) go before the outlines around them.
- **Pictures:** grayscale (power follows the shade between min and max power) or dithering
  (Jarvis, Floyd–Steinberg, Stucki, Atkinson, Sierra, Bayer, threshold), plus brightness,
  contrast, gamma and invert. The preview shows the exact pixels that get engraved.
- **Camera:** takes a photo with the lid camera and straightens it onto the bed using the
  machine's own calibration, corrected for material height.
- **Measure:** click a spot and the head's IR sensor measures the material; focus Z is set
  automatically (Z = 25 − distance). *Show the spot* first takes a head-camera photo with the
  red measuring laser on, circles the dot, and lets you nudge it onto your part before measuring.
- **Rotary (RA2, 4-pin port):** tick *Rotary attachment* in the Job panel, choose rollers or
  chuck, enter the object's diameter and click *Set on bed* on the object's top line (the laser
  line). *Max outline speed on the rotary* (default 50 mm/s, blank for no limit) slows Score and
  Cut lines while the rotary is on, so corners don't jerk the object on the rollers; each shape
  keeps its own speed for the flat bed. By default the **centre** of the design is engraved on the top of the object and half of
  it wraps each way, so you line up the object's centre line with the laser instead of guessing
  from the top edge as Studio does. *Line up by: Edge* keeps Studio's behaviour. One full turn is
  shown on the bed. Rotary projects from Studio (.xcs) import with their settings.
- **Font menu:** every font is shown in its own letters (the real font files the text is engraved
  with, loaded as you scroll). Type to search (e.g. "mono bold"), use the arrow keys and Enter.
- **Mirror:** *Mirror ↔* and *Mirror ↕* at the top of the object panel (or Shift+H / Shift+V) flip
  shapes, text, imported shapes and pictures, e.g. to engrave on the back of glass or acrylic. With
  several objects selected they mirror as a group. Mirroring again undoes it.
- **Objects inside objects:** a click picks the smallest object under the pointer, so text inside a
  frame or a hole inside a part can always be clicked, whichever was drawn first. Click an empty
  part of the frame (or its edge) to pick the frame. Alt+click steps through everything under
  the pointer.
- **Selecting several objects:** Ctrl+click (Cmd+click on a Mac) adds an object to the selection
  or takes it out; Ctrl+A selects everything. Drag any of them to move them together (snap uses
  the box around the group), and arrow keys, Delete and Ctrl+D work on all. The Laser panel then
  changes all of them at once: operation, power, speed, passes, air, material and so on.
- **Magnetic snap:** the magnet button by the zoom controls turns snapping on and off, with a
  grid size of 1–25 mm. While moving, drawing or resizing, objects snap to other objects' edges
  and centres and to the bed's edges and centre (a pink guide line shows the match), otherwise
  to the grid. Hold Alt to move freely. The setting is remembered.
- **Laser head (crosshair button on the left):** a pop-out panel to jog the head (0.5–50 mm steps), send it home, switch the red pointer
  on/off, or click *Move to a point* and then the bed. *Show job start* parks the red pointer
  where the job will begin; *Trace job outline* runs it round the area the job covers, so you
  can line your part up before loading the job. The red pointer is coaxial with the beam.
- **Plugins (puzzle-piece button on the left):** add-ons written in Python. Each plugin adds
  actions with their own settings form; running one adds or changes objects as a single undo
  step. Put your own in `%APPDATA%\p2s-tools\plugins` and press *Reload*. Three examples ship in
  `plugins/` (grid of shapes, frame around the selection, name tags, topographic lines, text in a shape). How to write one:
  [plugins/README.md](plugins/README.md). Plugins run with full access to your computer, so only
  install ones you trust.
- **Load job on laser** uploads it in the same binary format Studio uses. Then press **Start**
  on the machine. Pause and Stop are in the top bar.

## Which lasers it works with
Built and verified on an xTool **P2S** (device code ZY013, hardware sub-type 004, 55 W, firmware
40.22.011). xTool Studio drives every P2S with the same plugin and job format; the only P2S
variants it knows are sub-types 001 and 004. When you connect, the app shows which laser it
found, notes any differences (another sub-type, laser power or firmware), and refuses to send
jobs to anything that isn't a P2S. To check a machine without moving anything:

    p2s usb check

It identifies the laser, tries every feature's read-only path (status, lid, key, height-sensor
offset, head position, camera calibration, both cameras) and saves `check.json`.

## Status of each feature
- Score/cut G-code is matched to Studio's output and tested on the machine.
- Picture engraving reproduces a real Studio photo job line for line (73,073 lines, within 0.001 mm),
  and the binary files are byte-identical to Studio's format. Fill uses the same verified move format.
  Grayscale uses the same moves, with power varying per segment.
- Rotary score/cut on rollers reproduces a real Studio rotary job (every setup line identical,
  every point exact). Chuck mode uses the same code with Studio's chuck factor (128 / circumference)
  but hasn't been compared with a Studio chuck job. Fill and pictures on the rotary are marked
  experimental until checked against a Studio rotary photo job.
- Camera alignment is fitted from one test burn; use Camera > Align to fine-tune if needed.

## Command line
    p2s usb status | probe | watch | snapshot cam.jpg | calib
    p2s convert project.xcs out.gcode      (offline)
    p2s usb send project.xcs | job.gcode
    p2s usb pause | stop
    p2s usb fetch tmp.bgcode job.bgc       p2s decode job.bgc job.txt

## Layout
- `p2s/app.py` + `p2s/ui/index.html`  the Workbench app
- `p2s/design.py`  app design -> job; `p2s/fonts.py` TrueType text; `p2s/raster.py` fill/picture lines
- `p2s/gcode.py`  P2S G-code; `p2s/bgc.py` binary format; `p2s/device.py` laser connection
- `p2s/plugin_api.py`  what plugins use; `p2s/plugins.py` finds, loads and runs them; `plugins/` examples
- `PROTOCOL.md`  everything learned about the P2S
- `tests/`  `python tests/test_*.py` (a fake P2S stands in for the real one)

## License
GPL-3.0, see LICENSE.

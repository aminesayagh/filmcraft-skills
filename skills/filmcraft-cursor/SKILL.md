---
name: filmcraft-cursor
description: Add a drawn mouse cursor to a FilmCraft project from the bookmarks of its recording — it appears just before a click, typing or drag, moves to the target, and disappears after. Use when the user asks to add, redo, restyle or remove the cursor of a video made in a working folder of filmcraft-bookmarks. Not for recording, and not for a video whose real cursor is already in the picture.
---

# Drawn cursor

- `python3 scripts/cursor.py add FOLDER` places it on its own track; `remove FOLDER` takes it away.
- **Last step before the export.** A later cut moves the picture and not the cursor, so run `add` again: it replaces the cursor before.
- It needs each action's `target_box`. The script names every action it leaves without a cursor, and why; tell the user.
- The project must be closed in the FilmCraft window first.
- To change its look, replace `cursor.png` in the working folder (256 × 256 pixels, the tip exactly at the centre), then `add` again.
- After adding it, look at one picture of the project around an action before saying it is done.

## Limits

- Where the picture is zoomed or moved, no cursor is placed: do it by hand.
- On a drag, the cursor goes to the start of the drag and does not follow it.
- One shape only: an arrow, also over links and text fields.

`python3 scripts/cursor.py --check` tests it on an invented video.

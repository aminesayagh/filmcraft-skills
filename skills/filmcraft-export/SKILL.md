---
name: filmcraft-export
description: Export the next clean version of a video from its FilmCraft working folder — exports/vN.mp4 with the project that made it, checked, never overwriting an earlier version, and without the recording's bookmarks inside. Use when the user asks to export, render or make a new version of a video prepared with filmcraft-bookmarks. Not for a FilmCraft project outside a working folder.
---

# Export a version

1. The project must be saved and closed in the FilmCraft window. Ask the user.
2. If something was cut or moved since the cursor was added, run `filmcraft-cursor` again first.
3. `python3 scripts/export.py FOLDER` writes `exports/vN.mp4` and `exports/vN.fcproj`, then checks the number and size of the pictures.
4. Look at a few pictures of the result, then give the user its path.

- To go back to an earlier version, open its `vN.fcproj`. Ask the user before it replaces `project.fcproj`.
- Share only the exported video: the original holds the bookmarks.
- If the check fails, a `.part.mp4` file stays in `exports/`. It is not a version; don't hand it over.

`python3 scripts/export.py --check` tests it on an invented video.

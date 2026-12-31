---
name: filmcraft-bookmarks
description: Make the working folder of a video (read-only original, FilmCraft project, exports) and work with its bookmarks — the scenes, actions and waits of a recording — which keep their place through every cut. Add a bookmark, read them all with their time in the original and their time now, or search them by name, type, scene, result or gesture. Use when a recording must be prepared for editing in FilmCraft, or when the user asks where an action or a scene is in a video, which actions failed, or to add a bookmark. Not for writing the script of a video (video-script), and not for cutting (filmcraft-cut-pauses).
---

# Bookmarks of a video

Video sources: video

A bookmark is a marker on the **original** footage, so no cut can move it. Its time in the edited video is always calculated, never saved. Never watch a video to find an action: read the bookmarks.

## Working folder

```
original.mp4      the recording, read-only; never edited
project.fcproj    every edit happens here
exports/          v1.mp4 and v1.fcproj, v2... (filmcraft-export)
```

`python3 scripts/bookmarks.py new VIDEO FOLDER` makes it, with the bookmarks the recorder left in the video's `comment` field. A video without bookmarks is accepted: add them after.

## Commands

- `read FOLDER` lists every bookmark: original time, time now, and `whole`, `shortened` or `removed`.
- `search FOLDER --result failed`, `--type action`, `--scene 3`, `--text login`, `--gesture click`; they combine.
- `add FOLDER --type action --name "Save" --start 12000 --end 12400 --scene 3 --gesture click --box 600,400,120,40`: times in milliseconds **of the original**, box in pixels of the video.
- `--json` on `read` and `search` gives the same for a script.

## Order of an edit

1. `filmcraft-bookmarks` new → 2. `filmcraft-cut-pauses` on the folder → 3. other edits, by the user or by Claude → 4. `filmcraft-cursor` → 5. `filmcraft-export`.

## Rules

- **The project must be closed in the FilmCraft window** before a command that writes (`add`, cuts, cursor): otherwise the window and the script overwrite each other. Ask the user. The state before the last command is in `project.fcproj.bak`.
- Never import an export back into the project: it has no bookmarks.
- Never put a password or a private code in a bookmark's name.
- A gradual change of speed makes the time now wrong on that clip; the script warns. A constant speed is fine.

`python3 scripts/bookmarks.py --check` tests it on an invented video.

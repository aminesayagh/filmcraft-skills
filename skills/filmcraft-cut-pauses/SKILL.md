---
name: filmcraft-cut-pauses
description: Shorten the pauses of a screen recording (still screen, and silence when it has sound) with a script that cuts in FilmCraft through its MCP server, and gives a FilmCraft project plus a new video. Use when the user asks to cut, remove or shorten pauses, dead time, silence, waiting or parts where the screen doesn't move in a video, or to tighten a recording. Not for recording the screen, and not for changing a video's speed.
---

# Cut pauses

Always use the script. Never cut by hand, by clicking in the FilmCraft window, or with `ffmpeg`.

## Steps

1. **Take the right file.** Prefer the original recording to a copy that was sped up or already cut. Look at one picture of it: are captions drawn in a strip at the bottom? If so, measure the height of the strip in pixels for `--band`.
2. **Plan:** `python3 scripts/cut_pauses.py plan VIDEO [--keep 1.0] [--band 72]`. It writes nothing. Give the user the number of cuts, the length before and after, and the longest cuts. Wait for their yes, unless they already asked for the cut itself.
3. **Cut:** the same command with `cut`. It writes `VIDEO-cut.fcproj` and `VIDEO-cut.mp4` beside VIDEO, then checks every frame of the result against the plan. If the check fails, say so and don't hand over the video.
4. **Look** at a few pictures of the result, then give the user the paths of the video and the project.

## In a working folder

When the video has a working folder (`filmcraft-bookmarks`), give the **folder** instead of the video: `plan FOLDER`, then `cut FOLDER`. It cuts inside `project.fcproj`, makes no video, never cuts in an action, and leaves 0.8 s before each one for the cursor. It must be the first edit: a project already cut is refused. The project must be closed in the FilmCraft window.

## Settings

- `--keep`: seconds left of each pause (1 by default). Lower is faster to watch. The user decides.
- `--band`: protects captions that are part of the picture. The reading time is estimated from the width of the text, so a caption may keep a little more or less than it needs. Without it, a caption can disappear before it is read.

## Limits

- A spinner, an animation or a playing video counts as movement, so waiting in front of one is not cut.
- A blinking text cursor counts as still.
- Sound under -35 dB counts as silence. With loud background noise, nothing is cut.
- A variable frame rate is refused, with the command that makes a constant copy.
- The script never overwrites. To cut again with other settings, ask the user before removing the earlier `-cut` files: they may have edited the project in FilmCraft.

`python3 scripts/cut_pauses.py --check` tests it on invented videos.

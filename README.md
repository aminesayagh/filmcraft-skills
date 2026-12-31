# filmcraft-skills

Claude Code skills to edit videos in FilmCraft, the ArtCraft video editor. Scripts find what to change and drive FilmCraft through its MCP server; the result is a FilmCraft project the user can adjust.

Recording the screen is separate work: see `chrome-skills`.

## Skills

| Skill | What it does | State |
| -- | -- | -- |
| [filmcraft-cut-pauses](skills/filmcraft-cut-pauses/SKILL.md) | Shortens the parts of a screen recording where nothing moves and nobody speaks | Tried on copies of two real recordings without sound; sound tried on an invented video only |
| [filmcraft-bookmarks](skills/filmcraft-bookmarks/SKILL.md) | Makes the working folder of a video; adds, reads and searches its scenes, actions and waits, at their place after the cuts | Invented videos only |
| [filmcraft-cursor](skills/filmcraft-cursor/SKILL.md) | Draws a cursor around the actions of a recording made without one | Invented videos only |
| [filmcraft-export](skills/filmcraft-export/SKILL.md) | Exports numbered versions, each with its project | Invented videos only |

What a video shows, and why, is decided before: see `media-skills`.

## Install

```sh
./install.sh   # links each skill of skills/ into ~/.claude/skills; reports a name already taken there
./check.sh     # runs the self-checks, on invented videos
```

Needs Claude Code, Python 3 with NumPy, `ffmpeg`, and FilmCraft with `filmcraft-cli` in the path (tried with 0.21.1). Videos are not in this repository.

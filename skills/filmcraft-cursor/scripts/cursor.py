#!/usr/bin/env python3
"""Add a drawn cursor to a FilmCraft project, shown only around the actions that need one.

  cursor.py add FOLDER      from the bookmarks: arrives on target_box when the action starts, leaves after it ends.
                            Replaces the cursor added before, so run it again after any later cut
  cursor.py remove FOLDER   takes the cursor away
  cursor.py --check         self-check on an invented video

FOLDER is a working folder made by filmcraft-bookmarks.
"""
import json, os, re, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "../../filmcraft-bookmarks/scripts"))
from bookmarks import GESTURES, Project, TICKS, new, ramped

LEAD, MOVE, STAY, CHAIN = .8, .6, .4, 1.5  # seconds: shown before, moving, shown after, longest wait between two actions with the cursor still there
POINTED = (1, 2, 4)  # click, type, drag


def values(p):
    return [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?(?:e-?\d+)?", re.sub(r"Vec2", "", p["value"]))]


def untouched(clip, w, h):
    """The picture of this clip is not zoomed or moved."""
    m = next(e["params"] for e in clip["effects"] if e["effect"] == "motion")
    return not any(p["keyframes"] for p in m.values()) and values(m["scale"]) == [100] and values(m["rotation"]) == [0] and values(m["position"]) == [w / 2, h / 2]


def path(actions, fps, end, w, h):
    """[(first frame, last + 1, [(frame, x, y)])] from [(start, end, x, y)] in frames, in order."""
    f = lambda s: round(s * fps)
    groups = []
    for a in actions:
        if groups and a[0] - groups[-1][-1][1] <= f(CHAIN): groups[-1].append(a)
        else: groups.append([a])
    out = []
    for g in groups:
        a, b, x, y = g[0]
        first = max(0, a - f(LEAD), out[-1][1] if out else 0)
        # it comes from the side where there is room
        at = (first, x + w * .12 * (1 if x < w / 2 else -1), y + h * .16 * (1 if y < h / 2 else -1))
        keys = [at]
        for a, b, x, y in g:
            go = min(a, max(keys[-1][0], a - f(MOVE)))
            if go > keys[-1][0]: keys.append((go, *keys[-1][1:]))
            _, x0, y0 = keys[-1]
            for i in range(1, 7):  # slow, fast, slow
                k = i / 6; e = k * k * (3 - 2 * k); at = go + round((a - go) * k)
                if at > keys[-1][0]: keys.append((at, x0 + (x - x0) * e, y0 + (y - y0) * e))
            keys[-1] = (keys[-1][0], x, y)
            if b > keys[-1][0]: keys.append((b, x, y))
        last = min(end, g[-1][1] + f(STAY))
        if last > first: out.append((first, last, [k for k in keys if k[0] < last]))
    return out


def clear(p):
    cur = {i["item"] for i in p.items() if i["name"] == "cursor.png"}
    old = [c["clip"] for t in p.sequence()["video"] for c in t["items"] if c["item"] in cur]
    if old: p.fc.run("timeline.delete", clips=old)
    return next(iter(cur), None), len(old)


def add(folder):
    p = Project(folder)
    marks, clips = p.marks(), p.clips()
    if ramped(clips): sys.exit("a clip changes speed gradually: the cursor would be in the wrong place")
    item, _ = clear(p)
    s = p.sequence(); w, h = s["settings"]["width"], s["settings"]["height"]
    fps = s["settings"]["frame_rate"]["num"] / s["settings"]["frame_rate"]["den"]
    todo = []
    for m in marks:
        if m["type"] != 2 or m["gesture"] not in POINTED: continue
        now, why = p.now(m, clips), None
        c = now and next(c for c in clips if c["start"] / TICKS <= now[0][0] + 1e-6 < c["end"] / TICKS)
        if not now: why = "it was cut out"
        elif not m["target_box"]: why = "it has no target_box"
        elif m["result"] == 2: why = "it failed"
        elif not untouched(c, w, h): why = "the picture is zoomed or moved there: place the cursor by hand"
        if why: print(f"no cursor for {m['name']}: {why}"); continue
        x, y, bw, bh = m["target_box"]
        todo.append((round(now[0][0] * fps), round(now[-1][1] * fps), x + bw / 2, y + bh / 2))
    runs = path(sorted(todo), fps, s["durationFrames"], w, h)
    if runs:
        png = os.path.join(p.folder, "cursor.png")
        if not os.path.exists(png): shutil.copyfile(os.path.join(HERE, "../cursor.png"), png)  # yours to replace: 256 x 256, tip at the centre
        if item is None: item = p.fc.run("file.import", paths=[png])["items"][0]
        track = next((t["id"] for t in s["video"][1:] if not t["items"] and not t["locked"]), "new")
    for first, last, keys in runs:
        k = p.fc.run("timeline.place", item=item, track=track, frame=first, insert=False, duration={"frame": last - first})["clips"][0]
        track = next(t["id"] for t in p.sequence()["video"] if any(c["clip"] == k for c in t["items"]))
        p.fc.run("effects.setParam", clip=k, effect="motion", param="scale", value=30 * h / 1080)
        p.fc.run("effects.toggleAnimation", clip=k, effect="motion", param="position")
        for f, x, y in keys:
            p.fc.run("effects.setParam", clip=k, effect="motion", param="position", value=[x, y], time=round(f / fps * TICKS))
    p.save(); p.close()
    print(f"cursor on {len(todo)} actions, shown {len(runs)} times")


def check():
    import numpy as np
    with tempfile.TemporaryDirectory() as d:
        box = lambda x, y: [x - 20, y - 10, 40, 20]
        act = lambda i, n, a, b, x, y, r=1: dict(id=i, type=2, parent_id=None, name=n, start_ms=a, end_ms=b, result=r, gesture=1, target_box=box(x, y))
        marks = [act(1, "one", 2000, 2300, 500, 100), act(2, "two", 3000, 3300, 150, 250), act(3, "failed", 5000, 5200, 300, 300, 2), act(4, "three", 7000, 7300, 320, 180)]
        v, w, out = (os.path.join(d, n) for n in ("v.mp4", "w", "o.mp4"))
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=0x224466:s=640x360:r=30:d=10", "-pix_fmt", "yuv420p", "-metadata", "comment=" + json.dumps(marks), v], check=True)
        new(v, w); add(w); add(w)  # twice: the second replaces the first
        p = Project(w); assert sum(len(t["items"]) for t in p.sequence()["video"]) == 3
        p.fc.run("file.exportMedia", path=out, format="h264", bitrateMode="crf", crf=14, audio=False, wait=True)
        assert clear(p)[1] == 2; p.close()
        F = np.frombuffer(subprocess.check_output(["ffmpeg", "-v", "error", "-i", out, "-pix_fmt", "gray", "-f", "rawvideo", "-"]), np.uint8).reshape(-1, 360, 640)
        def tip(f):
            y, x = np.nonzero(np.abs(F[f].astype(int) - int(F[0][0, 0])) > 25)
            return (int(x.min()), int(y.min())) if len(x) else None
        near = lambda t, x, y: t and abs(t[0] - x) <= 3 and abs(t[1] - y) <= 3
        assert tip(30) is None and tip(40) and near(tip(61), 500, 100) and near(tip(91), 150, 250), [tip(f) for f in (30, 40, 61, 91)]
        assert tip(80) and tip(115) is None and tip(152) is None and near(tip(212), 320, 180) and tip(240) is None, [tip(f) for f in (80, 115, 152, 212, 240)]
    print("ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]: sys.exit(check())
    if len(sys.argv) != 3 or sys.argv[1] not in ("add", "remove"): sys.exit(__doc__)
    if sys.argv[1] == "add": sys.exit(add(sys.argv[2]))
    p = Project(sys.argv[2]); n = clear(p)[1]
    if n: p.save()
    p.close(); print(f"{n} cursor clips removed")

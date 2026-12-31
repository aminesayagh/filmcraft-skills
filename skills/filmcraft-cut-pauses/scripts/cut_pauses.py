#!/usr/bin/env python3
"""Shorten the pauses of a screen recording, cut in FilmCraft through its MCP server.

  cut_pauses.py plan VIDEO [--keep 1.0] [--band 0]   list the cuts and the new length; writes nothing
  cut_pauses.py cut  VIDEO [--keep 1.0] [--band 0]   same list, then writes beside VIDEO:
                                                     VIDEO-cut.fcproj (to adjust in FilmCraft) and VIDEO-cut.mp4
  cut_pauses.py plan|cut FOLDER [...]                a working folder of filmcraft-bookmarks: cuts inside its project,
                                                     and never in an action, nor just before it (the cursor arrives)
  cut_pauses.py --check                              self-check on an invented video

A pause is a still screen; when the video has sound, it must be silent too.
--keep  seconds left of each pause, half at each end.
--band  height in pixels of a caption strip drawn at the bottom of the picture (0: none).
        Each caption then stays long enough to be read, from the width of its text.
VIDEO is never changed, and an existing output is never overwritten.
"""
import argparse, glob, json, os, re, subprocess, sys, tempfile
from fractions import Fraction
import numpy as np

# ponytail: fixed thresholds, tuned on 1440x972 screen recordings; make them options if another kind of video needs it
MOVED = 60       # changed pixels between two frames; a blinking text caret stays under, a moving mouse goes over
SILENCE = "-35dB"
SHORTEST = 0.3   # seconds; a smaller cut is not worth a jump
BEFORE, AFTER = 0.8, 0.2  # seconds kept around an action: the cursor arrives, the result starts to show


def probe(video):
    r = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-of", "json", video]))["streams"]
    v = next((s for s in r if s["codec_type"] == "video"), None) or sys.exit(f"no picture in {video}")
    fps, nominal = Fraction(v["avg_frame_rate"]), Fraction(v["r_frame_rate"])
    if abs(fps - nominal) > nominal / 100:
        sys.exit(f"the frame rate varies ({float(fps):.2f} on average, {float(nominal):.2f} nominal): the cuts would drift. "
                 f"Make a constant copy first: ffmpeg -i VIDEO -vf fps=30 -c:v libx264 -crf 14 COPY.mp4")
    return v["width"], v["height"], nominal, any(s["codec_type"] == "audio" for s in r)


def frames(video, w, h, vf):
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", video, "-map", "0:v:0", "-vf", vf + "format=gray", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    while len(b := p.stdout.read(w * h)) == w * h:
        yield np.frombuffer(b, np.uint8).reshape(h, w)
    if p.wait():
        sys.exit(f"ffmpeg could not read {video}")


def changed(video, w, h):
    """For each frame, the number of pixels that differ from the frame before."""
    out = subprocess.check_output(["ffmpeg", "-v", "error", "-i", video, "-map", "0:v:0", "-vf",
        "format=gray,tblend=all_mode=difference,lutyuv=y='if(gt(val,30),255,0)',signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-",
        "-f", "null", "-"], text=True)
    n = {int(f): float(y) / 255 * w * h for f, y in re.findall(r"frame:(\d+).*?YAVG=([\d.e+-]+)", out, re.S)}
    return [n[i] for i in sorted(n)]


def loud(video, fps, n):
    err = subprocess.run(["ffmpeg", "-hide_banner", "-i", video, "-map", "0:a:0", "-af", f"silencedetect=n={SILENCE}:d=0.2", "-f", "null", "-"],
                         capture_output=True, text=True, check=True).stderr
    a = np.ones(n, bool)
    ends = re.findall(r"silence_end: ([\d.]+)", err)
    for i, s in enumerate(re.findall(r"silence_start: (-?[\d.]+)", err)):
        e = float(ends[i]) if i < len(ends) else n / fps
        a[max(0, int(np.ceil(float(s) * fps))):int(e * fps)] = False
    return a


def captions(video, w, h, band, fps):
    """[(first frame, last frame + 1, frames needed to read it)] from the strip at the bottom."""
    out, start, prev, need = [], 0, None, 0
    n = 0
    for n, f in enumerate(frames(video, w, band, f"crop={w}:{band}:0:{h - band},")):
        if prev is None or np.count_nonzero(np.abs(f.astype(int) - prev) > 30) > MOVED:
            if prev is not None:
                out.append((start, n, need))
            start, ink = n, np.abs(f.astype(int) - int(np.median(f))) > 60
            cols, rows = np.flatnonzero(ink.any(0)), np.flatnonzero(ink.any(1))
            # ponytail: one line of text, a letter about half as wide as the text is high; use a captions file when there is one
            letters = (cols[-1] - cols[0]) / (.53 * max(8, rows[-1] - rows[0])) if len(cols) else 0
            need = round((1 + letters / 17) * fps) if letters else 0  # 17 letters a second, plus the time to look down
        prev = f.astype(int)
    return out + [(start, n + 1, need)]


def plan(moves, sound, caps, fps, keep):
    """Frames to remove: [(first, last + 1)]."""
    n = len(sound)
    busy = np.zeros(n + 1, bool); busy[n] = True
    busy[:n] = sound
    for i, m in enumerate(moves[:n]):
        busy[i] |= m > MOVED
    for a, _, _ in caps:
        busy[a] = True
    stills, a = [], 0
    for i in np.flatnonzero(busy):
        stills.append((a, int(i))); a = int(i) + 1 if sound[min(i, n - 1)] else int(i)
    keep, least = round(keep * fps), SHORTEST * fps
    cuts = [[a, b, max(0, b - a - keep)] for a, b in stills]
    for a, b, need in caps:  # a caption loses at most what it has beyond its reading time
        mine = [c for c in cuts if a <= c[0] and c[1] <= b]
        total, room = sum(c[2] for c in mine), max(0, b - a - need)
        for c in mine:
            c[2] = int(c[2] * min(1, room / total)) if total else 0
    return [(a + (b - a - c) // 2, a + (b - a - c) // 2 + c) for a, b, c in cuts if c >= least]


def analyse(video, keep, band, actions=()):
    w, h, fps, has_sound = probe(video)
    if not 0 <= band < h:
        sys.exit(f"--band must be between 0 and the height of the picture ({h})")
    if keep < 0:
        sys.exit("--keep can't be negative")
    moves = changed(video, w, h)
    n = int(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", video], text=True).strip().strip(","))
    if len(moves) == n - 1:  # some ffmpeg versions give nothing for the first frame
        moves = [0] + moves
    if len(moves) != n:
        sys.exit(f"{n} frames in the file but {len(moves)} read: the file may be damaged")
    moves[0] = 0
    caps = captions(video, w, h, band, fps) if band else []
    busy = loud(video, float(fps), n) if has_sound else np.zeros(n, bool)
    for a, b in actions:  # seconds
        busy[max(0, int((a - BEFORE) * fps)):int((b + AFTER) * fps) + 1] = True
    cuts = plan(moves, busy, caps, float(fps), keep)
    return dict(w=w, h=h, fps=fps, sound=has_sound, n=n, cuts=cuts, caps=caps)


def kept(n, cuts):
    edges = [0] + [x for c in cuts for x in c] + [n]
    return [(a, b) for a, b in zip(edges[::2], edges[1::2]) if b > a]


def show(p):
    f, gone = float(p["fps"]), sum(b - a for a, b in p["cuts"])
    for i, (a, b) in enumerate(p["cuts"], 1):
        print(f"  {i:3}  {a / f:7.2f} s to {b / f:7.2f} s   -{(b - a) / f:.2f} s")
    print(f"{len(p['cuts'])} cuts, {p['n'] / f:.1f} s -> {(p['n'] - gone) / f:.1f} s; sound: {'yes' if p['sound'] else 'none'}"
          + (f"; {len(p['caps'])} captions protected" if p["caps"] else ""))


class FilmCraft:
    """A FilmCraft session without a window, driven through its MCP server."""

    def __init__(self):
        self.data = tempfile.TemporaryDirectory()
        self.p = subprocess.Popen(["filmcraft-cli", "mcp", "--data-dir", self.data.name], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        self.n = 0
        self.rpc("initialize", {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "filmcraft-cut-pauses", "version": "1"}})
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def send(self, m):
        self.p.stdin.write(json.dumps(m) + "\n"); self.p.stdin.flush()

    def rpc(self, method, params):
        self.n += 1
        self.send({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params})
        for line in self.p.stdout:
            if (m := json.loads(line)).get("id") == self.n:
                return m
        sys.exit("FilmCraft stopped")

    def run(self, id, **params):
        m = self.rpc("tools/call", {"name": "command_run", "arguments": {"id": id, "params": params}})
        r = m.get("result", {})
        text = "".join(c.get("text", "") for c in r.get("content", []))
        if "error" in m or r.get("isError"):
            sys.exit(f"FilmCraft refused {id}: {text or m.get('error')}")
        return json.loads(text) if text else None

    def close(self):
        self.p.stdin.close(); self.p.wait(30); self.data.cleanup()


def cut(video, p):
    base = os.path.splitext(video)[0] + "-cut"
    project, movie = base + ".fcproj", base + ".mp4"
    for f in (project, movie):
        if os.path.exists(f):
            sys.exit(f"already there, not overwritten: {f}")
    fc = FilmCraft()
    try:
        item = fc.run("file.import", paths=[video])["items"][0]
        fc.run("timeline.delete", clips=fc.run("file.newSequenceFromClip", items=[item])["clips"])
        place(fc, item, p)
        fc.run("file.saveAs", path=project)
        fc.run("file.exportMedia", path=movie, format="h264", bitrateMode="crf", crf=19, audio=p["sound"], wait=True)
    finally:
        fc.close()
    verify(video, movie, p)
    print(f"project: {project}\nvideo:   {movie}")


def place(fc, item, p):
    at = 0
    for a, b in kept(p["n"], p["cuts"]):
        fc.run("timeline.place", item=item, track="V1", frame=at, insert=False, sourceIn={"frame": a}, duration={"frame": b - a})
        at += b - a


def in_project(folder, do, keep, band):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../filmcraft-bookmarks/scripts"))
    from bookmarks import Project
    w = Project(folder)
    actions = [(m["start_ms"] / 1000, m["end_ms"] / 1000) for m in w.marks() if m["type"] == 2]
    p = analyse(glob.glob(os.path.join(glob.escape(w.folder), "original.*"))[0], keep, band, actions)
    show(p); print(f"{len(actions)} actions protected")
    if do == "cut" and p["cuts"]:
        clips = [c for t in w.sequence()["video"] for c in t["items"]]
        if len(clips) != 1 or clips[0]["durationFrames"] != p["n"] or clips[0]["speed"] != 1:
            sys.exit("the project is already edited: nothing changed. Cut the pauses first, before any other edit")
        w.fc.run("timeline.delete", clips=[clips[0]["clip"]])
        place(w.fc, w.item, p)
        got = [(round(c["sourceIn"] / 254016000000 * float(p["fps"])), c["durationFrames"]) for c in w.clips()]
        if got != [(a, b - a) for a, b in kept(p["n"], p["cuts"])]:
            sys.exit("check failed: the clips are not where they were planned. The project was not saved")
        w.save(); print(f"project: {w.path}")
    elif do == "cut": print("nothing to cut")
    w.close()


def verify(video, movie, p):
    """Every frame of the result must be the frame of VIDEO that the plan kept."""
    w, h = 480, 2 * round(480 * p["h"] / p["w"] / 2)
    want = (f for i, f in enumerate(frames(video, w, h, f"scale={w}:{h},")) if not any(a <= i < b for a, b in p["cuts"]))
    got, count, worst = frames(movie, w, h, f"scale={w}:{h},"), 0, 0
    for g in got:
        s = next(want, None)
        if s is None:
            sys.exit(f"check failed: {movie} has more frames than planned")
        worst, count = max(worst, float(np.abs(g.astype(int) - s).mean())), count + 1
    total = p["n"] - sum(b - a for a, b in p["cuts"])
    if count != total or worst > 5:
        sys.exit(f"check failed: {count} frames for {total} planned, largest difference {worst:.1f} of 255. Don't use {movie}")
    print(f"checked: {count} frames, each one the frame that was planned (largest average difference {worst:.1f} of 255)")


def check():
    with tempfile.TemporaryDirectory() as d:
        # A small square moves for 1 s, stops for 4 s, moves for 1 s. Same picture with a tone from 2 s to 4 s.
        x = "if(lt(t,1),t*100,if(lt(t,5),100,100+(t-5)*100))"
        pic = ["-f", "lavfi", "-i", "color=gray:s=640x360:r=30:d=6", "-f", "lavfi", "-i", "color=white:s=16x16:r=30:d=6"]
        tone = ["-f", "lavfi", "-i", "aevalsrc='if(between(t,2,4),0.5*sin(2*PI*440*t),0)':s=48000:d=6"]
        mute, talk = os.path.join(d, "mute.mp4"), os.path.join(d, "talk.mp4")
        for out, extra, maps in ((mute, [], []), (talk, tone, ["-map", "2:a", "-c:a", "aac"])):
            subprocess.run(["ffmpeg", "-v", "error", *pic, *extra, "-filter_complex", f"[0][1]overlay=x='{x}':y=100[v]", "-map", "[v]", *maps, "-pix_fmt", "yuv420p", out], check=True)
        p = analyse(mute, 1, 0)
        assert len(p["cuts"]) == 1 and abs(p["cuts"][0][1] - p["cuts"][0][0] - 90) <= 3, p["cuts"]
        cut(mute, p)
        q = analyse(talk, .5, 0)
        assert q["cuts"] and all(b <= 61 or a >= 119 for a, b in q["cuts"]), q["cuts"]  # never over the tone
        cut(talk, q)
        assert probe(talk[:-4] + "-cut.mp4")[3], "the sound was lost"
        # the same video in a working folder, with an action in the middle of the pause
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../filmcraft-bookmarks/scripts"))
        import bookmarks
        w = os.path.join(d, "work"); bookmarks.new(mute, w)
        b = bookmarks.Project(w); b.add(dict(id=1, type=2, name="click", start_ms=3000, end_ms=3200, result=1, gesture=1)); b.save(); b.close()
        in_project(w, "cut", .2, 0)
        b = bookmarks.Project(w); r = list(bookmarks.rows(b, b.marks()))[0]; clips = b.clips(); b.close()
        assert len(clips) == 3 and r["state"] == "whole" and r["now"][0][0] < 2.4, (r, len(clips))
        assert any(c["sourceIn"] / bookmarks.TICKS <= 2.2 and c["sourceOut"] / bookmarks.TICKS >= 3.4 for c in clips), "cut too close to the action"
        # a caption that needs 100 of its 120 frames loses 20 at most
        z = np.zeros(120, bool)
        assert sum(b - a for a, b in plan([0] * 120, z, [(0, 120, 100)], 30, 1)) == 20
        assert sum(b - a for a, b in plan([0] * 120, z, [], 30, 1)) == 90
    print("ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]:
        sys.exit(check())
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("do", choices=["plan", "cut"]); a.add_argument("video")
    a.add_argument("--keep", type=float, default=1.0); a.add_argument("--band", type=int, default=0)
    a = a.parse_args()
    video = os.path.abspath(a.video)
    if os.path.isdir(video):
        sys.exit(in_project(video, a.do, a.keep, a.band))
    if not os.path.isfile(video):
        sys.exit(f"no such file: {video}")
    p = analyse(video, a.keep, a.band)
    show(p)
    if a.do == "cut":
        cut(video, p) if p["cuts"] else print("nothing to cut")

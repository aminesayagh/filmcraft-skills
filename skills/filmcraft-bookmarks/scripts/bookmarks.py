#!/usr/bin/env python3
"""The working folder of a video, and its bookmarks (scenes, actions, waits).

  bookmarks.py new VIDEO FOLDER          FOLDER/original.* (read-only copy) and FOLDER/project.fcproj, with the
                                         bookmarks VIDEO holds in its "comment" field, if any
  bookmarks.py read FOLDER [--json]      every bookmark: its time in the original, and its time now, after the edits
  bookmarks.py search FOLDER [--text T] [--type scene|action|wait] [--scene ID] [--result ok|failed] [--gesture G] [--json]
  bookmarks.py add FOLDER --type T --name N --start MS --end MS [--scene ID] [--result R] [--gesture G] [--box X,Y,W,H]
                                         times are in the original, in milliseconds
  bookmarks.py --check                   self-check on an invented video

A bookmark is a FilmCraft marker on the original footage, so it survives every cut; its time now is always calculated.
"""
import argparse, glob, json, os, re, shutil, subprocess, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../filmcraft-cut-pauses/scripts"))
from cut_pauses import FilmCraft, probe

TICKS = 254016000000  # one second in FilmCraft
TYPES = {1: "scene", 2: "action", 3: "wait"}
RESULTS = {1: "ok", 2: "failed"}
GESTURES = {1: "click", 2: "type", 3: "scroll", 4: "drag", 5: "key"}
EXTRA = ("id", "type", "parent_id", "result", "gesture", "target_box")  # kept in the marker's comment


def number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def problems(marks, length_ms):
    """What is wrong in a list of bookmarks, in words."""
    if not isinstance(marks, list) or not all(isinstance(m, dict) for m in marks):
        return ["the bookmarks are not a list of objects"]
    out, ids = [], [m.get("id") for m in marks]
    scenes = [m.get("id") for m in marks if m.get("type") == 1]
    for m in marks:
        who = f"bookmark {m.get('id')} ({m.get('name')})"
        if m.get("id") is None or ids.count(m["id"]) > 1: out.append(f"{who}: the id is missing or used twice")
        if not isinstance(m.get("name"), str) or not m["name"].strip(): out.append(f"{who}: no name")
        if m.get("type") not in TYPES: out.append(f"{who}: unknown type {m.get('type')}")
        if m.get("result") not in RESULTS: out.append(f"{who}: unknown result {m.get('result')}")
        if m.get("gesture") is not None and m["gesture"] not in GESTURES: out.append(f"{who}: unknown gesture {m['gesture']}")
        if m.get("parent_id") is not None and m["parent_id"] not in scenes: out.append(f"{who}: parent {m['parent_id']} is not a scene")
        a, b = m.get("start_ms"), m.get("end_ms")
        if not (number(a) and number(b) and 0 <= a <= b <= length_ms + 50): out.append(f"{who}: times {a} to {b} don't fit in {length_ms:.0f} ms")
        box = m.get("target_box")
        if box is not None and not (isinstance(box, list) and len(box) == 4 and all(map(number, box))): out.append(f"{who}: target_box must be [x, y, width, height]")
    return out


class Project:
    def __init__(self, folder):
        self.folder = os.path.abspath(folder)
        self.path = os.path.join(self.folder, "project.fcproj")
        if not os.path.isfile(self.path):
            sys.exit(f"no project.fcproj in {self.folder}: make the working folder first (bookmarks.py new)")
        self.fc = FilmCraft()
        if self.fc.run("file.open", path=self.path).get("missingMedia"):
            sys.exit(f"the project can't find one of its files: is the original still in {self.folder}?")
        self.item = next((i["item"] for i in self.items() if i["name"].startswith("original.") and i["type"] != "Sequence"), None)
        if self.item is None:
            sys.exit("original.* is not in the project any more")

    def look(self, tool):
        return json.loads(self.fc.rpc("tools/call", {"name": tool, "arguments": {}})["result"]["content"][0]["text"])

    def items(self):
        todo, out = [self.look("project_inspect")["root"]], []
        while todo:
            n = todo.pop()
            todo += n.get("children", [])
            if "item" in n: out.append(n)
        return out

    def sequence(self):
        return self.look("sequence_inspect")

    def marks(self):
        self.fc.run("source.open", item=self.item)
        s = self.fc.run("source.inspect")
        self.length, self.fps = s["end"] / TICKS, s["fps"]
        out = []
        for m in s["markers"]:
            try: extra = json.loads(m["comment"])
            except ValueError: extra = None
            extra = extra if isinstance(extra, dict) else {}  # a marker the user made by hand in FilmCraft
            a = m["start"] / TICKS * 1000
            out.append({**{k: extra.get(k) for k in EXTRA}, "name": m["name"], "start_ms": round(a), "end_ms": round(a + m["duration"] / TICKS * 1000)})
        return sorted(out, key=lambda m: (m["start_ms"], m["type"] or 9))

    def add(self, m):
        self.fc.run("source.open", item=self.item)
        fps = self.fc.run("source.inspect")["fps"]
        self.fc.run("markers.add", target="source", time=round(m["start_ms"] * TICKS / 1000), name=m["name"],
                    durationFrames=-int(-(m["end_ms"] - m["start_ms"]) * fps // 1000), comment=json.dumps({k: m.get(k) for k in EXTRA}))

    def clips(self):
        return [c for t in self.sequence()["video"] for c in t["items"] if c["item"] == self.item and c["enabled"]]

    def now(self, m, clips):
        """Where a bookmark is in the edited video: [(start, end)] in seconds, one per piece; empty when it was cut out."""
        a, b, out = m["start_ms"] / 1000, max(m["end_ms"], m["start_ms"] + 1) / 1000, []
        for c in clips:
            i, o = c["sourceIn"] / TICKS, c["sourceOut"] / TICKS
            if (lo := max(a, i)) < (hi := min(b, o)):
                at, sp = c["start"] / TICKS, abs(c["speed"])
                out.append((at + (o - hi) / sp, at + (o - lo) / sp) if c["reverse"] else (at + (lo - i) / sp, at + (hi - i) / sp))
        return sorted(out)

    def save(self):
        shutil.copy2(self.path, self.path + ".bak")  # the state before this command
        self.fc.run("file.saveAs", path=self.path)

    def close(self):
        self.fc.close()


def ramped(clips):
    return any(p["keyframes"] for c in clips for e in c["effects"] if e["effect"] == "time_remap" for p in e["params"].values())


def new(video, folder):
    video, folder = os.path.abspath(video), os.path.abspath(folder)
    if os.path.exists(folder) and os.listdir(folder):
        sys.exit(f"not empty, nothing written: {folder}")
    _, _, fps, _ = probe(video)
    f = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_format", "-of", "json", video]))["format"]
    text, marks = {k.lower(): v for k, v in f.get("tags", {}).items()}.get("comment", ""), []
    if text.lstrip().startswith("["):
        try: marks = json.loads(text)
        except ValueError: sys.exit("the bookmarks in this video can't be read: they are damaged")
        if bad := problems(marks, float(f["duration"]) * 1000):
            sys.exit("the bookmarks in this video are not right:\n  " + "\n  ".join(bad))
    os.makedirs(os.path.join(folder, "exports"), exist_ok=True)
    original = os.path.join(folder, "original" + os.path.splitext(video)[1].lower())
    shutil.copyfile(video, original); os.chmod(original, 0o444)
    fc = FilmCraft()
    item = fc.run("file.import", paths=[original])["items"][0]
    fc.run("file.newSequenceFromClip", items=[item])
    fc.run("file.saveAs", path=os.path.join(folder, "project.fcproj")); fc.close()
    p = Project(folder)
    for m in marks: p.add(m)
    if marks: p.save()
    p.close()
    print(f"working folder: {folder}\nproject: {p.path}\n{len(marks)} bookmarks" + ("" if marks else ": this video holds none, add them with `add`"))


def rows(p, marks):
    clips = p.clips()
    if ramped(clips): print("warning: a clip changes speed gradually; the times now are not reliable on it", file=sys.stderr)
    for m in marks:
        w = p.now(m, clips); gone = (max(m["end_ms"], m["start_ms"] + 1) - m["start_ms"]) / 1000
        whole = w and not ramped(clips) and any(c["sourceIn"] / TICKS <= m["start_ms"] / 1000 + 1e-3 and c["sourceOut"] / TICKS >= m["start_ms"] / 1000 + gone - 1 / p.fps - 1e-3 for c in clips)
        yield {**m, "now": [[round(a, 3), round(b, 3)] for a, b in w], "state": "removed" if not w else "whole" if whole else "shortened"}


def show(rs, as_json):
    if as_json: return print(json.dumps(rs, ensure_ascii=False, indent=1))
    for r in rs:
        now = f"{r['now'][0][0]:7.2f} to {r['now'][-1][1]:7.2f} s" if r["now"] else "        -         "
        print(f"{str(r['id'] or '-'):>4}  {TYPES.get(r['type'], 'marker'):7} {'   ' if r['parent_id'] else ''}{r['name'][:40]:40}  original {r['start_ms'] / 1000:7.2f} to {r['end_ms'] / 1000:7.2f} s   now {now}  {r['state']}"
              + (f"  {GESTURES[r['gesture']]}" if r["gesture"] in GESTURES else "") + ("  FAILED" if r["result"] == 2 else ""))
    print(f"{len(rs)} bookmarks")


def check():
    with tempfile.TemporaryDirectory() as d:
        v, box = os.path.join(d, "v.mp4"), [10, 20, 100, 40]
        marks = [dict(id=1, type=1, parent_id=None, name="Sign in", start_ms=0, end_ms=9000, result=1, gesture=None, target_box=None),
                 dict(id=2, type=2, parent_id=1, name="Click é = ; #", start_ms=2000, end_ms=2500, result=1, gesture=1, target_box=box),
                 dict(id=3, type=2, parent_id=1, name="Wrong try", start_ms=5000, end_ms=5200, result=2, gesture=1, target_box=box),
                 dict(id=4, type=3, parent_id=1, name="Loading", start_ms=8000, end_ms=9000, result=1, gesture=None, target_box=None)]
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=320x180:r=30:d=12", "-pix_fmt", "yuv420p", "-metadata", "comment=" + json.dumps(marks), v], check=True)
        w = os.path.join(d, "work"); new(v, w)
        p = Project(w); got = p.marks()
        assert sorted(got, key=lambda m: m["id"]) == marks, got
        # cut 4 s to 7 s, and play what follows at double speed
        clip = p.clips()[0]["clip"]
        p.fc.run("timeline.delete", clips=[clip])
        p.fc.run("timeline.place", item=p.item, track="V1", frame=0, insert=False, sourceIn={"frame": 0}, duration={"frame": 120})
        c = p.fc.run("timeline.place", item=p.item, track="V1", frame=120, insert=False, sourceIn={"frame": 210}, duration={"frame": 150})["clips"]
        p.fc.run("clip.speedDuration", clips=c, speed=200); p.save(); p.close()
        assert not os.access(os.path.join(w, "original.mp4"), os.W_OK) or os.geteuid() == 0
        shutil.move(w, w + "2"); p = Project(w + "2")  # the folder can be moved
        r = {x["id"]: x for x in rows(p, p.marks())}; p.close()
        assert r[2]["now"] == [[2, 2.5]] and r[2]["state"] == "whole", r[2]
        assert r[3]["now"] == [] and r[3]["state"] == "removed", r[3]
        assert r[4]["now"] == [[4.5, 5]] and r[4]["state"] == "whole", r[4]
        assert r[1]["state"] == "shortened", r[1]
        assert problems([dict(marks[1], parent_id=9)], 12000) and problems([dict(marks[1], end_ms=99999)], 12000)
    print("ok")


def pick(d):
    return lambda v: next((k for k, n in d.items() if n == v), None) or sys.exit(f"{v}: choose one of {', '.join(d.values())}")


if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]: sys.exit(check())
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = a.add_subparsers(dest="do", required=True)
    x = s.add_parser("new"); x.add_argument("video"); x.add_argument("folder")
    x = s.add_parser("read"); x.add_argument("folder"); x.add_argument("--json", action="store_true")
    x = s.add_parser("search"); x.add_argument("folder"); x.add_argument("--text"); x.add_argument("--scene", type=int); x.add_argument("--json", action="store_true")
    y = s.add_parser("add"); y.add_argument("folder"); y.add_argument("--name", required=True); y.add_argument("--scene", type=int)
    y.add_argument("--start", type=int, required=True); y.add_argument("--end", type=int, required=True)
    y.add_argument("--box", type=lambda v: [float(n) for n in v.split(",")])
    for q in (x, y):
        q.add_argument("--type", type=pick(TYPES), required=q is y); q.add_argument("--gesture", type=pick(GESTURES))
        q.add_argument("--result", type=pick(RESULTS), default=1 if q is y else None)
    a = a.parse_args()
    if a.do == "new": sys.exit(new(a.video, a.folder))
    p = Project(a.folder); marks = p.marks()
    if a.do == "add":
        m = dict(id=max([m["id"] or 0 for m in marks], default=0) + 1, type=a.type, parent_id=a.scene, name=a.name, start_ms=a.start, end_ms=a.end, result=a.result, gesture=a.gesture, target_box=a.box)
        if bad := problems([k for k in marks if k["id"]] + [m], p.length * 1000): sys.exit("not added:\n  " + "\n  ".join(bad))
        p.add(m); p.save(); show([r for r in rows(p, p.marks()) if r["id"] == m["id"]], False)
    else:
        if a.do == "search":
            marks = [m for m in marks if (not a.text or a.text.lower() in m["name"].lower()) and a.type in (None, m["type"]) and a.gesture in (None, m["gesture"])
                     and a.result in (None, m["result"]) and (a.scene is None or a.scene in (m["id"], m["parent_id"]))]
        show(list(rows(p, marks)), a.json)
    p.close()

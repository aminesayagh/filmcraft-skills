#!/usr/bin/env python3
"""Export the next version of a working folder: exports/vN.mp4, and exports/vN.fcproj, the project that made it.

  export.py FOLDER     never overwrites; the video holds no bookmarks
  export.py --check    self-check on an invented video
"""
import json, os, re, subprocess, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../filmcraft-bookmarks/scripts"))
from bookmarks import Project, new


def export(folder):
    p = Project(folder); s = p.sequence()
    if not s["durationFrames"]: sys.exit("the project is empty")
    out = os.path.join(p.folder, "exports"); os.makedirs(out, exist_ok=True)
    n = 1 + max([int(m[1]) for f in os.listdir(out) if (m := re.fullmatch(r"v(\d+)\.(mp4|fcproj)", f))], default=0)
    movie, project, part = (os.path.join(out, f"v{n}{e}") for e in (".mp4", ".fcproj", ".part.mp4"))
    if os.path.exists(part): os.remove(part)  # left by an export that stopped
    sound = any(t["items"] for t in s["audio"])
    p.fc.run("file.exportMedia", path=part, format="h264", bitrateMode="crf", crf=18, audio=sound, wait=True)
    r = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-count_packets", "-show_streams", "-show_format", "-of", "json", part]))
    v = next(x for x in r["streams"] if x["codec_type"] == "video")
    want = (s["durationFrames"], s["settings"]["width"], s["settings"]["height"])
    got = (int(v["nb_read_packets"]), v["width"], v["height"])
    if got != want or "comment" in {k.lower() for k in r["format"].get("tags", {})}:
        sys.exit(f"check failed: {got} (pictures, width, height) for {want} planned, or bookmarks left inside. Not kept as a version: {part}")
    p.fc.run("file.saveAs", path=project)  # by FilmCraft and not a file copy: it corrects the links to the videos
    p.close(); os.rename(part, movie)
    print(f"version {n}: {movie}\nits project: {project}\n{got[0]} pictures, {v['width']}x{v['height']}, {float(r['format']['duration']):.1f} s, {os.path.getsize(movie) / 1e6:.1f} MB, sound: {'yes' if sound else 'none'}")


def check():
    with tempfile.TemporaryDirectory() as d:
        v, w = os.path.join(d, "v.mp4"), os.path.join(d, "w")
        mark = [dict(id=1, type=1, parent_id=None, name="secret", start_ms=0, end_ms=1000, result=1)]
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=320x180:r=30:d=2", "-pix_fmt", "yuv420p", "-metadata", "comment=" + json.dumps(mark), v], check=True)
        new(v, w); before = open(w + "/project.fcproj").read(); export(w); one = open(w + "/exports/v1.mp4", "rb").read(); export(w)
        assert sorted(os.listdir(w + "/exports")) == ["v1.fcproj", "v1.mp4", "v2.fcproj", "v2.mp4"]
        assert open(w + "/exports/v1.mp4", "rb").read() == one and b"secret" not in one and open(w + "/project.fcproj").read() == before
        from cut_pauses import FilmCraft
        fc = FilmCraft(); assert not fc.run("file.open", path=w + "/exports/v2.fcproj").get("missingMedia"); fc.close()
    print("ok")


if __name__ == "__main__":
    if len(sys.argv) != 2: sys.exit(__doc__)
    check() if sys.argv[1] == "--check" else export(sys.argv[1])

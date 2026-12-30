"""Joins the scene clips and the transitions into one 1080p film, with the book's
border strips fixed at the top and the bottom.

    python3 join.py <folder> out.mp4

<folder>/clip/ holds s0..s18.mp4 (scenes), t1..t18.mp4 (transitions, or the takes
named in <folder>/picks.json); <folder>/top.png and bot.png are the strips
(1920x66 and 1920x72). Seams dissolve over 5 frames. Every scene has its own
vertical shift, and a transition glides from one shift to the next.
"""
import json, os, subprocess, sys
import numpy as np
from PIL import Image

W, H, VH, TOP, OV, LAST = 1920, 1080, 942, 66, 5, 18
# how far each picture moves up behind the strips (share of its height), cover..p18.
# p17 is 0 on purpose: the crop at the bottom hides the feet.
SHIFT = [.06, .07, .06, .03, .128, .07, 0, .06, .02, .075, .05, .06, .07, .128, .07, .10, .09, 0, .09]
Y = [max(0, min(138, round(t * 1086) - 3)) for t in SHIFT]

os.chdir(sys.argv[1]); OUT = sys.argv[2]
top, bot = (np.array(Image.open(f).convert("RGB")) for f in ("top.png", "bot.png"))
picks = json.load(open("picks.json")) if os.path.exists("picks.json") else {}
seq = [("clip/s0.mp4", Y[0], Y[0])]
for i in range(1, LAST + 1):
    seq += [(f"clip/{picks.get(str(i), f't{i}')}.mp4", Y[i - 1], Y[i]), (f"clip/s{i}.mp4", Y[i], Y[i])]


def frames(p, y0, y1):
    s = r"min(max((t-1.0)/1.6\,0)\,1)"
    y = f"{y0}+({y1 - y0})*({s})*({s})*(3-2*({s}))"
    q = subprocess.Popen(["ffmpeg", "-v", "error", "-i", p, "-vf",
                          f"fps=24,scale={W}:{H}:flags=lanczos,crop={W}:{VH}:0:'{y}'",
                          "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    while len(d := q.stdout.read(W * VH * 3)) == W * VH * 3:
        yield np.frombuffer(d, np.uint8).reshape(VH, W, 3)


enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                        "-r", "24", "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                        "-maxrate", "2600k", "-bufsize", "5200k", "-pix_fmt", "yuv420p", "-color_primaries", "bt709",
                        "-color_trc", "bt709", "-colorspace", "bt709", "-movflags", "+faststart", OUT],
                       stdin=subprocess.PIPE)
F = np.zeros((H, W, 3), np.uint8)
F[:TOP], F[TOP + VH:] = top, bot
n = 0


def out(v, g=1.0):
    global n
    F[TOP:TOP + VH] = v
    g = min(g, (n + 1) / 18)  # fade in
    enc.stdin.write((F if g >= 1 else (F * g).astype(np.uint8)).tobytes())
    n += 1


tail, marks = [], []
for p, y0, y1 in seq:
    marks.append([p, round(n / 24, 2)])
    buf = []
    for j, f in enumerate(frames(p, y0, y1)):
        if j < len(tail):
            w = (j + 1) / (len(tail) + 1)
            f = (tail[j] * (1 - w) + f * w + .5).astype(np.uint8)
        buf.append(f)
        if len(buf) > OV:
            out(buf.pop(0))
    tail = buf
for f in tail:
    out(f)
for k in range(48):  # hold the last picture and fade out
    out(tail[-1], max(0, min(1, (47 - k) / 36)))
enc.stdin.close(); enc.wait()
json.dump(marks, open(OUT + ".marks.json", "w"))
print(n / 24, "seconds")

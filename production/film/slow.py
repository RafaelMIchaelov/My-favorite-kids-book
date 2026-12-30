"""Slow a clip down gently and let it settle at the end, so a page lasts as long as its narration.

usage: slow.py clip.mp4 out.mp4 --end 5.9 --length 8 [--ease 2.4] [--twos 0|1]

--end     last second of the clip that may be shown (everything after it is dropped)
--length  how long the page should last
--ease    how many seconds of the clip, counted back from --end, slow down to a rest
--twos    for a figure that moves on every second frame: keep only the even (0) or odd (1) frames, then fill in between

The in-between frames are computed locally by ffmpeg (free). They come out slightly softer than real frames,
so each frame is then sharpened just enough to match its neighbours; without that the painted texture flickers.
"""
import argparse, subprocess
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image, ImageFilter

p = argparse.ArgumentParser()
p.add_argument('clip'); p.add_argument('out')
p.add_argument('--end', type=float, required=True); p.add_argument('--length', type=float, required=True)
p.add_argument('--ease', type=float, default=2.4); p.add_argument('--twos', type=int, choices=(0, 1))
a = p.parse_args()

W, H = map(int, subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height',
                                '-of', 'csv=p=0:s=x', a.clip], capture_output=True, text=True, check=True).stdout.strip().split('x'))
# clip time T -> page time: steady at first, then stretched more and more over the last --ease seconds
steady = 1 + 0.72 * (a.length / a.end - 1)
bend = (a.length - steady * a.end) / a.ease ** 3
remap = f"setpts='({steady}*T+{bend}*pow(max(T-{a.end - a.ease},0),3))/TB'"
pick = '' if a.twos is None else f"select='eq(mod(n,2),{a.twos})+eq(n,0)',"
between = 'minterpolate=fps=24:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1:scd=none'
raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', a.clip, '-map', '0:v:0', '-vf',
                      f'trim=0:{a.end + 0.13},{pick}{remap},{between},trim=0:{a.length}',
                      '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'], capture_output=True, check=True).stdout
frames = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)


def detail(x):
    g = x.astype(np.float32).mean(2)
    return (g[1:-1, 1:-1] * 4 - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:]).std()


with ThreadPoolExecutor(4) as pool:
    d = np.array(list(pool.map(detail, frames)))
    near = np.array([d[max(0, i - 4):i + 5].max() for i in range(len(d))])
    goal = np.convolve(np.pad(near, 6, mode='edge'), np.ones(13) / 13, mode='valid')

    def match(i):
        im = Image.fromarray(frames[i]); soft = np.asarray(im.filter(ImageFilter.GaussianBlur(1.1)), np.float32); x = frames[i].astype(np.float32)
        lo, hi, best = 0.0, 1.6, x
        if d[i] < goal[i] * 0.985:
            for _ in range(6):
                k = (lo + hi) / 2; best = np.clip(x + k * (x - soft), 0, 255)
                lo, hi = (k, hi) if detail(best) < goal[i] else (lo, k)
        return best.round().astype(np.uint8)
    done = list(pool.map(match, range(len(frames))))
    e = np.array(list(pool.map(detail, done)))

enc = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', '24', '-i', '-',
                        '-c:v', 'libx264', '-preset', 'fast', '-crf', '12', '-pix_fmt', 'yuv420p', a.out], stdin=subprocess.PIPE)
for f in done: enc.stdin.write(f.tobytes())
enc.stdin.close(); enc.wait()
jump = lambda s: 100 * np.mean(np.abs(np.diff(s)) / s[:-1])
print(f'{a.out}: {len(done)} frames, {len(done) / 24:.2f} s; sharpness jump between neighbours {jump(d):.1f}% -> {jump(e):.1f}%')

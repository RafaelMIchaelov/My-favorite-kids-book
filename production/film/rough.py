"""Rough cut: the whole film from the still pictures, to judge the flow and the timing before anything is paid for.

Every page moves slowly inside its own picture. Between two pages a piece of the next picture comes in like torn
painted paper, covers everything, and the camera pulls back from it into the new scene. Finished clips are used as they are.
Runs locally with Pillow, numpy and ffmpeg; nothing here spends credits.

usage: rough.py timeline.json out.mp4 [--audio song.mp3] [--gain 0] [--range 0 30] [--crf 22] [--smooth]

timeline.json: {"pages": [{"id", "picture", "crop": [top, bottom] or null, "start", "end",
                           "shots": [[[x, y, w], [x, y, w], share], ...],      windows in pixels of the (cropped) picture
                           "enter": {"direction", "spot": [x, y, w], "origin": [x, y]} or null,   (origin: only for "toward us")
                           "clip": "file.mp4" or null}],
                "labels": [{"png", "start", "end"}]}                           transparent 1280x720 pictures laid on top
"""
import argparse, json, math, os, subprocess, sys, tempfile
from functools import lru_cache
from multiprocessing import Pool
import numpy as np
from PIL import Image

W, H, FPS = 1280, 720, 24
COVER, HOLD, PULL = 1.05, 0.12, 1.7          # seconds: the paper comes in, stays, the camera pulls back
PAPER = np.array([246, 236, 214], np.float32)

p = argparse.ArgumentParser()
p.add_argument('timeline'); p.add_argument('out'); p.add_argument('--audio'); p.add_argument('--gain', type=float, default=0)
p.add_argument('--range', nargs=2, type=float); p.add_argument('--crf', type=int, default=22); p.add_argument('--smooth', action='store_true', help='calm the paper grain, for a small file')
a = p.parse_args()
T = json.load(open(a.timeline)); PAGES = T['pages']; END = PAGES[-1]['end']
TMP = tempfile.mkdtemp()


def ease(x): x = min(max(x, 0.), 1.); return x * x * (3 - 2 * x)
def soft(x): x = min(max(x, 0.), 1.); return .5 - .5 * math.cos(math.pi * x)


def between(A, B, e):
    """Window between A and B. The zoom is even to the eye, and the point both windows share stays in place."""
    (ax, ay, aw), (bx, by, bw) = A, B
    if abs(aw - bw) < 1: return [ax + (bx - ax) * e, ay + (by - ay) * e, aw + (bw - aw) * e]
    w = aw * (bw / aw) ** e; k = (w - aw) / (bw - aw)
    return [ax + (bx - ax) * k, ay + (by - ay) * k, w]


@lru_cache(4)
def picture(i):
    g = PAGES[i]; im = Image.open(g['picture']).convert('RGB')
    return im.crop((0, g['crop'][0], im.width, g['crop'][1])) if g.get('crop') else im


@lru_cache(2)
def last_frame(i): return Image.open(f"{PAGES[i]['dir']}/{PAGES[i]['frames']:04d}.jpg").convert('RGB')


@lru_cache(2)
def wider(i):
    """The picture with mirrored borders, so that a window near its edge never looks outside."""
    im = picture(i); m = min(im.width, im.height) // 2
    return Image.fromarray(np.pad(np.asarray(im), ((m, m), (m, m), (0, 0)), 'reflect')), m


def view(i, win):
    im = picture(i); x, y, w = win; w = min(w, im.width, im.height * 16 / 9); h = w * 9 / 16
    x = min(max(x, w / 2), im.width - w / 2); y = min(max(y, h / 2), im.height - h / 2)
    return np.asarray(im.resize((W, H), Image.BICUBIC, box=(x - w / 2, y - h / 2, x + w / 2, y + h / 2)), np.float32)


def shot(i, k, u, n, lead):
    """Shot k of page i, u seconds after it began, n seconds long. The slow move waits `lead` seconds."""
    A, B, _ = PAGES[i]['shots'][k]; win = between(A, B, soft((u - lead) / max(n - lead, .1))); e = PAGES[i].get('enter')
    if e and lead and u < HOLD + PULL: win = between(e['spot'], win, ease((u - HOLD) / PULL))
    return view(i, win)


def page(i, t):
    """Page i at film time t (also a little before its start or after its end)."""
    g = PAGES[i]; u, L = t - g['start'], g['end'] - g['start']; e = g.get('enter'); C = g.get('frames', 0) / FPS
    if u < C:                                                         # a finished clip; the pull-back at its beginning looks into the moving picture
        im = Image.open(f"{g['dir']}/{min(max(int(u * FPS), 0), g['frames'] - 1) + 1:04d}.jpg").convert('RGB')
        if e and u < HOLD + PULL:
            pic = picture(i); full = [pic.width / 2, pic.height / 2, pic.width]; x, y, w = between(e['spot'], full, ease((u - HOLD) / PULL)); q = W / pic.width
            x, y, w = x * q, (y - pic.height / 2) * q + H / 2, w * q; h = w * 9 / 16
            x, y = min(max(x, w / 2), W - w / 2), min(max(y, h / 2), H - h / 2); im = im.resize((W, H), Image.BICUBIC, box=(x - w / 2, y - h / 2, x + w / 2, y + h / 2))
        return np.asarray(im, np.float32)
    if C:                                                             # after the clip: its last picture stays, with a very slow move, until the next page
        x, y, w = between([W / 2, H / 2, W], [W / 2 + 12, H / 2 + 14, W * .93], soft((u - C) / max(L - C, 4))); h = w * 9 / 16
        return np.asarray(last_frame(i).resize((W, H), Image.BICUBIC, box=(x - w / 2, y - h / 2, x + w / 2, y + h / 2)), np.float32)
    shots = g['shots']; at, rest = 0, L; F = .45                      # F: half of the soft change between two shots
    for k, s in enumerate(shots):
        n = rest * s[2]; lead = PULL * .62 if e and k == 0 else 0
        if u < at + n or k == len(shots) - 1:
            out = shot(i, k, u - at, n, lead)
            if k < len(shots) - 1 and u > at + n - F:
                m = .5 * ease((u - at - n + F) / F); out = out * (1 - m) + shot(i, k + 1, u - at - n, rest * shots[k + 1][2], 0) * m
            elif k and u < at + F:
                m = .5 + .5 * ease((u - at) / F)
                out = out * m + shot(i, k - 1, u - at + rest * shots[k - 1][2], rest * shots[k - 1][2], PULL * .62 if e and k == 1 else 0) * (1 - m)
            return out
        at += n


def rough_line(n, seed):
    """An uneven, hand-torn line: 0..1 over n pixels, joined at its ends so that it also works around a circle."""
    r = np.random.default_rng(seed); x = np.linspace(0, 2 * np.pi, n, endpoint=False); y = np.zeros(n)
    for f, s in ((2, 1.), (3, .8), (5, .55), (9, .3), (17, .16), (41, .07), (97, .04), (173, .025)): y += s * np.sin(f * x + r.uniform(0, 6.28))
    return ((y - y.min()) / (y.max() - y.min())).astype(np.float32)


YY, XX = np.mgrid[0:H, 0:W].astype(np.float32)
GRAIN = np.random.default_rng(3).normal(0, 1, (H, W)).astype(np.float32)


def lay(under, over, d):
    """Paper `over` on `under`; d = distance inside the paper in pixels (negative = outside). Pale torn rim, soft shadow."""
    al = np.clip(d + .5, 0, 1)[..., None]
    rim = (np.clip(1 - (d + GRAIN * 1.3) / 7, 0, 1) * .85)[..., None]
    sh = (.42 * np.exp(np.minimum(d, 0) / 17))[..., None]
    return under * (1 - sh) * (1 - al) + (over * (1 - rim) + PAPER * rim) * al


def moved(P, x, y):
    """The picture shifted by whole pixels; what comes in from outside is empty (and never shown)."""
    x, y = max(-W, min(W, round(x))), max(-H, min(H, round(y))); q = np.zeros_like(P)
    q[max(y, 0):H + min(y, 0), max(x, 0):W + min(x, 0)] = P[max(-y, 0):H - max(y, 0), max(-x, 0):W - max(x, 0)]
    return q


def covered(i, t, under):
    """The next page's piece of painted paper coming in over the picture `under`."""
    g = PAGES[i]['enter']; e = soft((t - PAGES[i]['start'] + COVER) / COVER); way = g['direction']
    P = view(i, g['spot']); amp = 74
    if way == 'toward us':                                            # a torn round piece that grows from `origin` until it is everything
        s = .05 + 1.0 * e ** 1.6; q = g['spot'][2] / W / s; im, m = wider(i); x, y = g['spot'][0] + m, g['spot'][1] + m
        ox, oy = g.get('origin', [W / 2, H / 2]); cx, cy = ox + (W / 2 - ox) * ease(e * 1.2), oy + (H / 2 - oy) * ease(e * 1.2)
        big = np.asarray(im.transform((W, H), Image.AFFINE, (q, 0, x - cx * q, 0, q, y - cy * q), Image.BICUBIC), np.float32)
        dx, dy = XX - cx, YY - cy; r = np.hypot(dx, dy); L = rough_line(2048, i); ang = ((np.arctan2(dy, dx) / (2 * np.pi) + 1) * 2048).astype(int) % 2048
        return lay(under, big, s * (math.hypot(W, H) / 2 + 30) * (1 + .16 * L[ang]) - r)
    if way in ('from right', 'from left'):
        L = rough_line(H, i)[:, None] * amp; o = (W + 30) * (1 - e) - (amp + 12) * e; right = way == 'from right'
        return lay(under, moved(P, max(o, 0) * (1 if right else -1), 0), (XX if right else W - 1 - XX) - o - L)
    if way in ('from below', 'from above'):
        L = rough_line(W, i)[None, :] * amp; o = (H + 30) * (1 - e) - (amp + 12) * e; below = way == 'from below'
        return lay(under, moved(P, 0, max(o, 0) * (1 if below else -1)), (YY if below else H - 1 - YY) - o - L)
    for right in (0, 1):                                              # from both sides: two halves that pass each other a little
        L = rough_line(H, i * 2 + right)[:, None] * amp; o = (W / 2 + 30) * (1 - e) - (amp + 12) * e
        under = lay(under, moved(P, max(o, 0) * (1 if right else -1), 0), (XX - W / 2 if right else W / 2 - 1 - XX) - o - L)
    return under


@lru_cache(8)
def label(f):
    im = np.asarray(Image.open(f).convert('RGBA'), np.float32); ys, xs = np.nonzero(im[..., 3])
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1; im = im[y0:y1, x0:x1]
    return im[..., :3], im[..., 3:] / 255, y0, x0


def frame(n):
    t = n / FPS; i = max(k for k, g in enumerate(PAGES) if t >= g['start'] - 1e-6); f = page(i, t)
    if i + 1 < len(PAGES) and PAGES[i + 1].get('enter') and t > PAGES[i + 1]['start'] - COVER: f = covered(i + 1, t, f)
    for l in T.get('labels', []):
        k = min(1, (t - l['start']) / .35, (l['end'] - t) / .3)
        if k > 0:
            c, al, y, x = label(l['png']); al = al * k; z = f[y:y + c.shape[0], x:x + c.shape[1]]; z[:] = z * (1 - al) + c * al
    k = min(1, t / .8, (END - t) / 1.4)                              # open from paper, close into paper
    if k < 1: f = f * max(k, 0) + PAPER * (1 - max(k, 0))
    return np.clip(f, 0, 255).astype(np.uint8).tobytes()


if __name__ == '__main__':
    for g in PAGES:
        if g.get('clip'):
            g['dir'] = f"{TMP}/{g['id']}"; os.makedirs(g['dir'])
            subprocess.run(['ffmpeg', '-v', 'error', '-i', g['clip'], '-map', '0:v:0', '-vf', f"crop='floor(ih*16/9/2)*2':ih,scale={W}:{H}:flags=lanczos,fps={FPS}", '-q:v', '2', g['dir'] + '/%04d.jpg'], check=True)
            g['frames'] = len(os.listdir(g['dir']))
    lo, hi = a.range or (0, END); N = range(round(lo * FPS), round(hi * FPS))
    snd = ['-ss', str(lo), '-i', a.audio] if a.audio else []
    enc = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-', *snd,
                            '-map', '0:v', *(['-vf', 'hqdn3d=3:2:7:5'] if a.smooth else []), *(['-map', '1:a:0', '-af', f'volume={a.gain}dB', '-c:a', 'aac', '-b:a', '192k'] if a.audio else []),
                            '-c:v', 'libx264', '-preset', 'medium', '-crf', str(a.crf), '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-t', str(len(N) / FPS), a.out], stdin=subprocess.PIPE)
    with Pool(os.cpu_count()) as pool:
        for b in pool.imap(frame, N, chunksize=6): enc.stdin.write(b)
    enc.stdin.close(); sys.exit(enc.wait())

"""Finish one page of the film: picture + the clip's own background birds (raised) + one narrated line.

usage: mix.py out.mp4 --picture slow.mp4 --birds clip.mp4:lowcut_hz:gain_db [...] --voice take.mp3 --cut FROM TO
              [--at 1.2] [--clean 0] [--badge digit.png] [--height 1080] [--crf 21]

Every voice is brought to the same loudness (-16 LUFS), so narrators can be compared fairly.
The birds are a little lower while she speaks. Everything runs locally; nothing here spends credits.
"""
import argparse, json, os, subprocess, tempfile
import numpy as np

p = argparse.ArgumentParser()
p.add_argument('out'); p.add_argument('--picture', required=True); p.add_argument('--birds', nargs='+', required=True)
p.add_argument('--voice', required=True); p.add_argument('--cut', nargs=2, type=float, required=True)
p.add_argument('--at', type=float, default=1.2); p.add_argument('--clean', type=float, default=0)
p.add_argument('--badge'); p.add_argument('--height', type=int, default=1080); p.add_argument('--crf', type=int, default=21)
a = p.parse_args()
T = tempfile.mkdtemp(); PAPER = '0xF6ECD8'


def ff(*x): subprocess.run(['ffmpeg', '-y', '-v', 'error', *x], check=True)


def loud(f):
    e = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', f, '-map', '0:a:0', '-af', 'loudnorm=print_format=json', '-f', 'null', '-'],
                       capture_output=True, text=True).stderr
    j = json.loads(e[e.rindex('{'):e.rindex('}') + 1]); return float(j['input_i']), float(j['input_tp'])


def samples(f): return np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', f, '-map', '0:a:0', '-ac', '1', '-ar', '48000', '-f', 'f32le', '-'], capture_output=True).stdout, np.float32)
def db(x): return round(float(20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-9)), 1)


L = float(subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=duration', '-of', 'csv=p=0', a.picture], capture_output=True, text=True).stdout)
s, e = a.cut
clean = f'afftdn=nr={a.clean}:nf=-58:tn=1,' if a.clean else ''
ff('-i', a.voice, '-af', f'{clean}atrim={s}:{e},asetpts=PTS-STARTPTS,highpass=f=70,aresample=48000', '-ac', '1', T + '/v0.wav')
x = samples(T + '/v0.wav'); top = db(x)
edges = (db(x[:2400]) - top, db(x[-4800:]) - top)          # both must be quiet, or the cut clips a word
i0, _ = loud(T + '/v0.wav')
ff('-i', T + '/v0.wav', '-af', f'afade=t=in:d=0.03,afade=t=out:st={e - s - 0.12}:d=0.12,volume={-20 - i0}dB,acompressor=threshold=-24dB:ratio=2:attack=12:release=180:knee=6', T + '/v1.wav')
i1, _ = loud(T + '/v1.wav')
ff('-i', T + '/v1.wav', '-af', f'volume={-16 - i1}dB,alimiter=limit=0.75:level=false,adelay={int(a.at * 1000)},apad=whole_dur={L}', '-ac', '2', T + '/v2.wav')

src, mixin = [], []
for n, b in enumerate(a.birds):
    f, lowcut, gain = b.rsplit(':', 2); src += ['-i', f]
    mixin.append(f'[{n}:a:0]atrim=0:{L},asetpts=PTS-STARTPTS,highpass=f={lowcut},volume={gain}dB,aresample=48000[b{n}]')
n = len(a.birds)
ff(*src, '-i', T + '/v2.wav', '-filter_complex', ';'.join(mixin) + ';' + ''.join(f'[b{k}]' for k in range(n)) +
   f'amix=inputs={n}:normalize=0,aformat=channel_layouts=stereo,afade=t=in:d=0.4,afade=t=out:st={L - 0.8}:d=0.8[amb];[amb][{n}:a]sidechaincompress=threshold=0.05:ratio=1.6:attack=80:release=600[o]',
   '-map', '[o]', T + '/birds.wav')
ff('-i', T + '/v2.wav', '-i', T + '/birds.wav', '-filter_complex', f'[0][1]amix=inputs=2:normalize=0:duration=longest,alimiter=limit=0.84:level=false,atrim=0:{L}[o]', '-map', '[o]', T + '/mix.wav')

h = a.height; w = h * 16 // 9
vf = (f"[0:v:0]crop='floor(ih*16/9/2)*2':ih,scale={w}:{h}:flags=lanczos,fade=t=in:st=0:d=0.4:color={PAPER},fade=t=out:st={L - 0.5}:d=0.5:color={PAPER},format=yuv420p[p];"
      + (f'[2:v]scale=-1:{h * 2 // 9}[d];[p][d]overlay=W-w-{h // 27}:{h // 27}[v]' if a.badge else '[p]null[v]'))
ff('-i', a.picture, '-i', T + '/mix.wav', *(['-i', a.badge] if a.badge else []), '-filter_complex', vf, '-map', '[v]', '-map', '1:a',
   '-c:v', 'libx264', '-preset', 'medium', '-crf', str(a.crf), '-r', '24', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', '-t', str(L), a.out)
r = 48000; m, b, v = samples(T + '/mix.wav'), samples(T + '/birds.wav'), samples(T + '/v2.wav'); q = slice(int(a.at * r), int((a.at + e - s) * r))
I, TP = loud(a.out)
print(f'{os.path.basename(a.out)} {L:.2f}s {os.path.getsize(a.out) // 1000}KB | {I:.1f} LUFS, true peak {TP:.1f} | voice {db(v[q])} dB, birds before her {db(m[:int((a.at - .1) * r)])}, under her {db(b[q])} | '
      f'cut edges {edges[0]:.0f}/{edges[1]:.0f} dB below the voice, she ends at {a.at + e - s:.2f}s')

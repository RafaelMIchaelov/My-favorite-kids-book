"""A soft background of birds and wind for the rough cut, looped from finished clips. usage: birds.py out.wav seconds clip.mp4:lowcut_hz [...]"""
import subprocess, sys, wave
import numpy as np
out, L, R = sys.argv[1], float(sys.argv[2]), 48000
parts = []
for c in sys.argv[3:]:
    f, cut = c.rsplit(':', 1)
    x = np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', f, '-map', '0:a:0', '-af', f'highpass=f={cut}', '-ac', '2', '-ar', str(R), '-f', 'f32le', '-'], capture_output=True, check=True).stdout, np.float32).reshape(-1, 2)
    x = x[int(.3 * R):len(x) - int(.3 * R)]; parts.append(x / (np.sqrt(np.mean(x ** 2)) + 1e-9) * .02)      # all parts equally loud
N, F = int(L * R), int(1.5 * R); y = np.zeros((N + 20 * R, 2), np.float32); at = k = 0
up = np.sin(np.linspace(0, np.pi / 2, F))[:, None].astype(np.float32)
while at < N:
    x = parts[k % len(parts)].copy(); x = x[::1] if (k // len(parts)) % 2 == 0 else x[:, ::-1].copy()                  # the second round swaps left and right
    x[:F] *= up; x[-F:] *= up[::-1]; y[at:at + len(x)] += x; at += len(x) - F; k += 1
y = y[:N]; e = int(2 * R); y[:e] *= np.linspace(0, 1, e)[:, None]; y[-e:] *= np.linspace(1, 0, e)[:, None]
with wave.open(out, 'wb') as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(R); w.writeframes((np.clip(y, -1, 1) * 32767).astype(np.int16).tobytes())
print(f'{L:.0f}s, {k} pieces, peak {np.abs(y).max():.2f}')

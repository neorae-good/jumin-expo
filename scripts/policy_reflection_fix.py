# 생활공감정책 film, scene 2, 6기 workshop photos (35.2-45.3 s): the banner is mirrored on the dark glass strip right
# under it. That era is several photos cross-fading with a slow zoom, so the strip is found in every frame (bright
# banner above, dark strip, light door frame below) and each of its rows is replaced by its wide running median.
#   python3 scripts/policy_reflection_fix.py [in] [out]  (default src_video/policy_scene2_edit.mp4 -> ..._edit2.mp4)
import subprocess, sys
from pathlib import Path
import numpy as np, cv2
from scipy.ndimage import median_filter, gaussian_filter1d

ROOT = Path(__file__).resolve().parents[1]
ARGS = [a for a in sys.argv[1:] if not a.startswith('--')]
SRC = Path(ARGS[0]) if ARGS else ROOT / 'src_video' / 'policy_scene2_edit.mp4'
OUT = Path(ARGS[1]) if len(ARGS) > 1 else ROOT / 'src_video' / 'policy_scene2_edit2.mp4'
W, H, FPS, TA, TB = 1620, 1080, 30, 35.0, 45.4
DEBUG = '--debug' in sys.argv


def find(f):
    """(y0, y1, x0, x1) of the dark strip under the banner, or None"""
    g = cv2.cvtColor(f, cv2.COLOR_RGB2GRAY).astype(np.float32)
    prof = g[:, 560:1060].mean(1)
    for y in range(120, 520):
        if prof[y - 6:y].mean() > 175 and prof[y + 4:y + 12].mean() < 115:      # banner bottom edge
            y0 = y
            ys = [yy for yy in range(y0 + 15, y0 + 110) if prof[yy:yy + 4].mean() > 135]
            if not ys: return None
            y1 = ys[0]
            dark = gaussian_filter1d(g[y0 + 6:y1 - 4].mean(0), 15) < 125        # the strip's own span (longest dark run)
            d = np.diff(np.r_[0, dark.astype(int), 0]); st, en = np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]
            if not len(st): return None
            k = np.argmax(en - st)
            if en[k] - st[k] < 300: return None
            return y0 - 1, y1 + 1, int(st[k]), int(en[k])
    return None


def clean(f, box):
    y0, y1, x0, x1 = box; a0, a1 = max(0, x0 - 40), min(W, x1 + 40)
    band = f[y0:y1, a0:a1].astype(np.float32)
    med = median_filter(band, size=(3, 241, 1), mode='nearest')
    med = gaussian_filter1d(med, 8, axis=1)
    w = np.ones(band.shape[:2], np.float32)
    r = min(40, (a1 - a0) // 4); w[:, :r] = np.linspace(0, 1, r); w[:, -r:] = np.linspace(1, 0, r)
    w[:2] *= 0.5; w[-2:] *= 0.5
    out = f.copy(); out[y0:y1, a0:a1] = np.clip(band * (1 - w[..., None]) + med * w[..., None], 0, 255).astype(np.uint8)
    return out


dec = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', str(SRC), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
enc = None if DEBUG else subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                        '-c:v', 'libx264', '-crf', '12', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', str(OUT)], stdin=subprocess.PIPE)
i = 0; last = None; miss = 0
while True:
    b = dec.stdout.read(W * H * 3)
    if len(b) < W * H * 3: break
    t = i / FPS
    if TA <= t <= TB:
        f = np.frombuffer(b, np.uint8).reshape(H, W, 3)
        box = find(f)
        if box is None: miss += 1; box = last
        if DEBUG and i % 15 == 0: print(f'{t:.2f}', box)
        if box is not None: last = box; b = clean(f, box).tobytes()
    if enc: enc.stdin.write(b)
    i += 1
    if DEBUG and t > TB: break
if enc: enc.stdin.close(); enc.wait()
print('ok', OUT.name, i, 'frames, strip not found in', miss)

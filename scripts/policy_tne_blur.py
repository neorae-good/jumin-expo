# 생활공감정책 film, scene 3: the riverside flower sculpture spells "TNE" (meaningless here) -> blurred into a soft
# flower blob. The letters are tracked frame by frame (template match) because the camera drifts.
#   python3 scripts/policy_tne_blur.py   -> src_video/policy_scene3_fix.mp4 (same length/fps, picture only)
import subprocess
from pathlib import Path
import numpy as np, cv2

ROOT = Path(__file__).resolve().parents[1]
SRC, OUT = ROOT / 'src_video' / 'policy_scene3.mp4', ROOT / 'src_video' / 'policy_scene3_fix.mp4'
W, H, FPS = 1920, 1080, 30
T0, T1, TREF = 25.5, 30.5, 27.0                     # riverside shot (incl. its dissolves), reference frame
BOX = (730, 380, 1235, 585)                          # letters at TREF
frames = []
dec = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', str(SRC), '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-'], stdout=subprocess.PIPE)
while True:
    b = dec.stdout.read(W * H * 3)
    if len(b) < W * H * 3: break
    frames.append(np.frombuffer(b, np.uint8).reshape(H, W, 3))
i0, i1, ir = round(T0 * FPS), round(T1 * FPS), round(TREF * FPS)
g = lambda i: cv2.cvtColor(cv2.resize(frames[i], (W // 2, H // 2)), cv2.COLOR_BGR2GRAY)
x0, y0, x1, y1 = [v // 2 for v in BOX]
tpl = g(ir)[y0:y1, x0:x1]
pos = {ir: (x0, y0)}
for rng_ in (range(ir + 1, i1 + 1), range(ir - 1, i0 - 1, -1)):
    px, py = x0, y0
    for i in rng_:
        R = 60; sx0, sy0 = max(0, px - R), max(0, py - R)
        win = g(i)[sy0:min(H // 2, py + tpl.shape[0] + R), sx0:min(W // 2, px + tpl.shape[1] + R)]
        r = cv2.matchTemplate(win, tpl, cv2.TM_CCOEFF_NORMED); _, cc, _, loc = cv2.minMaxLoc(r)
        if cc > 0.45: px, py = sx0 + loc[0], sy0 + loc[1]
        pos[i] = (px, py)
# smooth the track
ks = sorted(pos); xs = np.array([pos[k][0] for k in ks], float); ys = np.array([pos[k][1] for k in ks], float)
ker = np.ones(9) / 9; xs = np.convolve(np.pad(xs, 4, mode='edge'), ker, 'valid'); ys = np.convolve(np.pad(ys, 4, mode='edge'), ker, 'valid')
print('track x', xs.min() * 2, xs.max() * 2, 'y', ys.min() * 2, ys.max() * 2)
bw, bh = (BOX[2] - BOX[0]), (BOX[3] - BOX[1])
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                        '-c:v', 'libx264', '-crf', '12', '-preset', 'medium', '-pix_fmt', 'yuv420p', str(OUT)], stdin=subprocess.PIPE)
for i, f in enumerate(frames):
    if i0 <= i <= i1:
        j = ks.index(i); cx, cy = xs[j] * 2 + bw / 2, ys[j] * 2 + bh / 2
        e = ((xx - cx) / (bw / 2 + 45)) ** 2 + ((yy - cy) / (bh / 2 + 35)) ** 2
        t = i / FPS; fade = min(1, max(0, (t - 25.5) / 0.45), max(0, (30.5 - t) / 0.45))   # the shot dissolves in/out here
        m = (np.clip((1.25 - e) / 0.35, 0, 1) * fade)[..., None]
        bl = cv2.GaussianBlur(f, (0, 0), 28)
        f = (f * (1 - m) + bl * m).astype(np.uint8)
    enc.stdin.write(f.tobytes())
enc.stdin.close(); enc.wait(); print('ok', OUT.name, len(frames), 'frames')

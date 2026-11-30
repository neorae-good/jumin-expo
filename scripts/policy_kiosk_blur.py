# 생활공감정책 film, scene 4: the AI kiosk's red side panel carries garbled letters ("옷체네") -> blurred.
# The panel slides along the right edge as the camera pans; its left edge is keyframed by hand (checked on frames).
#   python3 scripts/policy_kiosk_blur.py   -> src_video/policy_scene4_fix.mp4 (same length/fps, picture only)
import subprocess
from pathlib import Path
import numpy as np, cv2

ROOT = Path(__file__).resolve().parents[1]
SRC, OUT = ROOT / 'src_video' / 'policy_scene4.mp4', ROOT / 'src_video' / 'policy_scene4_fix.mp4'
W, H, FPS = 1920, 1080, 30
KT = [36.4, 37.0, 37.5, 38.0, 38.5, 39.0, 39.6]          # time -> left edge of the letters (minus a margin)
KX = [1850, 1800, 1715, 1715, 1790, 1790, 1860]
Y0, Y1, TA, TB = 140, 900, 36.4, 39.8
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
dec = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', str(SRC), '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-'], stdout=subprocess.PIPE)
enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                        '-c:v', 'libx264', '-crf', '12', '-preset', 'medium', '-pix_fmt', 'yuv420p', str(OUT)], stdin=subprocess.PIPE)
i = 0
while True:
    b = dec.stdout.read(W * H * 3)
    if len(b) < W * H * 3: break
    t = i / FPS
    if TA <= t <= TB:
        f = np.frombuffer(b, np.uint8).reshape(H, W, 3)
        x0 = float(np.interp(t, KT, KX)); fade = min(1, (t - TA) / 0.3, (TB - t) / 0.3)
        m = np.clip((xx - x0) / 40, 0, 1) * np.clip((yy - Y0) / 40, 0, 1) * np.clip((Y1 - yy) / 40, 0, 1) * fade
        sub = f[:, 1500:]; bl = cv2.GaussianBlur(sub, (0, 0), 30)
        out = f.copy(); mm = m[:, 1500:, None]
        out[:, 1500:] = (sub * (1 - mm) + bl * mm).astype(np.uint8); b = out.tobytes()
    enc.stdin.write(b); i += 1
enc.stdin.close(); enc.wait(); print('ok', OUT.name, i, 'frames')

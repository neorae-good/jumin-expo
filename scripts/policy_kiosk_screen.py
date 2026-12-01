# 생활공감정책 film, scene 4: the kiosk screen first shows garbled text ("우편물 접:)") and then, at 37.95 s, jumps to a
# clean UI ("우편물 접수(자동)"). The clean UI (from 38.8 s) is put on the screen for the whole earlier part, so the
# screen is right from the start and the jump disappears. The screen is tracked frame by frame (ECC homography,
# chained out from a reference frame); the pointing hand stays in front of it.
#   python3 scripts/policy_kiosk_screen.py [in] [out] [--still]
#     default src_video/policy_scene4_fix.mp4 -> src_video/policy_scene4_fix2.mp4
import subprocess, sys
from pathlib import Path
import numpy as np, cv2

ROOT = Path(__file__).resolve().parents[1]
ARGS = [a for a in sys.argv[1:] if not a.startswith('--')]
SRC = Path(ARGS[0]) if ARGS else ROOT / 'src_video' / 'policy_scene4_fix.mp4'
OUT = Path(ARGS[1]) if len(ARGS) > 1 else ROOT / 'src_video' / 'policy_scene4_fix2.mp4'
W, H, FPS = 1920, 1080, 30
TA, TREF, TB, TUI = 35.4, 37.0, 37.967, 38.8         # replaced span (until the screen switches by itself), reference, UI source
Q_REF = np.float32([[1375, 302], [1700, 285], [1645, 592], [1335, 585]])   # lit screen at TREF (TL TR BR BL)
Q_UI = np.float32([[1160, 252], [1635, 230], [1595, 650], [1122, 628]])    # lit screen at TUI
i0, i1, ir, iu = round(TA * FPS), round(TB * FPS), round(TREF * FPS), round(TUI * FPS)
frames = {}; N = 0
dec = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', str(SRC), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
while True:
    b = dec.stdout.read(W * H * 3)
    if len(b) < W * H * 3: break
    if i0 <= N <= i1 or N == iu: frames[N] = np.frombuffer(b, np.uint8).reshape(H, W, 3)
    N += 1
ref = frames[ir]
ui = cv2.warpPerspective(frames[iu], cv2.getPerspectiveTransform(Q_UI, Q_REF), (W, H), flags=cv2.INTER_CUBIC)
ui = ui.astype(np.float32)
scr = np.zeros((H, W), np.uint8); cv2.fillConvexPoly(scr, Q_REF.astype(np.int32), 255)
LOGO = np.int32([[1385, 196], [1575, 186], [1575, 252], [1385, 260]])          # 우체국 / KOREA POST plate (same face)
lg = np.zeros((H, W), np.uint8); cv2.fillConvexPoly(lg, LOGO, 255)
for m in (scr, lg):                       # match each part's colour to the old frame (same lighting at the reference)
    sel = m > 0
    for c in range(3):
        o, u = ref[..., c][sel].astype(np.float32), ui[..., c][sel].astype(np.float32)
        ui[..., c][sel] = ui[..., c][sel] - np.percentile(u, 70) + np.percentile(o, 70)
ui = np.clip(ui, 0, 255)
scr = np.maximum(scr, lg)
scr_f = cv2.GaussianBlur(cv2.erode(scr, np.ones((5, 5), np.uint8)).astype(np.float32) / 255, (0, 0), 2)
if '--still' in sys.argv:
    from PIL import Image
    out = ref * (1 - scr_f[..., None]) + ui * scr_f[..., None]
    Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).save(ROOT / 'parts' / 'policy' / 'txt' / 'fixed_p3b.png'); sys.exit()
# tracking: SIFT features on the kiosk front, matched straight to the reference frame (no drift), RANSAC homography;
# the screen corners are then smoothed over time
sift = cv2.SIFT_create(4000); bf = cv2.BFMatcher(); gry = lambda f: cv2.cvtColor(f, cv2.COLOR_RGB2GRAY)
km = np.zeros((H, W), np.uint8); cv2.fillConvexPoly(km, np.int32([[1290, 160], [1800, 120], [1800, 1080], [1250, 1080]]), 255)
kr, dr = sift.detectAndCompute(gry(ref), km)
corners = {}
for j in sorted(frames):
    if not i0 <= j <= i1: continue
    if j == ir: corners[j] = Q_REF.copy(); continue
    kf, df = sift.detectAndCompute(gry(frames[j]), None)
    if df is None: continue
    m = [x for x, y in bf.knnMatch(dr, df, k=2) if x.distance < 0.75 * y.distance]
    if len(m) < 10: continue
    Hm, inl = cv2.findHomography(np.float32([kr[x.queryIdx].pt for x in m]), np.float32([kf[x.trainIdx].pt for x in m]), cv2.RANSAC, 3.0)
    if Hm is None or inl.sum() < 10: continue
    corners[j] = cv2.perspectiveTransform(Q_REF[None], Hm)[0]
ks = sorted(corners); print(f'screen found {ks[0] / FPS:.2f}-{ks[-1] / FPS:.2f} s in {len(ks)} frames')
arr = np.array([corners[k] for k in ks])                     # (n, 4, 2) -> every frame by interpolation, then smoothed
allk = np.arange(ks[0], ks[-1] + 1)
full = np.zeros((len(allk), 4, 2)); sm = np.zeros_like(full)
ker = np.array([1, 2, 3, 2, 1], np.float32); ker /= ker.sum()
for c in range(4):
    for d in range(2):
        full[:, c, d] = np.interp(allk, ks, arr[:, c, d])
        sm[:, c, d] = np.convolve(np.pad(full[:, c, d], 2, mode='edge'), ker, 'valid')
track = {int(k): cv2.getPerspectiveTransform(Q_REF, sm[n].astype(np.float32)) for n, k in enumerate(allk)}
dec = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', str(SRC), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                       '-c:v', 'libx264', '-crf', '12', '-preset', 'medium', '-pix_fmt', 'yuv420p', str(OUT)], stdin=subprocess.PIPE)
for i in range(N):
    b = dec.stdout.read(W * H * 3)
    if i in track:
        f = np.frombuffer(b, np.uint8).reshape(H, W, 3).astype(np.float32)
        Hm = track[i]
        wu = cv2.warpPerspective(ui, Hm, (W, H), flags=cv2.INTER_LINEAR)
        wm = cv2.warpPerspective(scr_f, Hm, (W, H), flags=cv2.INTER_LINEAR)
        hand = ((f[..., 0] - f[..., 2] > 18) & (f[..., 0] > 80) & (wm > 0)).astype(np.uint8)    # skin / sleeve on the screen
        hand = cv2.GaussianBlur(cv2.dilate(cv2.morphologyEx(hand, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)), np.ones((5, 5), np.uint8)).astype(np.float32), (0, 0), 1.5)
        a = wm * (1 - hand)
        f = f * (1 - a[..., None]) + wu * a[..., None]
        b = np.clip(f, 0, 255).astype(np.uint8).tobytes()
    enc.stdin.write(b)
enc.stdin.close(); enc.wait(); print('ok', OUT.name, N, 'frames')

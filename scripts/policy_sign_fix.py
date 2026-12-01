# 생활공감정책 film, scene 2 (9기, ~72.5-75.4 s): the right paper sign reads "참감" -> "공감".
# The "공" is copied from the neighbouring sign (same brush hand), the "참" is erased to paper. The sign is tracked
# frame by frame (ECC affine on the sign, chained from a reference frame) and the edited patch warped onto it.
#   python3 scripts/policy_sign_fix.py [in] [out] [--still]
#     default src_video/policy_scene2_edit2.mp4 -> src_video/policy_scene2_edit3.mp4; --still writes the patch only
import subprocess, sys
from pathlib import Path
import numpy as np, cv2

ROOT = Path(__file__).resolve().parents[1]
ARGS = [a for a in sys.argv[1:] if not a.startswith('--')]
SRC = Path(ARGS[0]) if ARGS else ROOT / 'src_video' / 'policy_scene2_edit2.mp4'
OUT = Path(ARGS[1]) if len(ARGS) > 1 else ROOT / 'src_video' / 'policy_scene2_edit3.mp4'
T = ROOT / 'parts' / 'policy' / 'txt'
W, H, FPS = 1620, 1080, 30
TREF, TA, TB = 73.6, 72.3, 75.5
SIGN = (785, 100, 915, 335)        # the "참감" sign at TREF (track region)
CHAM = (800, 150, 900, 245)        # the "참" glyph
GONG = (628, 128, 717, 222)        # "공" on the middle sign


def make_patch(ref):
    """reference frame -> same frame with 참 replaced by 공"""
    a = ref.astype(np.float32).copy()
    g = cv2.cvtColor(ref, cv2.COLOR_RGB2GRAY).astype(np.float32)
    x0, y0, x1, y1 = CHAM
    paper = np.median(a[y0:y1, x0:x1][g[y0:y1, x0:x1] > 150], 0)
    ink_m = (g[y0:y1, x0:x1] < 140).astype(np.uint8) * 255
    ink_m = cv2.dilate(ink_m, np.ones((7, 7), np.uint8))
    full = np.zeros(g.shape, np.uint8); full[y0:y1, x0:x1] = ink_m
    a = cv2.inpaint(np.clip(a, 0, 255).astype(np.uint8), full, 7, cv2.INPAINT_TELEA).astype(np.float32)
    # 공: ink alpha from darkness against its own paper
    gx0, gy0, gx1, gy1 = GONG
    src = ref[gy0:gy1, gx0:gx1].astype(np.float32); sg = cv2.cvtColor(ref[gy0:gy1, gx0:gx1], cv2.COLOR_RGB2GRAY).astype(np.float32)
    pg = np.percentile(sg, 90); alpha = np.clip((pg - sg) / (pg - np.percentile(sg, 2)), 0, 1)
    inkc = np.median(src[alpha > 0.85], 0)
    ys, xs = np.nonzero(alpha > 0.3)                                    # glyph bounds
    alpha = alpha[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    ys, xs = np.nonzero(ink_m > 0)                                      # old glyph bounds (centre/size target)
    th = (ys.max() - ys.min()) * 0.92; s = th / alpha.shape[0]
    alpha = cv2.resize(alpha, (int(alpha.shape[1] * s), int(alpha.shape[0] * s)), interpolation=cv2.INTER_CUBIC)
    cy, cx = y0 + (ys.min() + ys.max()) / 2, x0 + (xs.min() + xs.max()) / 2
    py, px = int(cy - alpha.shape[0] / 2), int(cx - alpha.shape[1] / 2)
    reg = a[py:py + alpha.shape[0], px:px + alpha.shape[1]]
    a[py:py + alpha.shape[0], px:px + alpha.shape[1]] = reg * (1 - alpha[..., None]) + inkc * alpha[..., None]
    out = np.clip(a, 0, 255).astype(np.uint8)
    m = np.zeros(g.shape, np.float32); m[y0 - 6:y1 + 6, x0 - 6:x1 + 6] = 1; m = cv2.GaussianBlur(m, (0, 0), 3)
    return out, m


dec = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', str(SRC), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
frames = {}; i = 0; pre = []
i0, i1, ir = round(TA * FPS), round(TB * FPS), round(TREF * FPS)
while True:                                     # keep only the frames of this shot (the rest streams through later)
    b = dec.stdout.read(W * H * 3)
    if len(b) < W * H * 3: break
    if i0 <= i <= i1: frames[i] = np.frombuffer(b, np.uint8).reshape(H, W, 3)
    i += 1
N = i
ref = frames[ir]
patch, pmask = make_patch(ref)
if '--still' in sys.argv:
    from PIL import Image; Image.fromarray(patch).save(T / 'fixed_p6.png'); Image.fromarray(ref).save(T / 'p6.png'); sys.exit()
x0, y0, x1, y1 = SIGN
tm = np.zeros((H, W), np.uint8); tm[y0:y1, x0:x1] = 255
gray = lambda f: cv2.GaussianBlur(cv2.cvtColor(f, cv2.COLOR_RGB2GRAY), (0, 0), 1.5).astype(np.float32) / 255
gref = gray(ref); crit = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 80, 1e-5)
track = {ir: (1.0, np.eye(2, 3, dtype=np.float32))}
for step in (1, -1):
    A = np.eye(2, 3, dtype=np.float32); j = ir + step
    while i0 <= j <= i1:
        try: cc, A1 = cv2.findTransformECC(gref, gray(frames[j]), A.copy(), cv2.MOTION_AFFINE, crit, tm, 5)
        except cv2.error: break
        if cc < 0.55: break
        A = A1; track[j] = (cc, A.copy()); j += step
ks = sorted(track); print(f'tracked {ks[0] / FPS:.2f}-{ks[-1] / FPS:.2f} s, min cc {min(track[k][0] for k in ks):.2f}')
dec = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', str(SRC), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                       '-c:v', 'libx264', '-crf', '12', '-preset', 'medium', '-pix_fmt', 'yuv420p', str(OUT)], stdin=subprocess.PIPE)
diff = patch.astype(np.float32) - ref.astype(np.float32)
for i in range(N):
    b = dec.stdout.read(W * H * 3)
    if i in track:
        f = np.frombuffer(b, np.uint8).reshape(H, W, 3).astype(np.float32)
        A = track[i][1]
        # warp the edited patch itself (not a difference) where the old glyph was: the new glyph replaces it
        wp = cv2.warpAffine(patch, A, (W, H), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP if False else cv2.INTER_LINEAR)
        wm = cv2.warpAffine(pmask, A, (W, H), flags=cv2.INTER_LINEAR)
        # brightness follows the current frame (lighting/cross-fades): scale by the local paper level ratio
        wr = cv2.warpAffine(ref, A, (W, H), flags=cv2.INTER_LINEAR).astype(np.float32)
        sel = wm > 0.9
        k = (f[sel].mean(0) / max(1, wr[sel].mean())) if sel.any() else 1
        f = f * (1 - wm[..., None]) + np.clip(wp * (f[sel].mean(0) / np.maximum(1, wr[sel].mean(0))) if sel.any() else wp, 0, 255) * wm[..., None]
        b = np.clip(f, 0, 255).astype(np.uint8).tobytes()
    enc.stdin.write(b)
enc.stdin.close(); enc.wait(); print('ok', OUT.name, N, 'frames')

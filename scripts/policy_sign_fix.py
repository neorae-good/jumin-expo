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
    af = np.zeros(g.shape, np.float32); af[py:py + alpha.shape[0], px:px + alpha.shape[1]] = alpha
    make_patch.alpha, make_patch.ink = af, inkc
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
# tracking: SIFT features of the sign (its brush strokes) matched straight to the reference frame, similarity
# transform by RANSAC; a frame is edited only when the match is solid AND the warped reference sign really fits
# the frame there (no patch ever floats over the wrong place)
x0, y0, x1, y1 = SIGN
sm_ = np.zeros((H, W), np.uint8); sm_[y0:y1, x0:x1] = 255
sift = cv2.SIFT_create(3000); bf = cv2.BFMatcher(); gry = lambda f: cv2.cvtColor(f, cv2.COLOR_RGB2GRAY)
kr, dr = sift.detectAndCompute(gry(ref), sm_)
gref = gry(ref).astype(np.float32)
track = {}
for j in sorted(frames):
    kf, df = sift.detectAndCompute(gry(frames[j]), None)
    if df is None: continue
    m = [p for p, q in bf.knnMatch(dr, df, k=2) if p.distance < 0.75 * q.distance]
    if len(m) < 8: continue
    A, inl = cv2.estimateAffinePartial2D(np.float32([kr[p.queryIdx].pt for p in m]), np.float32([kf[p.trainIdx].pt for p in m]),
                                         method=cv2.RANSAC, ransacReprojThreshold=3.0)
    if A is None or inl.sum() < 8: continue
    sc = np.hypot(A[0, 0], A[1, 0]); rot = np.degrees(np.arctan2(A[1, 0], A[0, 0]))
    if not (0.6 < sc < 1.8 and abs(rot) < 25): continue
    # verify: the warped reference glyph area must match the frame (normalised correlation)
    wr = cv2.warpAffine(gref, A, (W, H)); wm = cv2.warpAffine((pmask > 0.5).astype(np.float32), A, (W, H)) > 0.5
    if wm.sum() < 500: continue
    fv, rv = gry(frames[j]).astype(np.float32)[wm], wr[wm]
    ncc = np.corrcoef(fv, rv)[0, 1]
    if ncc < 0.6: continue
    track[j] = (float(ncc), A.astype(np.float32))
# continuity: the middle sign also carries a brush "감", which a blurred frame can match instead; walking out from the
# reference frame, a placement that jumps away from the previous one (> 35 px) is dropped
GC = np.float32([(CHAM[0] + CHAM[2]) / 2, (CHAM[1] + CHAM[3]) / 2, 1])
irf = min(track, key=lambda k: abs(k - round(TREF * FPS)))
for direction in (1, -1):
    prev = track[irf][1] @ GC; j = irf + direction
    while j in frames:
        if j in track:
            c_ = track[j][1] @ GC
            if np.hypot(*(c_ - prev)) > 35: del track[j]
            else: prev = c_
        j += direction
keep = sorted(track); runs, cur = [], []                # only the run that holds the reference frame
for k in keep:
    if cur and k != cur[-1] + 1: runs.append(cur); cur = []
    cur.append(k)
runs.append(cur); main = next(r for r in runs if irf in r)
track = {k: track[k] for k in main}
# rising / sinking ends (motion blur, partly behind heads): follow the glyph outward from the matched span by
# template matching (translation; scale and rotation from the neighbouring match)
cx0, cy0, cx1, cy1 = CHAM[0] - 10, CHAM[1] - 10, CHAM[2] + 10, CHAM[3] + 10
tpl0 = gref[cy0:cy1, cx0:cx1]
for direction in (-1, 1):
    ks = sorted(track); j = ks[0] - 1 if direction < 0 else ks[-1] + 1
    A = track[ks[0] if direction < 0 else ks[-1]][1].copy(); dx = dy = 0; miss = 0
    while j in frames:
        sc = np.hypot(A[0, 0], A[1, 0])
        tpl = cv2.resize(tpl0, None, fx=sc, fy=sc)
        # predicted top-left of the glyph box in this frame
        px, py = (A @ np.float32([cx0, cy0, 1])).astype(int)
        R = 70; g = gry(frames[j]).astype(np.float32)
        wx0, wy0 = max(0, px - R), max(0, py - R)
        win = g[wy0:min(H, py + tpl.shape[0] + R), wx0:min(W, px + tpl.shape[1] + R)]
        if win.shape[0] < tpl.shape[0] or win.shape[1] < tpl.shape[1]: break
        r = cv2.matchTemplate(win, tpl, cv2.TM_CCOEFF_NORMED); _, cc, _, loc = cv2.minMaxLoc(r)
        if cc >= 0.35 and abs(wx0 + loc[0] - px) <= 20 and abs(wy0 + loc[1] - py) <= 45:   # signs only rise/sink
            dx, dy = wx0 + loc[0] - px, wy0 + loc[1] - py; miss = 0
        else:                                   # glyph mostly hidden: best match close to where it last was, else stay
            cc = min(cc, 0.34)
            miss += 1
            if miss > 15: break
            r2 = r[max(0, R - 25):R + 26, max(0, R - 25):R + 26]
            if r2.size and r2.max() > 0.12:
                _, _, _, l2 = cv2.minMaxLoc(r2); dx, dy = wx0 + max(0, R - 25) + l2[0] - px, wy0 + max(0, R - 25) + l2[1] - py
            else: dx = dy = 0
        A[0, 2] += dx; A[1, 2] += dy
        track[j] = (float(cc), A.copy()); j += direction
ks = sorted(track); print(f'sign matched in {len(ks)} of {len(frames)} frames:', ' '.join(f'{k / FPS:.2f}' for k in ks))
if '--track-only' in sys.argv:
    for k in ks[:22]: print(k, round(k / FPS, 2), round(track[k][0], 2), track[k][1][:, 2].round(1), (track[k][1] @ np.float32([CHAM[0], CHAM[1], 1])).round())
    sys.exit()
dec = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', str(SRC), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                       '-c:v', 'libx264', '-crf', '12', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', str(OUT)], stdin=subprocess.PIPE)
diff = patch.astype(np.float32) - ref.astype(np.float32)
BOX = np.float32([[CHAM[0] - 8, CHAM[1] - 8], [CHAM[2] + 8, CHAM[1] - 8], [CHAM[2] + 8, CHAM[3] + 8], [CHAM[0] - 8, CHAM[3] + 8]])
ALPHA, INK = make_patch.alpha, make_patch.ink
for i in range(N):
    b = dec.stdout.read(W * H * 3)
    if i in track:
        # per frame: inside the glyph box, only the sign's own paper (bright, colourless, with the strokes it encloses)
        # is touched, so heads or hands in front stay; the old strokes there are filled with paper, then 공 is drawn
        f = np.frombuffer(b, np.uint8).reshape(H, W, 3).copy()
        A = track[i][1]
        # glyph mostly hidden (weak match): its position is less sure, so the erase box reaches higher up the sign
        bx = cv2.transform((BOX + ([[0, -45], [0, -45], [0, 0], [0, 0]] if track[i][0] < 0.35 else 0)).astype(np.float32)[None], A)[0]
        X0, Y0 = np.maximum(0, bx.min(0).astype(int) - 12); X1, Y1 = np.minimum([W, H], bx.max(0).astype(int) + 12)
        if X1 - X0 < 20 or Y1 - Y0 < 20: enc.stdin.write(b); continue
        roi = f[Y0:Y1, X0:X1]
        box = np.zeros(roi.shape[:2], np.uint8); cv2.fillConvexPoly(box, (bx - [X0, Y0]).astype(np.int32), 1)
        hsv = cv2.cvtColor(roi, cv2.COLOR_RGB2HSV)
        paper = ((hsv[..., 2] > 150) & (hsv[..., 1] < 50)).astype(np.uint8)
        sign = cv2.morphologyEx(paper, cv2.MORPH_CLOSE, np.ones((19, 19), np.uint8))
        cs, _ = cv2.findContours(sign, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        sign = np.zeros_like(sign); cv2.drawContours(sign, [c for c in cs if cv2.contourArea(c) > 400], -1, 1, -1)
        sign = cv2.erode(sign, np.ones((3, 3), np.uint8))
        reg = (sign & box).astype(np.uint8)
        g = cv2.cvtColor(roi, cv2.COLOR_RGB2GRAY).astype(np.float32)
        if reg.sum() < 200: enc.stdin.write(b); continue
        pl = np.percentile(g[reg > 0], 80)
        ink = ((g < pl - 35) & (reg > 0)).astype(np.uint8) * 255
        ink = cv2.dilate(ink, np.ones((5, 5), np.uint8)) & (reg * 255)
        roi = cv2.inpaint(roi, ink, 5, cv2.INPAINT_TELEA)
        wa = cv2.warpAffine(ALPHA, A, (W, H))[Y0:Y1, X0:X1] * cv2.GaussianBlur(reg.astype(np.float32), (0, 0), 1)
        gain = pl / max(1.0, np.percentile(cv2.cvtColor(ref, cv2.COLOR_RGB2GRAY)[CHAM[1]:CHAM[3], CHAM[0]:CHAM[2]], 80))
        roi = roi.astype(np.float32) * (1 - wa[..., None]) + np.clip(INK * gain, 0, 255) * wa[..., None]
        f[Y0:Y1, X0:X1] = np.clip(roi, 0, 255).astype(np.uint8); b = f.tobytes()
    enc.stdin.write(b)
enc.stdin.close(); enc.wait(); print('ok', OUT.name, N, 'frames')

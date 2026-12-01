# 생활공감정책 film: put the edited photos (scripts/policy_suit_inpaint.py) back into the moving scene-2 slideshow.
#   python3 scripts/policy_suit_apply.py   -> src_video/policy_scene2_edit.mp4 (same size, length and motion as the original)
# The slideshow slowly zooms/pans each photo and cross-fades between photos, so per frame:
#  - an affine transform from the reference frame to the current frame is estimated (OpenCV ECC),
#  - the edit (edited - original reference, only inside the edited regions) is warped with it and added,
#  - its strength follows how clearly the photo is on screen (1 while shown, fading with the cross-fades).
import json, subprocess, sys
from pathlib import Path
import numpy as np, cv2

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'src_video' / 'policy_scene2.mp4'; OUT = ROOT / 'src_video' / 'policy_scene2_edit.mp4'
D = ROOT / 'parts' / 'policy' / 'suit'
SPEC = json.loads((ROOT / 'scripts' / 'policy_suit_spec.json').read_text(encoding='utf-8'))
import os
LOGO_ONLY = os.environ.get('LOGO_ONLY') == '1'   # clothes left as they were; only the newspaper logo is removed
if LOGO_ONLY: SPEC = {k: v for k, v in SPEC.items() if k in ('1', '2', '3', '8', '10', '15', '16')}   # + reflection strip (policy_photo_cleanup.py), rewritten text (policy_text_fix.py)
PICK = json.loads((D / 'picks.json').read_text()) if (D / 'picks.json').exists() else {}
W, H = 1620, 1080; S = 4                       # ECC on a 1/4-size grey image
# pass 1: only small grey frames are kept in memory (the full video does not fit)
raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(SRC), '-vf', f'scale={W // S}:{H // S}:flags=area', '-f', 'rawvideo', '-pix_fmt', 'gray', '-'],
                     capture_output=True, check=True).stdout
G = list(np.frombuffer(raw, np.uint8).reshape(-1, H // S, W // S).astype(np.float32) / 255)
N = len(G); fps = 30.0
small = lambda im: cv2.resize(cv2.cvtColor(im, cv2.COLOR_RGB2GRAY), (W // S, H // S), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
crit = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 60, 1e-5)
LOGO = np.zeros((H, W), np.float32); LOGO[845:1055, 1200:1515] = 1; LOGO = cv2.GaussianBlur(LOGO, (0, 0), 6)
plan = {}                                       # frame -> list of (edit k, alpha, 2x3 affine at full res)
for k, sp in SPEC.items():
    ref = cv2.cvtColor(cv2.imread(str(D / sp['ref'])), cv2.COLOR_BGR2RGB)
    ed = cv2.cvtColor(cv2.imread(str(D / (f"edit{k}_logo_only.png" if LOGO_ONLY else f"edit{k}_final.png"))), cv2.COLOR_BGR2RGB)   # per-region picks (picks_region.json)
    diff = ed.astype(np.float32) - ref.astype(np.float32)
    m = (np.abs(diff).max(2) > 6).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    mask = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 2.0)
    g0 = small(ref); i0 = int(round(sp['src_t'] * fps))
    res = {}
    for direction in (1, -1):                   # walk out from the reference frame while the photo is recognisable
        A = np.eye(2, 3, dtype=np.float32); i = i0 if direction == 1 else i0 - 1
        while 0 <= i < N:
            # strong zoom-ins leave much of the reference outside the frame, so also try the inverse direction
            # (frame as template) and keep whichever matches better
            try: cc, A1 = cv2.findTransformECC(g0, G[i], A.copy(), cv2.MOTION_AFFINE, crit, None, 5)
            except cv2.error: cc, A1 = 0.0, A
            try:
                Ainv = cv2.invertAffineTransform(A)
                cc2, B1 = cv2.findTransformECC(G[i], g0, Ainv.copy(), cv2.MOTION_AFFINE, crit, None, 5)
                if cc2 > cc: cc, A1 = cc2, cv2.invertAffineTransform(B1)
            except cv2.error: pass
            A = A1.astype(np.float32)
            if cc < 0.6 or abs(i - i0) > 12 * fps: break   # stop once another photo has taken over
            res[i] = (cc, A.copy()); i += direction
    fr = sorted(res); cc = np.array([res[i][0] for i in fr])
    full = cc >= 0.93 * cc.max()
    a0, a1 = fr[np.argmax(full)], fr[len(full) - 1 - np.argmax(full[::-1])]
    lo, hi = fr[0], fr[-1]
    lo, hi = max(lo, a0 - int(1.2 * fps)), min(hi, a1 + int(1.2 * fps))   # cross-fades last about a second
    fr = [i for i in fr if lo <= i <= hi]
    for i in fr:                                 # strength: 1 while shown, linear ramps through the cross-fades
        al = 1.0 if a0 <= i <= a1 else ((i - lo) / max(1, a0 - lo) if i < a0 else (hi - i) / max(1, hi - a1))
        A = res[i][1].copy(); A[:, 2] *= S
        plan.setdefault(i, []).append((k, float(np.clip(al, 0, 1)), A))
    globals()[f'diff{k}'] = (diff, mask, ed.astype(np.float32), any(r[4] == 'erase' for r in sp['regions']))
    globals()[f'ref{k}'] = ref.astype(np.float32)
    print(f'photo {k}: frames {lo / fps:.2f}-{hi / fps:.2f} s, full {a0 / fps:.2f}-{a1 / fps:.2f} s, best match {cc.max():.3f}', flush=True)
# rewritten text (photos 2, 8, 15, 16) must sit on the photo to the pixel, which the coarse (1/4 size) ECC does not
# guarantee while the slideshow zooms: there, each frame's transform is re-estimated from SIFT features around the
# edited areas, matched straight to the reference (RANSAC affine), falling back to the ECC one
REFINE = {'15', '16'}   # photos 2 and 8 (red screen label): scripts/policy_label_fix.py
sift = cv2.SIFT_create(3000); bfm = cv2.BFMatcher()
KP = {}
for k in SPEC:
    if k not in REFINE: continue
    diff, mask, _, _ = globals()[f'diff{k}']
    near = cv2.dilate((mask > 0.1).astype(np.uint8), np.ones((301, 301), np.uint8))
    ref = cv2.cvtColor(cv2.imread(str(D / SPEC[k]['ref'])), cv2.COLOR_BGR2GRAY)
    KP[k] = sift.detectAndCompute(ref, near)


def refine(k, frame_gray, A):
    kr, dr = KP[k]
    kf, df = sift.detectAndCompute(frame_gray, None)
    if df is None or dr is None: return A
    m = [a for a, b in bfm.knnMatch(dr, df, k=2) if a.distance < 0.75 * b.distance]
    if len(m) < 12: return A
    B, inl = cv2.estimateAffine2D(np.float32([kr[x.queryIdx].pt for x in m]), np.float32([kf[x.trainIdx].pt for x in m]),
                                  method=cv2.RANSAC, ransacReprojThreshold=2.0)
    if B is None or inl.sum() < 12: return A
    # sanity: the refined transform must stay near the coarse one (no jump to the other photo of a cross-fade)
    pts = np.float32([[400, 300], [1200, 300], [800, 800]])
    if np.abs(cv2.transform(pts[None], B) - cv2.transform(pts[None], A)).max() > 80: return A
    return B.astype(np.float32)


enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', '30', '-i', '-',
                        '-c:v', 'libx264', '-crf', '12', '-preset', 'medium', '-pix_fmt', 'yuv420p', str(OUT)], stdin=subprocess.PIPE)
dec = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', str(SRC), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
for i in range(N):   # pass 2: stream full frames
    buf = dec.stdout.read(W * H * 3)
    if len(buf) < W * H * 3: break
    f = np.frombuffer(buf, np.uint8).reshape(H, W, 3).astype(np.float32)
    lg = []
    fg = None
    for k, al, A in plan.get(i, []):
        diff, mask, ed, logo = globals()[f'diff{k}']
        if k in REFINE:
            if fg is None: fg = cv2.cvtColor(np.clip(f, 0, 255).astype(np.uint8), cv2.COLOR_RGB2GRAY)
            A = refine(k, fg, A)
        wd = cv2.warpAffine(diff, A, (W, H), flags=cv2.INTER_LINEAR)
        wm = cv2.warpAffine(mask, A, (W, H), flags=cv2.INTER_LINEAR)
        if k in REFINE:
            # rewritten text: how strongly this photo is on screen is measured in the frame itself (slope of the frame
            # against the warped reference around the edit; the other photo of a cross-fade is uncorrelated with it),
            # then the old photo's share there is swapped for the edited one; once it is (nearly) alone on screen the
            # edited picture simply replaces the area, so no trace of the old letters is left
            wr = cv2.warpAffine(globals()[f'ref{k}'], A, (W, H), flags=cv2.INTER_LINEAR)
            we = cv2.warpAffine(ed, A, (W, H), flags=cv2.INTER_LINEAR)
            sel = (wm > 0.5) & (LOGO < 0.05)              # not the screen-fixed logo spot (handled below)
            if sel.sum() > 200:
                fr_, rr_ = f[sel].ravel(), wr[sel].ravel()
                w_ = float(np.clip(np.cov(fr_, rr_)[0, 1] / max(1e-6, np.var(rr_)), 0, 1))
                hard = float(np.clip((w_ - 0.9) / 0.08, 0, 1))
                soft = f + (we - wr) * w_
                wt = wm * (1 - LOGO)
                f = f * (1 - wt[..., None]) + (soft * (1 - hard) + we * hard) * wt[..., None]
        else:
            f += wd * (wm * al)[..., None]
        if logo:   # the newspaper logo is burned in at a fixed screen spot: there, show the moving photo(s) without it
            lg.append((al, cv2.warpAffine(ed, A, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)))
    if lg:   # weights normalised: the logo spot is always fully covered, also during the cross-fades
        # per pixel, a photo only counts where its warped content is real picture (not the black side bars)
        ws = [w * (cv2.GaussianBlur((we.max(2) > 18).astype(np.float32), (0, 0), 3)) for w, we in lg]
        tot = sum(ws)
        mix = sum(wk[..., None] * we for wk, (_, we) in zip(ws, lg)) / np.maximum(tot, 1e-6)[..., None]
        cover = LOGO * np.clip(tot / max(1e-6, max(w for w, _ in lg)), 0, 1)
        f = f * (1 - cover[..., None]) + mix * cover[..., None]
        rest = (LOGO > 0.5) & (cover < 0.6)            # spots no photo can cover: fill from the surroundings
        if rest.any():
            f = cv2.inpaint(np.clip(f, 0, 255).astype(np.uint8), rest.astype(np.uint8) * 255, 9, cv2.INPAINT_TELEA).astype(np.float32)
    enc.stdin.write(np.clip(f, 0, 255).astype(np.uint8).tobytes())
enc.stdin.close(); enc.wait(); print('ok', OUT.name, N, 'frames')

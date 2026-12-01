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
    globals()[f'ref{k}'] = ref.astype(np.float32); globals()[f'lohi{k}'] = (lo, hi)
    print(f'photo {k}: frames {lo / fps:.2f}-{hi / fps:.2f} s, full {a0 / fps:.2f}-{a1 / fps:.2f} s, best match {cc.max():.3f}', flush=True)
# photos 1, 2, 8 (newspaper logo) and 15, 16 (rewritten poster text) are REDRAWN: these are still photos slowly zoomed,
# so each frame of them is the cleaned still warped by that frame's transform -- nothing is pasted on top, so nothing
# can slide (feet, letters). The transform comes from SIFT features of the whole photo matched straight to its
# reference frame (RANSAC affine), smoothed over time. How strongly the photo is on screen is measured in the frame
# (slope against the warped reference): alone on screen -> the frame is the warped clean still; during cross-fades
# only the photo's own share of the edited areas is swapped.
REDRAW = {'1', '2', '8', '15', '16'} & set(SPEC)
sift = cv2.SIFT_create(4000); bfm = cv2.BFMatcher()
KP, TR = {}, {}
need = set()
for k in REDRAW:
    ref = cv2.cvtColor(cv2.imread(str(D / SPEC[k]['ref'])), cv2.COLOR_BGR2GRAY)
    km = np.full((H, W), 255, np.uint8); km[LOGO > 0.01] = 0
    KP[k] = sift.detectAndCompute(ref, km)
    lo, hi = globals()[f'lohi{k}']
    need |= set(range(max(0, lo - 45), min(N, hi + 46)))
dec0 = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', str(SRC), '-f', 'rawvideo', '-pix_fmt', 'gray', '-'], stdout=subprocess.PIPE)
GF = {}
for i in range(N):
    b_ = dec0.stdout.read(W * H)
    if len(b_) < W * H: break
    if i in need: GF[i] = np.frombuffer(b_, np.uint8).reshape(H, W)
dec0.wait()
FEAT = {i: sift.detectAndCompute(g, None) for i, g in GF.items()}
for k in REDRAW:
    kr, dr = KP[k]; lo, hi = globals()[f'lohi{k}']; raw = {}
    for i in range(max(0, lo - 45), min(N, hi + 46)):
        kf, df = FEAT.get(i, (None, None))
        if df is None: continue
        m = [a for a, b in bfm.knnMatch(dr, df, k=2) if a.distance < 0.75 * b.distance]
        if len(m) < 25: continue
        B, inl = cv2.estimateAffine2D(np.float32([kr[x.queryIdx].pt for x in m]), np.float32([kf[x.trainIdx].pt for x in m]),
                                      method=cv2.RANSAC, ransacReprojThreshold=2.0)
        if B is not None and inl.sum() >= 25: raw[i] = B
    ks = sorted(raw); TR[k] = {}
    runs, cur = [], []
    for i in ks:
        if cur and i != cur[-1] + 1: runs.append(cur); cur = []
        cur.append(i)
    if cur: runs.append(cur)
    for run in runs:                                  # smooth each run of consecutive frames (moving average, 7)
        P_ = np.array([raw[i].ravel() for i in run]); pad = np.pad(P_, ((3, 3), (0, 0)), mode='edge')
        Sm = np.array([pad[j:j + 7].mean(0) for j in range(len(run))])
        for i, v in zip(run, Sm): TR[k][i] = v.reshape(2, 3).astype(np.float32)
    print(f'photo {k}: redrawn over {len(TR[k])} frames ({ks[0] / fps:.2f}-{ks[-1] / fps:.2f} s)' if ks else f'photo {k}: no SIFT track', flush=True)
del GF, FEAT
# a reference frame can hold black bars (the slideshow's letterbox at that zoom): only its real picture counts
PIC = {k: cv2.erode((globals()[f'ref{k}'].max(2) > 14).astype(np.uint8), np.ones((9, 9), np.uint8)).astype(np.float32) for k in REDRAW}


enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', '30', '-i', '-',
                        '-c:v', 'libx264', '-crf', '12', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', str(OUT)], stdin=subprocess.PIPE)
dec = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', str(SRC), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
for i in range(N):   # pass 2: stream full frames
    buf = dec.stdout.read(W * H * 3)
    if len(buf) < W * H * 3: break
    f = np.frombuffer(buf, np.uint8).reshape(H, W, 3).astype(np.float32)
    lg = []
    fb = None; cur = []; handled = set()
    for k in REDRAW:
        if i not in TR[k]: continue
        A = TR[k][i]; diff, mask, ed, logo = globals()[f'diff{k}']
        wr = cv2.warpAffine(globals()[f'ref{k}'], A, (W, H), flags=cv2.INTER_LINEAR)
        val = cv2.GaussianBlur(cv2.erode(cv2.warpAffine(PIC[k], A, (W, H)), np.ones((7, 7), np.uint8)), (0, 0), 2)
        sel = (val > 0.99) & (LOGO < 0.01); sel[::2] = False; sel[:, ::2] = False
        if sel.sum() < 2000: continue
        if fb is None: fb = cv2.GaussianBlur(f, (0, 0), 4)
        wb = cv2.GaussianBlur(wr, (0, 0), 4)
        if np.corrcoef(fb[sel].ravel(), wb[sel].ravel())[0, 1] < 0.5: continue
        cur.append(dict(k=k, A=A, wr=wr, wb=wb, val=val, ed=ed, logo=logo, mask=mask,
                        we=cv2.warpAffine(ed, A, (W, H), flags=cv2.INTER_LINEAR)))
    if cur:
        # shares of the photos on screen, solved together (frame = a * photo1 + b * photo2 during a cross-fade)
        both = np.ones((H, W), bool)
        for c in cur: both &= c['val'] > 0.99
        sel = both & (LOGO < 0.01); sel[::2] = False; sel[:, ::2] = False
        if len(cur) == 2:
            # cross-fade between two of these photos: frame = a * photo1 + (1 - a) * photo2, a measured right around
            # the logo spot (where it matters)
            near = (cv2.dilate((LOGO > 0.01).astype(np.uint8), np.ones((301, 301), np.uint8)) > 0) & (LOGO < 0.01)
            s2 = both & near; s2[::2] = False; s2[:, ::2] = False
            if s2.sum() < 2000: s2 = sel
            d_ = (cur[0]['wb'][s2] - cur[1]['wb'][s2]).ravel()
            a_ = float(np.clip(np.dot((fb[s2] - cur[1]['wb'][s2]).ravel(), d_) / max(1e-6, np.dot(d_, d_)), 0, 1))
            sh = np.array([a_, 1 - a_])
        elif sel.sum() >= 2000:
            X = np.stack([c['wb'][sel].ravel() for c in cur] + [np.ones(sel.sum() * 3, np.float32)], 1)
            sh = np.clip(np.linalg.lstsq(X, fb[sel].ravel(), rcond=None)[0][:len(cur)], 0, 1)
        else: sh = np.zeros(len(cur))
        if sel.sum() < 2000 or (len(cur) == 1 and sh[0] < 0.3):
            for n_, c in enumerate(cur):               # one photo, or no common area: its own slope
                s_ = (c['val'] > 0.99) & (LOGO < 0.01); s_[::2] = False; s_[:, ::2] = False
                fr_, rr_ = fb[s_].ravel(), c['wb'][s_].ravel()
                sh[n_] = float(np.clip(np.cov(fr_, rr_)[0, 1] / max(1e-6, np.var(rr_)), 0, 1))
        tot = float(sum(sh))
        # redraw only while ONE photo is alone on screen; through cross-fades the photos' own shares of the edited
        # areas are swapped (and the logo spot covered) as before -- mixing two redrawn stills doubled people
        hard = float(np.clip((sh[0] - 0.9) / 0.05, 0, 1)) if len(cur) == 1 else 0.0
        if any(k_ != cur[0]['k'] for k_, _, _ in plan.get(i, []) if k_ not in REDRAW): hard = 0.0
        if i % 15 == 0: print(f'  {i / fps:.2f} ' + ' '.join(f"photo {c['k']} share {s:.2f}" for c, s in zip(cur, sh)), flush=True)
        # soft: each photo's own share of its edited areas swapped; hard (photos fully explain the frame): the
        # frame is the clean stills mixed by their shares wherever they all cover it
        soft = f.copy()
        for c, s in zip(cur, sh):
            wm = cv2.warpAffine(c['mask'], c['A'], (W, H), flags=cv2.INTER_LINEAR) * (1 - LOGO)
            soft += (c['we'] - c['wr']) * (s * wm)[..., None]
        V = np.ones((H, W), np.float32)
        for c in cur: V = V * c['val']
        clean = sum(c['we'] * (s / max(tot, 1e-6)) for c, s in zip(cur, sh))
        if hard > 0 or not any(c['logo'] for c in cur):
            f = soft * (1 - hard * V[..., None]) + clean * (hard * V[..., None])
            for c, s in zip(cur, sh):
                if c['logo']: lg.append((float(s), cv2.warpAffine(c['ed'], c['A'], (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)))
                handled.add(c['k'])
        # logo photos (1, 2, 8) through cross-fades: handled below exactly as in the earlier cut (plan strengths)
    for k, al, A in plan.get(i, []):
        if k in handled or k in ('15', '16'): continue
        diff, mask, ed, logo = globals()[f'diff{k}']
        wd = cv2.warpAffine(diff, A, (W, H), flags=cv2.INTER_LINEAR)
        wm = cv2.warpAffine(mask, A, (W, H), flags=cv2.INTER_LINEAR)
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

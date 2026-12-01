# 생활공감정책 film, scene 2, 5기 section (25.133-35.2 s): every frame is redrawn from the three cleaned stills
# (newspaper logo removed, red screen label rewritten) with the ORIGINAL framing and timing: per frame, each photo's
# placement is measured in the original video (SIFT features matched to that photo's reference frame, RANSAC
# affine, smoothed over time) and which photo is on screen (and the mix during a dissolve) is measured too.
# Nothing is pasted onto moving footage, so nothing can slide or double.
#   python3 scripts/policy_5gi_rebuild.py   src_video/policy_scene2_edit3.mp4 -> src_video/policy_scene2_edit4.mp4
import subprocess
from pathlib import Path
import numpy as np, cv2

ROOT = Path(__file__).resolve().parents[1]
ORIG = ROOT / 'src_video' / 'policy_scene2.mp4'
SRC, OUT = ROOT / 'src_video' / 'policy_scene2_edit3.mp4', ROOT / 'src_video' / 'policy_scene2_edit4.mp4'
P = ROOT / 'parts' / 'policy'
W, H, FPS = 1620, 1080, 30
T0, T1 = 25.133, 35.2
rgb = lambda p: cv2.cvtColor(cv2.imread(str(p)), cv2.COLOR_BGR2RGB)
# reference frame (as in the original video) and its cleaned version; photo 1's label is taken from photo 2's
PH = {'1': (rgb(P / 'suit' / 'ref1.png'), rgb(P / 'txt' / 'fixed_p1_5gi.png')),
      '2': (rgb(P / 'suit' / 'ref2.png'), rgb(P / 'txt' / 'fixed_p4.png')),
      '8': (rgb(P / 'suit' / 'ref8.png'), rgb(P / 'txt' / 'fixed_p8.png'))}
LOGO = np.zeros((H, W), np.uint8); LOGO[835:1065, 1190:1525] = 1       # the burned-in logo (not part of any photo)
sift = cv2.SIFT_create(4000); bf = cv2.BFMatcher()
gry = lambda a: cv2.cvtColor(a, cv2.COLOR_RGB2GRAY)
KP = {k: sift.detectAndCompute(gry(r), (1 - LOGO) * 255) for k, (r, _) in PH.items()}
PIC = {k: cv2.erode((r.max(2) > 14).astype(np.uint8), np.ones((9, 9), np.uint8)).astype(np.float32) for k, (r, _) in PH.items()}
i0, i1 = int(np.ceil(T0 * FPS - 1e-6)), int(np.ceil(T1 * FPS - 1e-6))
raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(ORIG), '-vf', f'select=between(n\\,{i0}\\,{i1 - 1})', '-vsync', '0',
                      '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True, check=True).stdout
FR = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3); assert len(FR) == i1 - i0, len(FR)
TR = {k: {} for k in PH}
for n, f in enumerate(FR):
    kf, df = sift.detectAndCompute(gry(f), (1 - LOGO) * 255)
    for k in PH:
        kr, dr = KP[k]
        m = [a for a, b in bf.knnMatch(dr, df, k=2) if a.distance < 0.75 * b.distance]
        if len(m) < 25: continue
        A, inl = cv2.estimateAffine2D(np.float32([kr[x.queryIdx].pt for x in m]), np.float32([kf[x.trainIdx].pt for x in m]),
                                      method=cv2.RANSAC, ransacReprojThreshold=2.0)
        if A is not None and inl.sum() >= 25: TR[k][n] = A
for k in PH:                                          # smooth each run of consecutive frames
    ks = sorted(TR[k]); runs, cur = [], []
    for n in ks:
        if cur and n != cur[-1] + 1: runs.append(cur); cur = []
        cur.append(n)
    if cur: runs.append(cur)
    for run in runs:
        Pm = np.array([TR[k][n].ravel() for n in run]); pad = np.pad(Pm, ((3, 3), (0, 0)), mode='edge')
        for n, v in zip(run, [pad[j:j + 7].mean(0) for j in range(len(run))]): TR[k][n] = v.reshape(2, 3).astype(np.float32)
    print(f'photo {k}: placed in {len(TR[k])} frames', flush=True)
out_frames = []
log = []
for n, f in enumerate(FR):
    f = f.astype(np.float32); fb = cv2.GaussianBlur(f, (0, 0), 4)
    cand = []
    for k, (r, c) in PH.items():
        if n not in TR[k]: continue
        A = TR[k][n]
        V = cv2.warpAffine(PIC[k], A, (W, H)); wr = cv2.warpAffine(r.astype(np.float32), A, (W, H))
        sel = (V > 0.99) & (LOGO == 0); sel[::2] = False; sel[:, ::2] = False
        if sel.sum() < 5000: continue
        cc = np.corrcoef(fb[sel].ravel(), cv2.GaussianBlur(wr, (0, 0), 4)[sel].ravel())[0, 1]
        if cc < 0.5: continue
        cand.append(dict(k=k, cc=cc, V=V, wb=cv2.GaussianBlur(wr, (0, 0), 4),
                         we=cv2.warpAffine(c.astype(np.float32), A, (W, H), flags=cv2.INTER_CUBIC)))
    cand.sort(key=lambda c: -c['cc'])
    if not cand: out_frames.append(None); log.append(f'{(i0 + n) / FPS:.2f} -'); continue
    if len(cand) == 1 or cand[0]['cc'] > 0.97:       # one photo on screen
        c = cand[0]; Vs = cv2.GaussianBlur(c['V'], (0, 0), 1.5)[..., None]
        o = f * (1 - Vs) + c['we'] * Vs; log.append(f"{(i0 + n) / FPS:.2f} {c['k']} {c['cc']:.3f}")
    else:                                             # dissolve: frame = a * photo A + (1 - a) * photo B
        p, q = cand[0], cand[1]
        both = (p['V'] > 0.99) & (q['V'] > 0.99) & (LOGO == 0); both[::2] = False; both[:, ::2] = False
        d_ = (p['wb'][both] - q['wb'][both]).ravel()
        a = float(np.clip(np.dot((fb[both] - q['wb'][both]).ravel(), d_) / max(1e-6, np.dot(d_, d_)), 0, 1))
        Vb = cv2.GaussianBlur(p['V'] * q['V'], (0, 0), 1.5)[..., None]
        o = f * (1 - Vb) + (p['we'] * a + q['we'] * (1 - a)) * Vb
        log.append(f"{(i0 + n) / FPS:.2f} {p['k']}:{a:.2f} {q['k']}:{1 - a:.2f}")
    out_frames.append(np.clip(o, 0, 255).astype(np.uint8))
print('\n'.join(log[::5]))
dec = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', str(SRC), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                       '-c:v', 'libx264', '-crf', '12', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', str(OUT)], stdin=subprocess.PIPE)
i = 0
while True:
    b = dec.stdout.read(W * H * 3)
    if len(b) < W * H * 3: break
    if i0 <= i < i1 and out_frames[i - i0] is not None: b = out_frames[i - i0].tobytes()
    enc.stdin.write(b); i += 1
enc.stdin.close(); enc.wait(); print('ok', OUT.name, i, 'frames')

# 생활공감정책 film, scene 2, 5기 간담회 (photo 2 = wide, photo 8 = close-up of the same screen): the red label on the
# screen read garbled AI text -> "도민과 함께하는 경남" (rewritten stills: parts/policy/txt/fixed_p4.png, fixed_p8.png).
# The two photos zoom and cross-fade into each other, so per frame and per photo:
#  - the label is located by SIFT features of the screen around it, matched straight to that photo's reference frame
#    (RANSAC similarity), and checked (the warped reference must really match the frame there);
#  - how strongly that photo is on screen is measured from the screen title around the label (slope of the frame
#    against the warped reference), and the label is swapped by that share (fully replaced once it is alone).
#   python3 scripts/policy_label_fix.py [in] [out]  (default src_video/policy_scene2_edit2.mp4 -> ..._edit2b.mp4)
import subprocess, sys
from pathlib import Path
import numpy as np, cv2

ROOT = Path(__file__).resolve().parents[1]
ARGS = [a for a in sys.argv[1:] if not a.startswith('--')]
SRC = Path(ARGS[0]) if ARGS else ROOT / 'src_video' / 'policy_scene2_edit2.mp4'
OUT = Path(ARGS[1]) if len(ARGS) > 1 else ROOT / 'src_video' / 'policy_scene2_edit2b.mp4'
U, T = ROOT / 'parts' / 'policy' / 'suit', ROOT / 'parts' / 'policy' / 'txt'
W, H, FPS, TA, TB = 1620, 1080, 30, 26.0, 37.0
rgb = lambda p: cv2.cvtColor(cv2.imread(str(p)), cv2.COLOR_BGR2RGB)
PH = {  # photo: reference (old label), rewritten still, label box, feature area around it
    '2': (rgb(U / 'ref2.png'), rgb(T / 'fixed_p4.png'), (974, 273, 1117, 300), (700, 180, 1400, 420)),
    '8': (rgb(U / 'ref8.png'), rgb(T / 'fixed_p8.png'), (1040, 186, 1222, 217), (650, 60, 1500, 380)),
}
sift = cv2.SIFT_create(3000); bf = cv2.BFMatcher(); gry = lambda f: cv2.cvtColor(f, cv2.COLOR_RGB2GRAY)
P = {}
for k, (ref, fix, (x0, y0, x1, y1), (fx0, fy0, fx1, fy1)) in PH.items():
    fm = np.zeros((H, W), np.uint8); fm[fy0:fy1, fx0:fx1] = 255
    lab = np.zeros((H, W), np.float32); lab[y0 - 3:y1 + 3, x0 - 3:x1 + 4] = 1; lab = cv2.GaussianBlur(lab, (0, 0), 1.5)
    ring = np.zeros((H, W), np.uint8); ring[y0 - 25:y1 + 90, x0 - 260:x1 + 60] = 1; ring[y0 - 6:y1 + 6, x0 - 6:x1 + 60] = 0
    P[k] = (sift.detectAndCompute(gry(ref), fm), ref.astype(np.float32), fix.astype(np.float32), lab, ring.astype(np.float32))


def locate(k, f, kf, df):
    (kr, dr), ref, _, lab, ring = P[k]
    if df is None: return None
    m = [a for a, b in bf.knnMatch(dr, df, k=2) if a.distance < 0.75 * b.distance]
    if len(m) < 12: return None
    A, inl = cv2.estimateAffine2D(np.float32([kr[x.queryIdx].pt for x in m]), np.float32([kf[x.trainIdx].pt for x in m]),
                                         method=cv2.RANSAC, ransacReprojThreshold=2.0)
    if A is None or inl.sum() < 12: return None
    return A.astype(np.float32)


dec = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', str(SRC), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                       '-c:v', 'libx264', '-crf', '12', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', str(OUT)], stdin=subprocess.PIPE)
i = 0; log = []
while True:
    b = dec.stdout.read(W * H * 3)
    if len(b) < W * H * 3: break
    if TA * FPS <= i <= TB * FPS:
        f = np.frombuffer(b, np.uint8).reshape(H, W, 3).astype(np.float32)
        g8 = gry(np.clip(f, 0, 255).astype(np.uint8)); kf, df = sift.detectAndCompute(g8, None)
        # photos 2 and 8 show the same screen: only the better-fitting one places the label (two would double it)
        best = None
        for k in PH:
            A = locate(k, f, kf, df)
            if A is None: continue
            _, ref, fix, lab, ring = P[k]
            wg = cv2.warpAffine(ring, A, (W, H)) > 0.5
            if wg.sum() < 300 or cv2.warpAffine(lab, A, (W, H)).max() < 0.5: continue
            wr = cv2.warpAffine(ref, A, (W, H)); fr_, rr_ = f[wg].ravel(), wr[wg].ravel()
            c = np.corrcoef(fr_, rr_)[0, 1]
            if c >= 0.5 and (best is None or c > best[0]): best = (c, k, A, wr, fr_, rr_)
        done = []
        if best is not None:
            c, k, A, wr, fr_, rr_ = best; _, ref, fix, lab, ring = P[k]
            wf = cv2.warpAffine(fix, A, (W, H)); wl = cv2.warpAffine(lab, A, (W, H))
            w_ = float(np.clip(np.cov(fr_, rr_)[0, 1] / max(1e-6, np.var(rr_)), 0, 1))
            hard = float(np.clip((w_ - 0.7) / 0.12, 0, 1))
            soft = f + (wf - wr) * w_
            f = f * (1 - wl[..., None]) + (soft * (1 - hard) + wf * hard) * wl[..., None]
            done.append(f'{k}:{w_:.2f}/{c:.2f}')
        log.append(f'{i / FPS:.2f} ' + ' '.join(done)); b = np.clip(f, 0, 255).astype(np.uint8).tobytes()
    enc.stdin.write(b); i += 1
enc.stdin.close(); enc.wait()
print('\n'.join(log[::6])); print('ok', OUT.name, i, 'frames')

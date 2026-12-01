# 생활공감정책 film, scene 2, 5기 section (25.133-35.2 s): rebuilt from the three cleaned stills (newspaper logo removed,
# red screen label rewritten) as ONE continuous camera move: the three photos were taken from the same spot, so they
# are aligned to each other (SIFT, similarity) and a single slow push-in runs from the wide photo to the close-up,
# with the photos dissolving into each other on that shared framing. Nothing is pasted onto moving footage, so
# nothing can slide or double. Timing follows the original section.
#   python3 scripts/policy_5gi_rebuild.py   src_video/policy_scene2_edit3.mp4 -> src_video/policy_scene2_edit4.mp4
import subprocess
from pathlib import Path
import numpy as np, cv2
from PIL import Image
from scipy.interpolate import PchipInterpolator

ROOT = Path(__file__).resolve().parents[1]
SRC, OUT = ROOT / 'src_video' / 'policy_scene2_edit3.mp4', ROOT / 'src_video' / 'policy_scene2_edit4.mp4'
P = ROOT / 'parts' / 'policy'
W, H, FPS = 1620, 1080, 30
T0, T1, XF = 25.133, 35.2, 1.0
X0, X1 = 79, 1540                                   # picture area of the stills (black side bars outside)
rgb = lambda p: cv2.cvtColor(cv2.imread(str(p)), cv2.COLOR_BGR2RGB)
S1, S2, S8 = rgb(P / 'suit' / 'edit1_logo_only.png'), rgb(P / 'txt' / 'fixed_p4.png'), rgb(P / 'txt' / 'fixed_p8.png')
sift = cv2.SIFT_create(6000); bf = cv2.BFMatcher()


def align(a, b):
    """similarity mapping still a -> still b (3x3)"""
    ka, da = sift.detectAndCompute(cv2.cvtColor(a, cv2.COLOR_RGB2GRAY), None)
    kb, db = sift.detectAndCompute(cv2.cvtColor(b, cv2.COLOR_RGB2GRAY), None)
    m = [x for x, y in bf.knnMatch(da, db, k=2) if x.distance < 0.7 * y.distance]
    A, _ = cv2.estimateAffinePartial2D(np.float32([ka[x.queryIdx].pt for x in m]), np.float32([kb[x.trainIdx].pt for x in m]),
                                       method=cv2.RANSAC, ransacReprojThreshold=3)
    return np.vstack([A, [0, 0, 1]])


M2, M8 = align(S2, S1), align(S8, S1)               # photo -> photo-1 coordinates
# photo 1's red screen label is garbled too: take the rewritten one from photo 2 (same screen)
lab = np.zeros((H, W), np.float32); lab[268:305, 968:1124] = 1
lw = cv2.GaussianBlur(cv2.warpAffine(lab, M2[:2], (W, H)), (0, 0), 1.5)[..., None]
S1 = (S1 * (1 - lw) + cv2.warpAffine(S2, M2[:2], (W, H), flags=cv2.INTER_CUBIC) * lw).astype(np.uint8)
Image.fromarray(S1).save(P / 'txt' / 'fixed_p1_5gi.png')
# camera (photo-1 coordinates): centre and height of the 3:2 view; each photo is only seen inside its own picture
inner = lambda M: (lambda c: ((c[:, 0].min() + c[:, 0].max()) / 2, (c[:, 1].min() + c[:, 1].max()) / 2,
                              min(c[:, 1].max() - c[:, 1].min(), (c[:, 0].max() - c[:, 0].min()) / 1.5)))(
    cv2.transform(np.float32([[[X0 + 4, 4], [X1 - 4, 4], [X1 - 4, H - 4], [X0 + 4, H - 4]]]), M[:2])[0])
c1, c2, c8 = inner(np.eye(3)), inner(M2), inner(M8)
KT = [T0, 29.0, 31.6, T1]
KC = [c1, (c2[0], c2[1], c2[2] * 0.97), (c8[0], c8[1], c8[2] * 0.97), (c8[0], c8[1], c8[2] * 0.97 / 1.05)]
fx, fy = PchipInterpolator(KT, [k[0] for k in KC]), PchipInterpolator(KT, [k[1] for k in KC])
fh = PchipInterpolator(KT, np.log([k[2] for k in KC]))
print('views (cx, cy, h):', [tuple(round(float(v)) for v in k) for k in KC])
PH = [(S1, np.eye(3), T0, 29.0), (S2, M2, 30.0, 31.6), (S8, M8, 32.6, T1)]   # still, mapping, alone from, until
IMS = [Image.fromarray(s) for s, _, _, _ in PH]


def view(k, t):
    h = float(np.exp(fh(t))); s = h / H; cx, cy = float(fx(t)), float(fy(t))
    C = np.array([[s, 0, cx - s * W / 2], [0, s, cy - s * H / 2], [0, 0, 1]])   # output -> photo-1
    Mx = np.linalg.inv(PH[k][1]) @ C                                         # output -> photo k
    return np.asarray(IMS[k].transform((W, H), Image.AFFINE, tuple(Mx[:2].ravel()), resample=Image.BICUBIC), np.float32)


sm = lambda v: float(np.clip(v, 0, 1)) ** 2 * (3 - 2 * float(np.clip(v, 0, 1)))
dec = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', str(SRC), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                       '-c:v', 'libx264', '-crf', '12', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', str(OUT)], stdin=subprocess.PIPE)
i = 0; n = 0
while True:
    b = dec.stdout.read(W * H * 3)
    if len(b) < W * H * 3: break
    t = i / FPS
    if T0 - 1e-6 <= t < T1:
        k = max(j for j in range(len(PH)) if t >= PH[j][2] - (XF if j else 0.0))
        out = view(k, t)
        if k > 0 and t < PH[k][2]:
            w = sm((t - (PH[k][2] - XF)) / XF); out = view(k - 1, t) * (1 - w) + out * w
        b = np.clip(out, 0, 255).astype(np.uint8).tobytes(); n += 1
    enc.stdin.write(b); i += 1
enc.stdin.close(); enc.wait(); print('ok', OUT.name, i, 'frames,', n, 'rebuilt')

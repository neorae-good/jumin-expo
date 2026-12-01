# 생활공감정책 film: closing photo montage (producer's 35 photos, src_video/end_photos/zip, in file-number order).
#   python3 scripts/policy_photo_montage.py <total_seconds>   -> parts/policy/montage.mp4
# Each photo is shown whole (never cropped) over a blurred, dimmed copy of itself, with a slow push-in; neighbouring
# photos cross-dissolve. The step per photo is chosen so the montage fills total_seconds exactly (the film's second
# song ends with it). Frames are rendered here with sub-pixel (bicubic affine) zoom, so the push-in never jitters
# (ffmpeg's zoompan snaps to whole pixels and made the photos shake).
import glob, subprocess, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter, ImageEnhance

ROOT = Path(__file__).resolve().parents[1]
SRC = sorted(glob.glob(str(ROOT / 'src_video' / 'end_photos' / 'zip' / '*.jpg')))
OUT = ROOT / 'parts' / 'policy'
TOTAL = float(sys.argv[1]) if len(sys.argv) > 1 else 54.77
XF, FPS, W, H, S, ZOOM = 0.3, 30, 1920, 1080, 1.25, 0.04
n = len(SRC)
FIRST = float(__import__('os').environ.get('FIRST_EXTRA', '1.0'))   # the first photo stays this much longer (it
step = (TOTAL - XF - FIRST) / n                      # arrives under the film's 1 s dissolve); the others share the rest
T0 = lambda k: 0.0 if k == 0 else FIRST + k * step  # photo k fully on screen from here
dur = lambda k: (T0(k + 1) if k + 1 < n else TOTAL) - T0(k)
print(f'{n} photos, {step:.3f} s per photo step')
BW, BH = int(W * S), int(H * S)
imgs = []
for f in SRC:
    im = Image.open(f).convert('RGB')
    bg = im.copy(); r = max(BW / bg.width, BH / bg.height)
    bg = bg.resize((int(bg.width * r) + 1, int(bg.height * r) + 1), Image.LANCZOS)
    bg = bg.crop(((bg.width - BW) // 2, (bg.height - BH) // 2, (bg.width - BW) // 2 + BW, (bg.height - BH) // 2 + BH))
    bg = ImageEnhance.Brightness(bg.filter(ImageFilter.GaussianBlur(40))).enhance(0.45)
    fg = im.copy(); r = min(BW * 0.94 / fg.width, BH * 0.94 / fg.height); fg = fg.resize((int(fg.width * r), int(fg.height * r)), Image.LANCZOS)
    bg.paste(fg, ((BW - fg.width) // 2, (BH - fg.height) // 2)); imgs.append(bg)


def view(k, u):
    """photo k at progress u (0..1 of its clip): centred zoom 1 -> 1+ZOOM, sub-pixel, output W x H"""
    z = 1 + ZOOM * u
    sc = BW / W * (1 / z)                            # source pixels per output pixel
    cx, cy = BW / 2, BH / 2
    a, e = sc, sc; c, f = cx - sc * W / 2, cy - sc * H / 2
    return np.asarray(imgs[k].transform((W, H), Image.AFFINE, (a, 0, c, 0, e, f), resample=Image.BICUBIC), np.float32)


N = round(TOTAL * FPS)
# closing: white spreads from the centre over the last photo, then "생활공감정책 참여단" and the 경상남도 logo
END = float(__import__('os').environ.get('END_S', '3.0'))
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
RAD = np.clip(np.sqrt(((xx - W / 2) / (W * .75)) ** 2 + ((yy - H / 2) / (H * .7)) ** 2), 0, 1)[..., None]
lay = lambda f: (lambda a: (a[..., :3].astype(np.float32), a[..., 3:].astype(np.float32) / 255))(np.asarray(Image.open(OUT / f).convert('RGBA')))
TXT, LOGO = lay('endmark_text.png'), lay('endmark_logo.png')
sm = lambda v: float(np.clip(v, 0, 1)) ** 2 * (3 - 2 * float(np.clip(v, 0, 1)))
enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                        '-c:v', 'libx264', '-crf', '14', '-preset', 'medium', '-pix_fmt', 'yuv420p', str(OUT / 'montage.mp4')], stdin=subprocess.PIPE)
start = lambda k: max(0.0, T0(k) - XF)             # photo k fades in from here (its zoom starts here too)
clip = lambda k: dur(k) + (XF if k else 0.0)
for i in range(N):
    t = i / FPS
    k = max(j for j in range(n) if T0(j) <= t)       # photo fully on screen (photo k+1 fades in over its last XF)
    out = view(k, (t - start(k)) / clip(k))
    if k + 1 < n and t >= start(k + 1):               # dissolve into the next photo
        w = (t - start(k + 1)) / XF
        out = out * (1 - w) + view(k + 1, (t - start(k + 1)) / clip(k + 1)) * w
    w = sm((t - (TOTAL - END)) / (END - 0.8))
    if w > 0:
        A = np.clip(w * (1.3 - 0.6 * RAD) + w * w * 0.6 * RAD, 0, 1)
        out = out * (1 - A) + 255 * A
        for (rgb, al), o in ((TXT, sm((w - .55) / .45)), (LOGO, sm((w - .7) / .3))):
            if o > 0: out = out * (1 - al * o) + rgb * (al * o)
    enc.stdin.write(np.clip(out, 0, 255).astype(np.uint8).tobytes())
enc.stdin.close(); enc.wait(); print('ok montage.mp4', N, 'frames')

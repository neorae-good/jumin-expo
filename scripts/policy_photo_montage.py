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
step = (TOTAL - XF) / n                              # start-to-start time of consecutive photos
clip = step + XF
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
enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                        '-c:v', 'libx264', '-crf', '14', '-preset', 'medium', '-pix_fmt', 'yuv420p', str(OUT / 'montage.mp4')], stdin=subprocess.PIPE)
start = lambda k: max(0.0, k * step - XF)          # photo k fades in from here (its zoom starts here too)
for i in range(N):
    t = i / FPS
    k = min(n - 1, int(t / step))                    # photo fully on screen (photo k+1 fades in over its last XF)
    out = view(k, (t - start(k)) / clip)
    if k + 1 < n and t >= start(k + 1):               # dissolve into the next photo
        w = (t - start(k + 1)) / XF
        out = out * (1 - w) + view(k + 1, (t - start(k + 1)) / clip) * w
    enc.stdin.write(np.clip(out, 0, 255).astype(np.uint8).tobytes())
enc.stdin.close(); enc.wait(); print('ok montage.mp4', N, 'frames')

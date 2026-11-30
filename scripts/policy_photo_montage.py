# 생활공감정책 film: closing photo montage (producer's 35 photos, src_video/end_photos/zip, in file-number order).
#   python3 scripts/policy_photo_montage.py <total_seconds>   -> parts/policy/montage.mp4
# Each photo is shown whole (never cropped) over a blurred, dimmed copy of itself, with a slow push-in; neighbouring
# photos cross-dissolve. The step per photo is chosen so the montage fills total_seconds exactly (the film's second
# song ends with it).
import glob, subprocess, sys
from pathlib import Path
from PIL import Image, ImageFilter, ImageEnhance

ROOT = Path(__file__).resolve().parents[1]
SRC = sorted(glob.glob(str(ROOT / 'src_video' / 'end_photos' / 'zip' / '*.jpg')))
OUT = ROOT / 'parts' / 'policy'; TMP = OUT / '_montage'; TMP.mkdir(parents=True, exist_ok=True)
TOTAL = float(sys.argv[1]) if len(sys.argv) > 1 else 46.2
XF, FPS, W, H, S = 0.3, 30, 1920, 1080, 1.25          # S: oversampling for a clean slow zoom
n = len(SRC)
clip = (TOTAL + (n - 1) * XF) / n                     # length of each photo clip incl. its dissolves
print(f'{n} photos, {clip - XF:.3f} s per photo step, clip {clip:.3f} s')
BW, BH = int(W * S), int(H * S)
for k, f in enumerate(SRC):
    im = Image.open(f).convert('RGB')
    bg = im.copy(); r = max(BW / bg.width, BH / bg.height)
    bg = bg.resize((int(bg.width * r) + 1, int(bg.height * r) + 1), Image.LANCZOS)
    bg = bg.crop(((bg.width - BW) // 2, (bg.height - BH) // 2, (bg.width - BW) // 2 + BW, (bg.height - BH) // 2 + BH))
    bg = ImageEnhance.Brightness(bg.filter(ImageFilter.GaussianBlur(40))).enhance(0.45)
    fg = im.copy(); r = min(BW * 0.94 / fg.width, BH * 0.94 / fg.height); fg = fg.resize((int(fg.width * r), int(fg.height * r)), Image.LANCZOS)
    bg.paste(fg, ((BW - fg.width) // 2, (BH - fg.height) // 2)); bg.save(TMP / f'p{k:02d}.png')
ins, fc = [], []
frames = round(clip * FPS)
for k in range(n):
    ins += ['-loop', '1', '-framerate', str(FPS), '-t', f'{clip:.4f}', '-i', str(TMP / f'p{k:02d}.png')]
    # slow push-in 1.00 -> 1.04 around the centre
    fc.append(f"[{k}:v]zoompan=z='1+0.04*on/{frames}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s={W}x{H}:fps={FPS},"
              f"trim=duration={clip:.4f},setpts=PTS-STARTPTS,settb=1/{FPS},format=yuv420p[m{k}]")
prev, t = 'm0', 0.0
for k in range(1, n):
    t += clip - XF
    fc.append(f'[{prev}][m{k}]xfade=transition=fade:duration={XF}:offset={t:.4f}[x{k}]'); prev = f'x{k}'
subprocess.run(['ffmpeg', '-v', 'error', '-y', *ins, '-filter_complex', ';'.join(fc), '-map', f'[{prev}]', '-t', f'{TOTAL:.4f}',
                '-r', str(FPS), '-c:v', 'libx264', '-crf', '14', '-preset', 'medium', '-pix_fmt', 'yuv420p', str(OUT / 'montage.mp4')], check=True)
print('ok montage.mp4')

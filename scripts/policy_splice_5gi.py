# 생활공감정책 film: put the original 5기 photos (scene 2, 25.133-35.2 s = film 54.36-64.43 s) back into the FINISHED
# film without rendering it all again: only the GOP span around them (film 50.0-66.667 s, whole keyframe interval)
# is re-encoded; there the picture comes from the rebuilt scene-2 clip with the captions laid over exactly as in
# make_policy_v2.py, and the rest of the film's video and the whole sound track are copied unchanged.
#   python3 scripts/policy_splice_5gi.py   (deliverables/policy/생활공감정책_참여단_kyle_미리보기.mp4, in place)
import subprocess, sys, shutil
from pathlib import Path
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]; P = ROOT / 'parts' / 'policy'
FILM = ROOT / 'deliverables' / 'policy' / '생활공감정책_참여단_kyle_미리보기.mp4'
TMP = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'parts' / 'policy' / '_splice'; TMP.mkdir(exist_ok=True)
W, H, FPS = 1920, 1080, 30
K1, K2 = 50.0, 66.666667            # keyframes of the finished film around the section
R1, R2 = 53.96, 64.83               # frames replaced (the section with its dissolves, caption-free at R2)
B2 = 29.23                          # scene 2 starts here in the film
# captions in the span: (id, fade-in start a, fully gone b) -- same rule as make_policy_v2.py
CAPS = [('Q03b', 50.86, 54.75), ('Q04a', 54.83, 59.17), ('Q04b', 59.15, 63.64)]
CL = {c: np.asarray(Image.open(P / f'cap_{c}.png').convert('RGBA'), np.float32) for c, _, _ in CAPS}
src = FILM if not (TMP / 'film_before.mp4').exists() else TMP / 'film_before.mp4'
if src == FILM: shutil.copy(FILM, TMP / 'film_before.mp4'); src = TMP / 'film_before.mp4'
n1, n2 = round(K1 * FPS), round(K2 * FPS)
rd = lambda f, t0, n: subprocess.Popen(['ffmpeg', '-v', 'error', '-ss', f'{t0:.4f}', '-i', str(f), '-frames:v', str(n), '-f', 'rawvideo',
                                        '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
old = rd(src, K1, n2 - n1)
new = rd(P / 'fixed_s2.mp4', K1 - B2, n2 - n1)
enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                        '-c:v', 'libx264', '-b:v', '10M', '-maxrate', '14M', '-bufsize', '20M', '-preset', 'veryfast', '-g', str(n2 - n1),
                        '-pix_fmt', 'yuv420p', str(TMP / 'mid.mp4')], stdin=subprocess.PIPE)
check = []
for j in range(n2 - n1):
    T = (n1 + j) / FPS
    o = np.frombuffer(old.stdout.read(W * H * 3), np.uint8).reshape(H, W, 3)
    s = np.frombuffer(new.stdout.read(W * H * 3), np.uint8).reshape(H, W, 3).astype(np.float32)
    for c, a, b in CAPS:
        w = float(np.clip((T - a) / 0.25, 0, 1) * np.clip((b - T) / 0.25, 0, 1))
        if w > 0: al = CL[c][..., 3:] / 255 * w; s = s * (1 - al) + CL[c][..., :3] * al
    s = np.clip(s, 0, 255).astype(np.uint8)
    if not R1 <= T < R2:
        check.append(float(np.abs(s.astype(int) - o.astype(int)).mean())); s = o     # outside: the film as it was
    enc.stdin.write(s.tobytes())
enc.stdin.close(); enc.wait()
print(f'composite vs film outside the section: mean diff {np.mean(check):.2f} (max {np.max(check):.2f}) over {len(check)} frames')
cut = lambda o_, a_, b_: subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(src)] + (['-ss', str(a_)] if a_ else []) + (['-to', str(b_)] if b_ else []) +
                                       ['-map', '0:v', '-c', 'copy', str(TMP / o_)], check=True)
cut('pre.mp4', None, K1); cut('post.mp4', K2, None)
(TMP / 'list.txt').write_text(''.join(f"file '{TMP / x}'\n" for x in ('pre.mp4', 'mid.mp4', 'post.mp4')))
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(TMP / 'list.txt'), '-i', str(src),
                '-map', '0:v', '-map', '1:a', '-c', 'copy', '-movflags', '+faststart', str(FILM)], check=True)
print('ok', FILM.name)

# 생활공감정책 film, scene 2: the 5기 section (25.133-35.2 s) is left exactly as in the producer's original video
# (logo and screen label untouched, producer's choice). Copies those frames back from the original.
#   python3 scripts/policy_5gi_original.py   src_video/policy_scene2_edit3.mp4 -> src_video/policy_scene2_edit4.mp4
import subprocess
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; V = ROOT / 'src_video'
W, H, FPS, T0, T1 = 1620, 1080, 30, 25.133, 35.2
a = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', str(V / 'policy_scene2_edit3.mp4'), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
o = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', str(V / 'policy_scene2.mp4'), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
e = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                     '-c:v', 'libx264', '-crf', '12', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', str(V / 'policy_scene2_edit4.mp4')], stdin=subprocess.PIPE)
i = n = 0
while True:
    x, y = a.stdout.read(W * H * 3), o.stdout.read(W * H * 3)
    if len(x) < W * H * 3: break
    if T0 - 1e-6 <= i / FPS < T1 and len(y) == W * H * 3: x = y; n += 1
    e.stdin.write(x); i += 1
e.stdin.close(); e.wait(); print('ok policy_scene2_edit4.mp4', i, 'frames,', n, 'from the original')

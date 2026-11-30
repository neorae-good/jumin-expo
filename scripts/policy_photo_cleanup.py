# 생활공감정책 film, scene 2 photos: small clean-ups on top of the logo-only edits
#   python3 scripts/policy_photo_cleanup.py   -> parts/policy/suit/edit{2,3,8,10}_logo_only.png (+ cand sheets in fix/)
# - 5기 heart photo (2) and its close-up (8): the pale slanted ceiling panel at the top right is redrawn as
#   wooden ceiling / wall (SD 1.5 inpainting, polygon mask)
# - 6기 workshop photos (3, 10): the banner's mirrored reflection on the dark glass strip under it is removed by
#   replacing each row of the strip with its wide running median (the strip is plain; the letters are the outliers)
import os, sys
from pathlib import Path
import numpy as np, cv2, torch
from PIL import Image, ImageFilter
from scipy.ndimage import median_filter, gaussian_filter

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / 'parts' / 'policy' / 'suit'; F = D / 'fix'; F.mkdir(exist_ok=True)
base = lambda k: Image.open(D / (f'edit{k}_logo_only.png' if (D / f'edit{k}_logo_only.png').exists() and k in ('2', '8')
                                 else f'ref{k}.png')).convert('RGB')


def strip(k, x0, x1, y0, y1):
    a = np.asarray(base(k), np.float32).copy()
    band = a[y0:y1, x0 - 150:x1 + 150]
    med = median_filter(band, size=(3, 241, 1), mode='nearest')
    med = gaussian_filter(med, (1.0, 8, 0))
    rng = np.random.default_rng(1); med += rng.normal(0, 1.6, med.shape)
    w = np.ones(band.shape[:2], np.float32)
    w[:, :150] = np.linspace(0, 1, 150); w[:, -150:] = np.linspace(1, 0, 150)
    e = 3; w[:e] *= np.linspace(0.3, 1, e)[:, None]; w[-e:] *= np.linspace(1, 0.3, e)[:, None]
    a[y0:y1, x0 - 150:x1 + 150] = band * (1 - w[..., None]) + med * w[..., None]
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def sd(k, poly, prompt, seeds):
    from diffusers import StableDiffusionInpaintPipeline
    torch.set_num_threads(4)
    pipe = sd.pipe = getattr(sd, 'pipe', None) or StableDiffusionInpaintPipeline.from_pretrained(
        'stable-diffusion-v1-5/stable-diffusion-inpainting', variant='fp16', torch_dtype=torch.float32,
        safety_checker=None, requires_safety_checker=False)
    pipe.set_progress_bar_config(disable=True)
    img = base(k); full = np.zeros((img.height, img.width), np.uint8)
    cv2.fillPoly(full, [np.array(poly, np.int32)], 255); full = cv2.dilate(full, np.ones((9, 9), np.uint8))
    ys, xs = np.nonzero(full); x0, y0, x1, y1 = xs.min(), ys.min(), xs.max(), ys.max()
    m = int(max(x1 - x0, y1 - y0) * 0.6)
    cx0, cy0, cx1, cy1 = max(0, x0 - m), max(0, y0 - m), min(img.width, x1 + m), min(img.height, y1 + m)
    crop = img.crop((cx0, cy0, cx1, cy1)); mask = Image.fromarray(full).crop((cx0, cy0, cx1, cy1))
    s = 512 / max(crop.size); W8, H8 = int(crop.width * s) // 8 * 8, int(crop.height * s) // 8 * 8
    soft = mask.filter(ImageFilter.GaussianBlur(4))
    outs = []
    for sd_ in seeds:
        o = pipe(prompt=prompt, negative_prompt='white panel, wall corner, slanted, text, letters, person, lamp, blurry, lowres, painting',
                 image=crop.resize((W8, H8), Image.LANCZOS), mask_image=mask.resize((W8, H8)), width=W8, height=H8,
                 num_inference_steps=30, guidance_scale=7.5, strength=1.0,
                 generator=torch.Generator().manual_seed(sd_)).images[0].resize(crop.size, Image.LANCZOS)
        r = img.copy(); r.paste(Image.composite(o, crop, soft), (cx0, cy0)); outs.append(r)
        r.save(F / f'edit{k}_s{sd_}.png'); r.crop((cx0, cy0, cx1, cy1)).save(F / f'edit{k}_s{sd_}_crop.png')
    return outs


what = sys.argv[1:] or ['3', '10', '2', '8']
if '3' in what: strip('3', 345, 1180, 234, 278).save(F / 'edit3_strip.png')
if '10' in what: strip('10', 345, 1180, 234, 276).save(F / 'edit10_strip.png')
CEIL = 'wooden slat ceiling over a beige wood panel wall, indoor conference hall, realistic photo'
seeds = [int(s) for s in os.environ.get('SEEDS', '0,1,2').split(',')]
if '2' in what: sd('2', [(1238, 230), (1542, 48), (1542, 232)], CEIL, seeds)
if '8' in what: sd('8', [(1372, 126), (1500, 40), (1500, 0), (1542, 0), (1542, 126)], CEIL, seeds)
print('ok')

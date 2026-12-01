# 생활공감정책 film: garbled AI text on posters/screens -> erased (background filled) and rewritten in correct Korean.
#   python3 scripts/policy_text_fix.py   -> parts/policy/txt/fixed_p<k>.png (stills for review first)
# each job: (photo, erase box, text-pixel rule, [new text items]); a text item is
#   dict(t=lines, xy=(x, y) top-left, font, size, fill, gap (line spacing factor), rot (deg), align)
from pathlib import Path
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = Path(__file__).resolve().parents[1]; D = ROOT / 'parts' / 'policy' / 'txt'; FD = ROOT / 'fonts_dl'
FONT = {'sans': FD / 'pre' / 'Pretendard-SemiBold.ttf', 'bold': FD / 'pre' / 'Pretendard-Bold.ttf', 'pen': FD / 'pen' / 'NanumPenScript.ttf'}


def erase(img, box, rule='dark', grow=3):
    """text pixels inside box (differ from the local background) -> filled from their surroundings"""
    x0, y0, x1, y1 = box
    a = np.asarray(img).copy(); roi = a[y0:y1, x0:x1].astype(np.float32)
    bg = cv2.medianBlur(a[y0:y1, x0:x1], 21).astype(np.float32)
    lum = lambda v: v[..., 0] * .3 + v[..., 1] * .59 + v[..., 2] * .11
    d = np.abs(roi - bg).max(2)
    if rule == 'dark': m = (lum(bg) - lum(roi) > 18)
    elif rule == 'light': m = (lum(roi) - lum(bg) > 18)
    else: m = d > 22
    m = cv2.dilate(m.astype(np.uint8) * 255, np.ones((grow * 2 + 1, grow * 2 + 1), np.uint8))
    full = np.zeros(a.shape[:2], np.uint8); full[y0:y1, x0:x1] = m
    out = cv2.inpaint(cv2.cvtColor(a, cv2.COLOR_RGB2BGR), full, 9, cv2.INPAINT_TELEA)
    return Image.fromarray(cv2.cvtColor(out, cv2.COLOR_BGR2RGB))


def fill_box(img, box):
    """whole box -> filled from its border (for text on flat panels)"""
    x0, y0, x1, y1 = box; a = cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)
    m = np.zeros(a.shape[:2], np.uint8); m[y0:y1, x0:x1] = 255
    return Image.fromarray(cv2.cvtColor(cv2.inpaint(a, m, 15, cv2.INPAINT_TELEA), cv2.COLOR_BGR2RGB))


def solid(img, box):
    """box -> its own background colour (the median of its non-text pixels), softly blended at the edge"""
    x0, y0, x1, y1 = box; a = np.asarray(img).astype(np.float32).copy(); r = a[y0:y1, x0:x1]
    lum = r @ np.array([.3, .59, .11]); c = np.median(r.reshape(-1, 3), 0)
    w = np.ones(r.shape[:2], np.float32); e = 3
    w[:e] *= np.linspace(.3, 1, e)[:, None]; w[-e:] *= np.linspace(1, .3, e)[:, None]; w[:, :e] *= np.linspace(.3, 1, e); w[:, -e:] *= np.linspace(1, .3, e)
    a[y0:y1, x0:x1] = r * (1 - w[..., None]) + (c + np.random.default_rng(0).normal(0, 2, r.shape)) * w[..., None]
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def write(img, it, soft=0.7):
    f = ImageFont.truetype(str(FONT[it.get('font', 'sans')]), it['size'])
    lines = it['t'].split('\n'); gap = it.get('gap', 1.35)
    W = max(int(f.getlength(l)) for l in lines) + 20; H = int(it['size'] * (gap * (len(lines) - 1) + 1.3)) + 20
    lay = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    for i, l in enumerate(lines):
        x = 10 + ((W - 20 - f.getlength(l)) / 2 if it.get('align') == 'center' else 0)
        d.text((x, 10 + i * it['size'] * gap), l, font=f, fill=it['fill'])
        for seg in it.get('color_spans', []):          # (line, start char, end char, colour)
            if seg[0] == i: d.text((x + f.getlength(l[:seg[1]]), 10 + i * it['size'] * gap), l[seg[1]:seg[2]], font=f, fill=seg[3])
    if it.get('rot'): lay = lay.rotate(it['rot'], expand=True, resample=Image.BICUBIC)
    lay = lay.filter(ImageFilter.GaussianBlur(soft))
    img = img.convert('RGBA'); img.alpha_composite(lay, (int(it['xy'][0]) - 10, int(it['xy'][1]) - 10)); return img.convert('RGB')


JOBS = {
    1: dict(erase=[((272, 492, 455, 600), 'dark'), ((1140, 372, 1375, 432), 'dark')],
            text=[dict(t='개인의 행복을\n경남모니터단\n주부들이 지킵니다', xy=(282, 497), size=21, fill=(45, 45, 45), gap=1.45),
                  dict(t='경남 도민 모두가\n함께 만들어 갑니다.', xy=(1158, 374), font='pen', size=27, fill=(40, 40, 40), gap=0.95)]),
    2: dict(erase=[((1112, 305, 1455, 352), 'any'), ((1165, 356, 1398, 398), 'dark'), ((204, 172, 296, 209), 'light'),
                   ((1161, 186, 1245, 216), 'dark'), ((1298, 200, 1438, 218), 'dark'), ((1506, 466, 1592, 612), 'any')],
            text=[dict(t='경남 주부들의 감성으로', xy=(1131, 309), font='bold', size=35, fill=(40, 45, 45), color_spans=[(0, 0, 5, (200, 30, 50)), (0, 8, 10, (200, 30, 50))]),
                  dict(t='정책을 가꾸어 갑니다', xy=(1180, 359), size=29, fill=(40, 45, 45)),
                  dict(t='녹색성장 1번지\n녹색선진 경남', xy=(206, 176), font='bold', size=10, fill=(235, 240, 245), gap=1.2),
                  dict(t='서민을 섬기는\n경상남도 도정', xy=(1164, 188), font='bold', size=11, fill=(30, 30, 35), gap=1.1),
                  dict(t='푸른 경남, 함께 만들어요!', xy=(1305, 202), size=12, fill=(35, 70, 80)),
                  dict(t='경남 주부들의 감성\n가꾸어 가는 희망', xy=(1503, 468), font='bold', size=14, fill=(35, 35, 40), gap=1.5, rot=-70,
                       color_spans=[(0, 0, 10, (210, 40, 70))])]),
    3: dict(erase=[((1580, 318, 1690, 358), 'dark'), ((1575, 388, 1695, 432), 'dark'), ((1595, 474, 1660, 498), 'light')], fill=[(1606, 180, 1700, 238)],
            text=[dict(t='우편물 접수', xy=(1593, 322), font='bold', size=23, fill=(45, 50, 65)),
                  dict(t='등기·소포 접수', xy=(1580, 395), font='bold', size=22, fill=(45, 50, 65)),
                  dict(t='시작하기', xy=(1606, 477), font='bold', size=15, fill=(235, 245, 235)),
                  dict(t='우체국', xy=(1612, 183), font='bold', size=22, fill=(40, 40, 45)),
                  dict(t='KOREA POST', xy=(1613, 213), font='bold', size=10, fill=(70, 70, 75))], soft=1.3),
    4: dict(solid=[(974, 273, 1117, 300)],
            text=[dict(t='도민과 함께하는 경남', xy=(979, 277), font='bold', size=15, fill=(250, 245, 245))]),
    8: dict(solid=[(1040, 186, 1222, 217)],                          # the same screen in the close-up (photo 8)
            text=[dict(t='도민과 함께하는 경남', xy=(1046, 190), font='bold', size=20, fill=(250, 245, 245))]),
}

if __name__ == '__main__':
    import sys
    for k in [int(a) for a in sys.argv[1:]] or JOBS:
        j = JOBS[k]; img = Image.open(D / f'p{k}.png').convert('RGB')
        for box, rule in j.get('erase', []): img = erase(img, box, rule)
        for box in j.get('fill', []): img = fill_box(img, box)
        for box in j.get('solid', []): img = solid(img, box)
        for it in j.get('text', []): img = write(img, it, j.get('soft', 0.7))
        img.save(D / f'fixed_p{k}.png'); print('ok', k)

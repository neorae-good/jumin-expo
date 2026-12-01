# 생활공감정책 film: caption line breaks by one rule, so the captions look alike from line to line
#   python3 scripts/policy_cap_wrap.py [--write]   (narr/policy2..5/script.json "cap"/"caps")
# - 22 characters or more: two lines of about equal length (a break after a comma is preferred a little,
#   never inside a gold *phrase*); shorter: one line
import json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]


def wrap(c):
    s = c.replace('\n', ' ').strip()
    if len(s) < 22: return s
    best = None
    for m in re.finditer(' ', s):
        i = m.start()
        if s[:i].count('*') % 2: continue                    # inside *gold*
        a, b = s[:i], s[i + 1:]
        la, lb = len(a.replace('*', '')), len(b.replace('*', ''))
        sc = abs(la - lb) - (4 if a.endswith(',') else 0) + (3 if lb < la - 2 else 0)   # second line not much shorter
        if best is None or sc < best[0]: best = (sc, a + '\n' + b)
    return best[1]


for d in ['policy2', 'policy3', 'policy4', 'policy5']:
    p = ROOT / 'narr' / d / 'script.json'; xs = json.load(open(p, encoding='utf-8'))
    for x in xs:
        key = 'caps' if 'caps' in x else 'cap'
        new = [wrap(c) for c in x['caps']] if key == 'caps' else wrap(x['cap'])
        for c in (new if key == 'caps' else [new]): print(x['id'], ' | '.join(f"{l}({len(l.replace('*', ''))})" for l in c.split('\n')))
        x[key] = new
    if '--write' in sys.argv: json.dump(xs, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

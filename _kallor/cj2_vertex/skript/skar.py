# Används på levererade ark tills motorns arkskärare (MOTOR-RAPPORT punkt 35) klarar GPT-arken. Kör: python3 skar.py <bild> <ARK/ark.md> <utmapp>
# Skär ett levererat GPT-ark till rena rutor i arkets egna mått: hittar rutnätet ur magentan, mäter konstpixeln,
# samplar varje konstpixel i mitten av sitt block, snäpper till paletten och lägger figuren nere i mitten av rutan.
import os, sys, re, json, numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # palett.py bredvid skriptet, också med python -I och på Windows
from palett import PALETT, rgb
src, block, ut = sys.argv[1], sys.argv[2], sys.argv[3]
txt = open(block, encoding='utf-8').read()
W, H = int(re.search(r'NATIVE_W = (\d+)', txt).group(1)), int(re.search(r'NATIVE_H = (\d+)', txt).group(1))
KOL, RAD = map(int, re.search(r'GRID = (\d+) columns x (\d+) rows', txt).groups())
# Vertex-bilderna (vertex.py) har ett magenta mellanrum på GUTTER konstpixlar till höger om och under varje ruta, så att
# motiven aldrig rör varandra. Rutnätets steg är då (mått + GUTTER) konstpixlar. GPT-arken har inget (0).
m = re.search(r'GUTTER = (\d+)', txt); G = int(m.group(1)) if m else 0
# Vertex-körningen vet hur stor en konstpixel blev (beställd skala gånger svarets storlek delat med den beställda):
# ART_PIXEL. Den gäller längs en axel med en enda ruta, där inga mittpunkter finns att mäta steget mellan.
m = re.search(r'ART_PIXEL = ([\d.]+)', txt); AP = float(m.group(1)) if m else None
celler = re.findall(r'^r(\d+)c(\d+) (\S+?):', txt, re.M)
a = np.asarray(Image.open(src).convert('RGB')).astype(int)
bg = ((a[:, :, 0] - a[:, :, 1] > 70) & (a[:, :, 2] - a[:, :, 1] > 70) & (np.abs(a[:, :, 0] - a[:, :, 2]) < 90))
fg = ~bg
def spann(v):
    out = []; inn = False
    for i, x in enumerate(v):
        if x and not inn: s = i; inn = True
        if not x and inn: out.append((s, i)); inn = False
    if inn: out.append((s, len(v)))
    return out
# Rutnätet ur arkblocket (GRID). Magentaspalterna mellan motiven ger rutorna; går de inte att se (motiv som rör
# varandra, som marktiles) delas duken jämnt efter GRID.
# Rutnätet står uppe till vänster i bilden (arkblockets "grid size"); GPT sprider ibland ut det över hela bilden.
# Därför: rutnätets yta = det förskjutna rutnätet om bilden är i skala, annars ytan som motiven täcker.
def jamnt(n, a0, a1): return [(round(a0 + i * (a1 - a0) / n), round(a0 + (i + 1) * (a1 - a0) / n)) for i in range(n)]
m = re.search(r'grid size = (\d+) x (\d+) px', txt)
GW, GH = (int(m.group(1)), int(m.group(2))) if m else (a.shape[1], a.shape[0])
kol = spann(fg.sum(0) > 0); rad = spann(fg.sum(1) > 0)
def omrade(axel, G, L):
    # Rutnätet uppe till vänster om motiven ligger inom det (GPT följde måttet), annars motivens hela utsträckning.
    v = np.nonzero(fg.any(axis=axel))[0]
    if len(v) == 0: return 0, L
    if v.max() < G * 1.04: return 0, min(G, L)
    return 0, L
jamn_kol = len(kol) != KOL; jamn_rad = len(rad) != RAD  # jämnt delade rutor är hela steg, mellanrummet inräknat
if jamn_kol: kol = jamnt(KOL, *omrade(0, GW, a.shape[1]))
if jamn_rad: rad = jamnt(RAD, *omrade(1, GH, a.shape[0]))
if bg.mean() < 0.05: sys.exit(f'bara {bg.mean():.0%} magenta: bakgrunden är inte #FF00FF, beställ om arket')
# konstpixeln: perioden i kanternas läge (FFT), per axel
def period(ax):
    d = np.abs(np.diff(a, axis=ax)).sum(2) > 80
    sig = d.sum(axis=0 if ax == 1 else 1).astype(float); sig -= sig.mean()
    f = np.abs(np.fft.rfft(sig)); fr = np.fft.rfftfreq(len(sig)); m = (fr > 1 / 9) & (fr < 1 / 2.5)
    return 1 / fr[np.argmax(f * m)]
s = (period(1) + period(0)) / 2
# Rutans egen skala: cellens bredd och höjd i bilden delat med rutans mått. Ett äkta pixelark har konstpixeln lika med
# den. En målning i pixelstil (GPT-ark från ChatGPT-appen, webp 2026-12-08) har ingen äkta pixelperiod: FFT:n fastnar
# då på penseldrag och rutorna blir för små. Skiljer de mer än 15 % skärs arket som målning: konstpixeln blir rutans
# skala och varje konstpixel medelvärdet av sin yta (BOX), i stället för ett prov i mitten.
def steg(sp, n, matt, jamn):
    """Konstpixelns storlek längs en axel. Flera rutor: mittpunkternas medelavstånd delat med steget (mått + GUTTER).
    En ruta: dess spann delat med måttet (motivet) eller med steget (en jämnt delad ruta har mellanrummet med)."""
    if len(sp) < 2: return AP if AP else (sp[0][1] - sp[0][0]) / (matt + G if jamn else matt)
    c = [(a0 + b) / 2 for a0, b in sp]
    return (c[-1] - c[0]) / (len(sp) - 1) / (matt + G)
sg = (steg(kol, KOL, W, jamn_kol) + steg(rad, RAD, H, jamn_rad)) / 2
malning = abs(s - sg) / sg > 0.15
if malning: s = sg
P = np.array([rgb(c) for c in PALETT])
def lab(x):
    x = x / 255.0
    x = np.where(x > 0.04045, ((x + 0.055) / 1.055) ** 2.4, x / 12.92)
    M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = x @ M.T / np.array([0.9505, 1.0, 1.089])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[:, 1] - 16, 500 * (f[:, 0] - f[:, 1]), 200 * (f[:, 1] - f[:, 2])], 1)
PL = lab(P.astype(float))
def snap(px):
    d = ((lab(px.astype(float))[:, None, :] - PL[None, :, :]) ** 2).sum(2)
    return P[d.argmin(1)]
rapport = {'kalla': src, 'konstpixel': round(s, 3), 'malning': bool(malning), 'rutor': {}}
for r, c, cid in celler:
    if cid.startswith('EMPTY'): continue
    if int(r) > RAD or int(c) > KOL: sys.exit(f'{cid}: r{r}c{c} ligger utanför GRID {KOL}x{RAD}')
    X0, X1 = kol[int(c) - 1]; Y0, Y1 = rad[int(r) - 1]
    ys0, xs0 = np.nonzero(fg[Y0:Y1, X0:X1])
    if len(ys0) == 0:
        rapport['rutor'][cid] = {'fel': 'tom ruta'}; continue
    x0, x1 = X0 + xs0.min(), X0 + xs0.max() + 1; y0, y1 = Y0 + ys0.min(), Y0 + ys0.max() + 1
    w = max(1, round((x1 - x0) / s)); h = max(1, round((y1 - y0) / s))
    if w > W or h > H:
        rapport['rutor'][cid] = {'fel': f'motivet är {w}x{h}, större än rutan {W}x{H}'}; continue
    ys = (y0 + (np.arange(h) + 0.5) * (y1 - y0) / h).astype(int); xs = (x0 + (np.arange(w) + 0.5) * (x1 - x0) / w).astype(int)
    sub = a[ys][:, xs]; m = fg[ys][:, xs]
    if malning:  # medelvärdet av varje konstpixels yta, bara över motivets pixlar (magentan blandas inte in)
        ruta = a[y0:y1, x0:x1].astype(float); mm = fg[y0:y1, x0:x1].astype(float)
        sub = np.stack([np.asarray(Image.fromarray((ruta[..., k] * mm).astype(np.float32)).resize((w, h), Image.BOX))
                        for k in range(3)], 2)
        tack = np.asarray(Image.fromarray(mm.astype(np.float32)).resize((w, h), Image.BOX))
        m = tack > 0.5
        sub = (sub / np.maximum(tack, 1e-6)[..., None]).clip(0, 255).astype(int)
    px = snap(sub.reshape(-1, 3)).reshape(h, w, 3)
    duk = np.zeros((H, W, 4), np.uint8)
    # Marktiles och ikoner står i mitten av rutan; figurer, hus och föremål på fotpunkten nere i mitten.
    mitten = cid.startswith(('tile_', 'icon_', 'ui_', 'item_')) or 'ikon' in block
    ox = (W - w) // 2; oy = (H - h) // 2 if mitten else max(0, H - h - 1)
    duk[oy:oy + h, ox:ox + w, :3] = px; duk[oy:oy + h, ox:ox + w, 3] = np.where(m, 255, 0)
    Image.fromarray(duk, 'RGBA').save(f'{ut}/{cid}.png')
    rapport['rutor'][cid] = {'storlek': [w, h], 'farger': int(len({tuple(p) for p in px[m]}))}
json.dump(rapport, open(f'{ut}/rapport.json', 'w'), indent=1)
fel = {k: v['fel'] for k, v in rapport['rutor'].items() if 'fel' in v}
if fel: print('FEL i', len(fel), 'rutor:', fel)
print('konstpixel', round(s, 2), 'målning' if malning else 'pixelark', 'rutor', len(rapport['rutor']), 'storlekar', sorted({tuple(v['storlek']) for v in rapport['rutor'].values() if 'storlek' in v})[:6])

# Arkskäraren för Vertex-bilderna (VERTEX/vertex_kor.py). Kör: python skar_vertex.py <bild> <block.md> <utmapp>
# Geminis bildmodeller följer inte ett rutnät på pixeln (johannes första körning 2026-12-08): de fyller hela bilden,
# ritar ibland linjer eller ramar mellan rutorna, lägger en ljus platta eller ett grått "genomskinligt" rutmönster bakom
# motiven, ritar fler rader än beställt och ritar i en annan skala. Därför letar den här skäraren upp motiven själv
# i stället för att lita på rutnätets mått:
#   1. Bakgrunden är magenta. Tunna linjer genom bilden (rutnät, ramar) räknas som bakgrund.
#   2. Bilden delas i rader och rutor efter magentan mellan motiven.
#   3. En enfärgad platta eller ett rutmönster runt ett motiv (färgen längs rutans kant) fylls bort från kanten.
#   4. Raderna paras med blockets rader (rader med motiv, i ordning); ritade modellen fler rader än beställt tas de
#      första som har rätt antal motiv, och det skrivs som varning. Motiv som fallit isär (gnistor) slås ihop.
#   5. Konstpixeln: den beställda (ART_PIXEL), eller större om något motiv annars inte ryms i sin ruta.
#   6. Varje konstpixel är medelvärdet av sin yta (bara motivets pixlar), snäppt till paletten; motivet läggs nere i
#      mitten av rutan (figurer, hus, föremål) eller i mitten (mark, ikoner, effekter), som skar.py gör.
# Skriver <ruta>.png (RGBA, rutans mått) och rapport.json (fel och varningar per ruta).
import os, sys, re, json
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from palett import PALETT, rgb

TOM = 'EMPTY'


def las_block(txt):
    W, H = (int(re.search(rf'NATIVE_{k} = (\d+)', txt).group(1)) for k in 'WH')
    KOL, RAD = map(int, re.search(r'GRID = (\d+) columns x (\d+) rows', txt).groups())
    m = re.search(r'ART_PIXEL = ([\d.]+)', txt)
    AP = float(m.group(1)) if m else float(re.search(r'SCALE = (\d+)', txt).group(1))
    celler = [(int(r), int(c), cid) for r, c, cid in re.findall(r'^r(\d+)c(\d+) (\S+?):', txt, re.M)]
    namn = re.search(r'^SHEET (\S+)', txt, re.M).group(1)
    return W, H, KOL, RAD, AP, celler, namn


def magenta(a):
    return (a[..., 0] - a[..., 1] > 70) & (a[..., 2] - a[..., 1] > 70) & (np.abs(a[..., 0] - a[..., 2]) < 90)


def spann(v, minst=1):
    """Sammanhängande sanna avsnitt i v som [start, slut), kortare än minst tas bort."""
    v = np.asarray(v, bool)
    d = np.diff(np.concatenate([[0], v.astype(np.int8), [0]]))
    s, e = np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]
    return [(int(x), int(y)) for x, y in zip(s, e) if y - x >= minst]


def ta_bort_linjer(bg):
    """Tunna linjer (rutnät och ramar): rader eller kolumner där minst hälften är motiv men grannarna några pixlar bort
    nästan inte är det. Tjockleken får vara högst 1,5 % av bilden."""
    bg = bg.copy()
    for ax in (0, 1):
        fg = ~bg
        andel = fg.mean(axis=1 - ax) if ax == 0 else fg.mean(axis=0)
        L = len(andel); tjock = max(3, int(L * 0.015))
        for s, e in spann(andel >= 0.5):
            if e - s > tjock: continue
            fore = andel[max(0, s - 4):max(0, s - 2)]; efter = andel[min(L, e + 2):min(L, e + 4)]
            grann = np.concatenate([fore, efter])
            if len(grann) == 0 or grann.max() < 0.5 * andel[s:e].mean():
                if ax == 0: bg[s:e, :] = True
                else: bg[:, s:e] = True
    return bg


def fyll_fran_kanten(kand):
    """Pixlar i kand som hänger ihop med lådans kant (fyrgrannar), med upprepad utvidgning."""
    nad = np.zeros_like(kand)
    nad[0, :] = kand[0, :]; nad[-1, :] = kand[-1, :]; nad[:, 0] |= kand[:, 0]; nad[:, -1] |= kand[:, -1]
    while True:
        ny = nad.copy()
        ny[1:, :] |= nad[:-1, :]; ny[:-1, :] |= nad[1:, :]; ny[:, 1:] |= nad[:, :-1]; ny[:, :-1] |= nad[:, 1:]
        ny &= kand
        if (ny == nad).all(): return nad
        nad = ny


def ta_bort_platta(a, bg, y0, y1, x0, x1):
    """En platta eller ett rutmönster runt motivet: de högst två färger som täcker minst 70 % av lådans kant fylls bort
    från kanten. Görs bara om det tar minst 15 % av lådan (annars är kanten motivet självt)."""
    del_ = a[y0:y1, x0:x1]; b = bg[y0:y1, x0:x1]
    # ringen några pixlar in från lådans kant: ytterst är färgen blandad med magentan intill
    i = max(2, round(min(b.shape) * 0.02))
    if min(b.shape) <= 2 * i + 2: return
    kant = np.concatenate([del_[i], del_[-1 - i], del_[:, i], del_[:, -1 - i]])
    kantbg = np.concatenate([b[i], b[-1 - i], b[:, i], b[:, -1 - i]])
    kant = kant[~kantbg]
    if len(kant) < 8: return
    # kantens färger i grupper (inom 45 i RGB-summa): rutmönstrets två grå och plattans nyanser blir var sin grupp
    medel, kvar_ = [], kant.astype(float)
    for _ in range(2):
        if len(kvar_) == 0: break
        q = kvar_ // 12
        nyckel = q[:, 0] * 10000 + q[:, 1] * 100 + q[:, 2]
        v, n = np.unique(nyckel, return_counts=True)
        c = kvar_[nyckel == v[np.argmax(n)]].mean(0)
        nara = np.abs(kvar_ - c).sum(1) < 45
        medel.append((c, nara.sum())); kvar_ = kvar_[~nara]
    if sum(n for _c, n in medel) < 0.7 * len(kant): return
    medel = [c for c, _n in medel]
    # en platta omger motivet: på alla fyra sidor av ringen är det mesta platta (inte magenta, inte motivet). Ett motiv
    # som bara rör lådans kant på en sida (ett porträtt som slutar i bildens nederkant) är ingen platta.
    for sida, sbg in ((del_[i], b[i]), (del_[-1 - i], b[-1 - i]), (del_[:, i], b[:, i]), (del_[:, -1 - i], b[:, -1 - i])):
        nara = np.zeros(len(sida), bool)
        for c in medel: nara |= np.abs(sida - c).sum(1) < 45
        if (nara & ~sbg).mean() < 0.5: return
    kand = np.zeros(b.shape, bool)
    for c in medel:
        kand |= np.abs(del_ - c).sum(2) < 45
    kand &= ~b
    band = np.ones(b.shape, bool); band[i:-i, i:-i] = False  # den blandade ytterkanten följer med plattan
    platta = fyll_fran_kanten(kand | b | band) & ~b
    if platta.sum() >= 0.15 * b.size:
        bg[y0:y1, x0:x1] |= platta


def lador(bg, minst):
    """Rader (y-spann) och i varje rad motivens lådor (x-spann, sedan tät y), efter magentan."""
    fg = ~bg
    rader = []
    for y0, y1 in spann(fg.any(1), minst):
        band = fg[y0:y1]
        rad = []
        for x0, x1 in spann(band.any(0), minst):
            ys = np.nonzero(band[:, x0:x1].any(1))[0]
            rad.append([y0 + int(ys.min()), y0 + int(ys.max()) + 1, x0, x1])
        if rad: rader.append(rad)
    return rader


def slå_ihop(rad, n):
    """Slår ihop de närmaste grannarna tills raden har n motiv (ett motiv som fallit isär, t.ex. gnistor)."""
    rad = sorted(rad, key=lambda r: r[2])
    while len(rad) > n:
        gap = [rad[i + 1][2] - rad[i][3] for i in range(len(rad) - 1)]
        i = int(np.argmin(gap))
        a, b = rad[i], rad[i + 1]
        rad[i:i + 2] = [[min(a[0], b[0]), max(a[1], b[1]), a[2], b[3]]]
    return rad


def lab(x):
    x = x / 255.0
    x = np.where(x > 0.04045, ((x + 0.055) / 1.055) ** 2.4, x / 12.92)
    M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = x @ M.T / np.array([0.9505, 1.0, 1.089])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[:, 1] - 16, 500 * (f[:, 0] - f[:, 1]), 200 * (f[:, 1] - f[:, 2])], 1)


P = np.array([rgb(c) for c in PALETT]); PL = lab(P.astype(float))


def snap(px):
    d = ((lab(px.astype(float))[:, None, :] - PL[None, :, :]) ** 2).sum(2)
    return P[d.argmin(1)]


def skar(src, txt, ut):
    W, H, KOL, RAD, AP, celler, namn = las_block(txt)
    a = np.asarray(Image.open(src).convert('RGB')).astype(int)
    rapport = {'kalla': src, 'rutor': {}, 'varningar': []}
    bg = magenta(a)
    if bg.mean() < 0.02:
        rapport['fel'] = f'bara {bg.mean():.0%} magenta: bakgrunden är inte #FF00FF'
    bg = ta_bort_linjer(bg)
    minst = max(2, int(round(AP)))  # en konstpixel: mindre fläckar är brus
    for rad in lador(bg, minst):
        for y0, y1, x0, x1 in rad:
            ta_bort_platta(a, bg, y0, y1, x0, x1)
    rader = lador(bg, minst)
    # bort med brus: lådor mindre än 3 x 3 konstpixlar
    rader = [[l for l in r if (l[1] - l[0]) >= 3 * AP and (l[3] - l[2]) >= 3 * AP] for r in rader]
    rader = [r for r in rader if r]
    onskat = {}
    for r, c, cid in celler:
        if not cid.startswith(TOM): onskat.setdefault(r, []).append((c, cid))
    onskade = [sorted(v) for _r, v in sorted(onskat.items())]
    par, i = [], 0
    for vill in onskade:  # första raden framåt som har minst så många motiv
        while i < len(rader) and len(rader[i]) < len(vill): i += 1
        if i == len(rader): break
        par.append((vill, slå_ihop(rader[i], len(vill)))); i += 1
    if len(par) < len(onskade):
        rapport['fel'] = (f'hittade {len(rader)} rader med {[len(r) for r in rader]} motiv, beställt '
                          f'{[len(v) for v in onskade]}: modellen ritade fel antal, rita om bilden')
    if len(rader) > len(onskade):
        rapport['varningar'].append(f'modellen ritade {len(rader)} rader, beställt {len(onskade)}: de första som passar togs')
    # konstpixeln: den beställda, eller den minsta som får det största motivet att rymmas
    s = AP
    for vill, rad in par:
        for (y0, y1, x0, x1) in rad:
            s = max(s, (x1 - x0) / W, (y1 - y0) / H)
    rapport['konstpixel'] = round(s, 3)
    mitten_alla = 'ikon' in namn
    for vill, rad in par:
        for (c, cid), (y0, y1, x0, x1) in zip(vill, rad):
            w = max(1, min(W, round((x1 - x0) / s))); h = max(1, min(H, round((y1 - y0) / s)))
            ruta = a[y0:y1, x0:x1].astype(float); mm = (~bg[y0:y1, x0:x1]).astype(float)
            sub = np.stack([np.asarray(Image.fromarray((ruta[..., k] * mm).astype(np.float32)).resize((w, h), Image.BOX))
                            for k in range(3)], 2)
            tack = np.asarray(Image.fromarray(mm.astype(np.float32)).resize((w, h), Image.BOX))
            m = tack > 0.5
            sub = (sub / np.maximum(tack, 1e-6)[..., None]).clip(0, 255).astype(int)
            px = snap(sub.reshape(-1, 3)).reshape(h, w, 3)
            duk = np.zeros((H, W, 4), np.uint8)
            mitten = mitten_alla or cid.startswith(('tile_', 'icon_', 'ui_', 'item_', 'vfx_'))
            ox = (W - w) // 2; oy = (H - h) // 2 if mitten else max(0, H - h - 1)
            duk[oy:oy + h, ox:ox + w, :3] = px; duk[oy:oy + h, ox:ox + w, 3] = np.where(m, 255, 0)
            Image.fromarray(duk, 'RGBA').save(os.path.join(ut, cid + '.png'))
            rapport['rutor'][cid] = {'storlek': [w, h], 'farger': int(len({tuple(p) for p in px[m]}))}
    for r, c, cid in celler:
        if not cid.startswith(TOM) and cid not in rapport['rutor']:
            rapport['rutor'][cid] = {'fel': rapport.get('fel', 'motivet hittades inte')}
    json.dump(rapport, open(os.path.join(ut, 'rapport.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return rapport


if __name__ == '__main__':
    src, block, ut = sys.argv[1:4]
    r = skar(src, open(block, encoding='utf-8').read(), ut)
    fel = {k: v['fel'] for k, v in r['rutor'].items() if 'fel' in v}
    print('konstpixel', r.get('konstpixel'), 'rutor', len(r['rutor']) - len(fel), 'av', len(r['rutor']),
          ('FEL ' + str(fel)) if fel else '', ' '.join(r['varningar']))

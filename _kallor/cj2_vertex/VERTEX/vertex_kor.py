#!/usr/bin/env python3
# Kör Vertex-beställningen (bilder.json, skriven av skript/vertex.py) mot Geminis bildmodeller i Google Vertex AI,
# sparar varje bild i VERTEX/ut/ och skär den direkt till rutor i SKURNA/<bild>/ med skript/skar.py.
# Läs LAS-MIG.md först. Kort:
#   pip install google-genai pillow numpy
#   gcloud auth application-default login
#   python3 vertex_kor.py --projekt MITT-PROJEKT --torr          # visar vad som körs, anropar inget
#   python3 vertex_kor.py --projekt MITT-PROJEKT --nyckel        # steg 1: bara nyckelbilden av Carl-Johan
#   python3 vertex_kor.py --godkann-nyckel                       # när nyckelbilden ser rätt ut
#   python3 vertex_kor.py --projekt MITT-PROJEKT --prio 1        # steg 2: allt P1 (sedan --prio 2, --prio 3)
#   python3 vertex_kor.py --projekt MITT-PROJEKT --om vx_bld_barn_1 --extra "The roof must be grey metal."
# Körningen går att avbryta och starta om: det som redan är skuret körs inte igen, och en bild som redan ligger i
# ut/ men inte är skuren skärs bara (inget nytt anrop). --om ritar om den på riktigt.
import argparse, io, json, os, re, shutil, subprocess, sys, time, random, concurrent.futures as cf

# Windows (kommandotolken): skriv ut i UTF-8 och byt ut tecken som konsolen inte kan visa i stället för att krascha.
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding='utf-8', errors='replace')
    except (AttributeError, ValueError): pass
HIT = os.path.dirname(os.path.abspath(__file__))
ROT = os.path.dirname(HIT)                      # cj2/assets (eller 'assets' i paketet)
SKURNA = os.path.join(ROT, 'SKURNA')
UT = os.path.join(HIT, 'ut')
SKAR = os.path.join(ROT, 'skript', 'skar_vertex.py')  # letar upp motiven själv (Gemini följer inte rutnätet)
NYCKEL_REF = os.path.join(ROT, 'REF-cj0-iso.png')
TOM = 'EMPTY#'
MODELL = 'gemini-3-pro-image'   # Nano Banana Pro: stilförlagor (upp till 3), figurer (5) och föremål (6), 14 bilder totalt


def installningar():
    """installningar.json bredvid skriptet: projekt, plats och modell, så att de inte behöver skrivas varje gång."""
    f = os.path.join(HIT, 'installningar.json')
    return json.load(open(f, encoding='utf-8')) if os.path.exists(f) else {}


def las_data():
    return json.load(open(os.path.join(HIT, 'bilder.json'), encoding='utf-8'))


def las_bilder():
    return las_data()['bilder']


OMGORS = set(las_data().get('omgors_rutor', [])) if os.path.exists(os.path.join(HIT, 'bilder.json')) else set()


def skurna():
    """Alla rutor som finns skurna: ruta -> sökväg. En ruta som ska göras om (omgors.txt) räknas bara när den har
    ritats i Vertex (SKURNA/vx_*), aldrig ur det gamla GPT-arket."""
    ut = {}
    if os.path.isdir(SKURNA):
        for d in sorted(os.listdir(SKURNA)):
            p = os.path.join(SKURNA, d)
            if os.path.isdir(p):
                for f in os.listdir(p):
                    if f.endswith('.png') and (f[:-4] not in OMGORS or d.startswith('vx_')):
                        ut[f[:-4]] = os.path.join(p, f)
    return ut


def klar(b, sk):
    return all(c in sk for c in b['rutor'])


def vantar_pa(b, sk):
    """Vad bilden väntar på innan den kan köras, eller None."""
    if b['kraver_nyckel'] and not os.path.exists(NYCKEL_REF):
        return 'REF-cj0-iso.png (kör --nyckel och --godkann-nyckel först)'
    saknas = [c for c in (b['bas_rutor'] or []) + (b['riktning_forlaga'] or []) if c != TOM and c not in sk]
    if saknas:
        return f'{len(saknas)} skurna rutor som förlaga, t.ex. {saknas[0]}'
    saknas = [r for r in b['forlagor'] if not os.path.exists(ref_sokvag(r))]
    if saknas:
        return 'förlagan ' + ', '.join(saknas)
    return None


def ref_sokvag(r):
    """Förlagans fil: REF-*.png i assets, ref/*.png i VERTEX; nyckelbilden är den som --godkann-nyckel sparade."""
    if r == 'REF-cj0-iso.png': return NYCKEL_REF
    return os.path.join(ROT, r) if r.startswith('REF-') else os.path.join(HIT, r)


def magenta(w, h):
    from PIL import Image
    return Image.new('RGB', (w, h), (255, 0, 255))


def sammansatt(b, rutor, sk):
    """En förlaga i bildens eget rutnät: varje ruta ur SKURNA förstorad k gånger på sin plats (grundkroppen till dockans
    lager, så att plaggen hamnar exakt), eller en enda ruta (samma figur i den andra riktningen)."""
    from PIL import Image
    k, g = b['skala'], b['ranna']; w, h = b['ruta']; kol, _rad = b['rutnat']
    if len(rutor) == 1:
        r = Image.open(sk[rutor[0]]).convert('RGBA')
        duk = magenta(r.width * k, r.height * k)
        r = r.resize((r.width * k, r.height * k), Image.NEAREST); duk.paste(r, (0, 0), r)
        return duk
    duk = magenta(*b['storlek'])
    for i, c in enumerate(rutor):
        if c == TOM: continue
        r = Image.open(sk[c]).convert('RGBA').resize((w * k, h * k), Image.NEAREST)
        duk.paste(r, ((i % kol) * (w + g) * k, (i // kol) * (h + g) * k), r)
    return duk


def png_bytes(img):
    bio = io.BytesIO(); img.save(bio, 'PNG'); return bio.getvalue()


def innehall(b, sk, extra):
    """generateContent-innehållet: varje förlaga med en rad före som säger vilken bild det är, sist prompten."""
    from google.genai import types
    from PIL import Image
    delar, nr = [], 0
    def bild(data, text):
        nonlocal nr
        nr += 1
        delar.append(types.Part.from_text(text=f'Image {nr}: {text}'))
        delar.append(types.Part.from_bytes(data=data, mime_type='image/png'))
    for r in b['forlagor']:
        bild(png_bytes(Image.open(ref_sokvag(r)).convert('RGB')), os.path.basename(r))
    if b['bas_rutor']:
        bild(png_bytes(sammansatt(b, b['bas_rutor'], sk)), 'base body in your exact grid')
    if b['riktning_forlaga']:
        bild(png_bytes(sammansatt(b, b['riktning_forlaga'], sk)), 'the same character facing down-left')
    text = b['prompt'] + (f'\n\nCORRECTION FOR THIS IMAGE (most important): {extra}' if extra else '')
    delar.append(types.Part.from_text(text=text))
    return delar


class Seedlos(Exception):
    pass


class Bara1K(Exception):
    pass


import threading
_TAKT = {'las': threading.Lock(), 'nasta': 0.0, 'paus_till': 0.0, 'mellan': 6.0, 'backoff': 60.0, 'bas': 60.0}


def vanta_pa_tur():
    """Gemensam takt för alla trådar: högst ett anrop per 'mellan' sekunder, och ingen startar under en paus efter 429."""
    while True:
        with _TAKT['las']:
            nu = time.time()
            start = max(_TAKT['nasta'], _TAKT['paus_till'])
            if nu >= start:
                _TAKT['nasta'] = nu + _TAKT['mellan']
                return
        time.sleep(min(5.0, start - nu))


def kvot_slut():
    """429: alla väntar. Pausen fördubblas för varje 429 i följd (60 s, 2, 4, 8 min, högst 10 min)."""
    with _TAKT['las']:
        paus = _TAKT['backoff'] + random.random() * 10
        _TAKT['paus_till'] = max(_TAKT['paus_till'], time.time() + paus)
        _TAKT['backoff'] = min(600.0, _TAKT['backoff'] * 2)
    print(f'  kvoten slut (429): alla väntar {paus:.0f} s och försöker igen', flush=True)


def kvot_ok():
    with _TAKT['las']:
        _TAKT['backoff'] = _TAKT['bas']


def tillfalligt(e):
    """Fel som går över: kvoten (429), avbrutet (499), serverfel (5xx), bruten anslutning, tidsgräns."""
    kod = getattr(e, 'code', None)
    if kod in (408, 429, 499, 500, 502, 503, 504): return True
    namn = type(e).__name__
    return any(x in namn for x in ('ReadError', 'ConnectError', 'RemoteProtocolError', 'Timeout', 'ConnectionError',
                                   'ConnectionReset'))


def anropa(klient, modell, b, delar, med_seed, storlek=None, seed=None):
    from google.genai import types, errors
    storlek = storlek or b['image_size']
    cfg = dict(response_modalities=['IMAGE'],
               image_config=types.ImageConfig(aspect_ratio=b['aspect_ratio'], image_size=storlek))
    if med_seed: cfg['seed'] = b['seed'] if seed is None else seed
    tom, svar = 0, None
    for forsok in range(40):  # 429 räknas inte mot något tak i praktiken: 40 försök med pauser upp till 10 min
        vanta_pa_tur()
        try:
            svar = klient.models.generate_content(model=modell, contents=delar, config=types.GenerateContentConfig(**cfg))
        except errors.APIError as e:
            kod = getattr(e, 'code', None)
            if med_seed and kod == 400 and 'seed' in str(e).lower():
                raise Seedlos() from e
            if kod == 400 and storlek != '1K' and re.search(r'image_?size|resolution|2K|4K', str(e), re.I):
                raise Bara1K() from e
            if kod == 429:
                kvot_slut(); continue
            if tillfalligt(e) and forsok < 39:
                time.sleep(10 + random.random() * 10); continue
            raise
        except Exception as e:
            if tillfalligt(e) and forsok < 39:
                print(f'  anslutningen bröts ({type(e).__name__}): försöker igen', flush=True)
                time.sleep(10 + random.random() * 10); continue
            raise
        kvot_ok()
        if any(d.inline_data and d.inline_data.data for k in (svar.candidates or []) if k.content
               for d in (k.content.parts or [])):
            break
        tom += 1  # inget bild i svaret (t.ex. MAX_TOKENS): ett nytt försök, sedan fel
        if tom >= 2: break
    if svar is None:
        raise RuntimeError('Vertex svarade 429 (kvoten) 40 gånger i rad: kör igen senare, det som är klart körs inte om')
    for kand in (svar.candidates or []):
        for del_ in (kand.content.parts if kand.content else []) or []:
            if del_.inline_data and del_.inline_data.data:
                return del_.inline_data.data
    skal = [str(getattr(k, 'finish_reason', '')) for k in (svar.candidates or [])]
    text = ' '.join(d.text for k in (svar.candidates or []) if k.content for d in (k.content.parts or []) if d.text)
    raise RuntimeError(f'ingen bild i svaret (finish_reason {skal}, {getattr(svar, "prompt_feedback", None)}): {text[:300]}')


def block_for(b, iw, ih):
    """Arkblocket till arkskäraren, med rutnätet skalat om modellen gav en annan storlek än beställt."""
    t = open(os.path.join(HIT, b['block']), encoding='utf-8').read()
    ew, eh = b['storlek']
    f = min(iw / ew, ih / eh)
    if (iw, ih) != (ew, eh):
        gw, gh = (int(x) for x in re.search(r'grid size = (\d+) x (\d+) px', t).groups())
        t = re.sub(r'grid size = \d+ x \d+ px', f'grid size = {round(gw * f)} x {round(gh * f)} px', t)
    return t.replace('\nCells', f'\nART_PIXEL = {b["skala"] * f:.4f}\nCells', 1)


def skar(b, data=None):
    """Sparar svaret som ut/<bild>.png och skär det till SKURNA/<bild>/. Utan data skärs den bild som redan ligger i
    ut/ (inget nytt anrop, ingen ny kostnad). Returnerar (antal rutor, fel)."""
    from PIL import Image
    os.makedirs(UT, exist_ok=True)
    png = os.path.join(UT, b['bild'] + '.png')
    if data is not None:
        Image.open(io.BytesIO(data)).convert('RGB').save(png)
    img = Image.open(png)
    blk = os.path.join(UT, b['bild'] + '.md')
    open(blk, 'w', encoding='utf-8').write(block_for(b, *img.size))
    mal = os.path.join(SKURNA, b['bild'])
    if os.path.isdir(mal): shutil.rmtree(mal)
    os.makedirs(mal)
    miljo = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUTF8='1')  # samma teckenkodning på Windows som på Linux
    r = subprocess.run([sys.executable, SKAR, png, blk, mal], capture_output=True, text=True, encoding='utf-8',
                       errors='replace', env=miljo)
    if r.returncode != 0:
        shutil.rmtree(mal)
        return 0, (r.stderr.strip().splitlines() or r.stdout.strip().splitlines() or ['arkskäraren stannade'])[-1]
    rapport = json.load(open(os.path.join(mal, 'rapport.json'), encoding='utf-8'))
    fel = {k: v['fel'] for k, v in rapport['rutor'].items() if 'fel' in v}
    return len(rapport['rutor']) - len(fel), (f'{len(fel)} rutor: ' + '; '.join(f'{k} {v}' for k, v in fel.items())) if fel else ''


def logga(rad):
    os.makedirs(UT, exist_ok=True)
    with open(os.path.join(UT, 'logg.jsonl'), 'a', encoding='utf-8') as f:
        f.write(json.dumps(dict(rad, tid=time.strftime('%Y-%m-%d %H:%M:%S')), ensure_ascii=False) + '\n')


def kor_en(klient, modell, b, sk, extra, seed_ok, bara_1k=None, rita_om_fel=False):
    """Ritar och skär en bild. En bild som redan ligger i ut/ skärs bara (ingen ny kostnad). Med rita_om_fel ritas den
    om en gång om skärningen hittar fel antal motiv (den gamla sparas i ut/underkanda/), med en ny seed.
    Tar modellen inte emot seed eller 2K/4K körs den utan; en 1K-bild blir mindre, och skäraren skalar efter svaret."""
    bara_1k = bara_1k if bara_1k is not None else [False]
    png = os.path.join(UT, b['bild'] + '.png')
    omgang = 0
    if os.path.exists(png):  # redan ritad och betald: skär bara
        n, fel = skar(b)
        logga({'bild': b['bild'], 'modell': None, 'rutor': n, 'fel': fel, 'skuren_om': True})
        if not fel or not rita_om_fel:
            return n, fel
        os.makedirs(os.path.join(UT, 'underkanda'), exist_ok=True)
        nr = len([f for f in os.listdir(os.path.join(UT, 'underkanda')) if f.startswith(b['bild'] + '-')]) + 1
        if nr > 2:  # två omritningar har redan misslyckats: rätta prompten med --om/--extra i stället för att betala igen
            return n, fel + ' (ritad om två gånger: använd --om med --extra)'
        shutil.move(png, os.path.join(UT, 'underkanda', f"{b['bild']}-{nr}.png"))
        omgang = nr
        print(f'  ritar om {b["bild"]} (skärningen: {fel[:120]})', flush=True)
    delar = innehall(b, sk, extra)
    while True:
        try:
            data = anropa(klient, modell, b, delar, seed_ok[0], '1K' if bara_1k[0] else None,
                          seed=(b['seed'] + omgang * 7919) & 0x7FFFFFFF)
            break
        except Seedlos:
            seed_ok[0] = False
            print('  modellen tar inte emot seed: kör vidare utan', flush=True)
        except Bara1K:
            bara_1k[0] = True
            print(f'  {modell} tar bara 1K: kör vidare i 1K (byt till gemini-3-pro-image för skarpare stora bilder)', flush=True)
    n, fel = skar(b, data)
    logga({'bild': b['bild'], 'modell': modell, 'rutor': n, 'fel': fel, 'extra': extra or None, 'omritning': omgang or None})
    return n, fel


def valda(bilder, a):
    if a.nyckel: return [b for b in bilder if b['nyckel']]
    if a.om: return [b for b in bilder if b['bild'] in a.om]
    ut = [b for b in bilder if (not a.prio or b['prio'] in a.prio) and (not a.bara or b['bild'] in a.bara)]
    return ut


def main():
    ap = argparse.ArgumentParser(description='Kör Vertex-beställningen för Carl-Johan Alm 2 (se LAS-MIG.md).')
    inst = installningar()
    ap.add_argument('--projekt', default=inst.get('projekt') or os.environ.get('GOOGLE_CLOUD_PROJECT'),
                    help='Google Cloud-projektets id (standard: installningar.json)')
    ap.add_argument('--plats', default=inst.get('plats') or os.environ.get('GOOGLE_CLOUD_LOCATION', 'global'),
                    help='Vertex-plats (global)')
    ap.add_argument('--modell', default=inst.get('modell') or MODELL, help=f'bildmodellen (standard {MODELL})')
    ap.add_argument('--prio', type=int, action='append', help='bara den prioriteten (1, 2, 3; går att upprepa)')
    ap.add_argument('--bara', action='append', help='bara den bilden (namnet i PROMPTLISTA.md; går att upprepa)')
    ap.add_argument('--om', action='append', help='gör om den bilden: tar bort dess skurna rutor och ritar den igen')
    ap.add_argument('--extra', help='en rättelse som läggs sist i prompten (med --om)')
    ap.add_argument('--nyckel', action='store_true', help='bara nyckelbilden av Carl-Johan (steg 1)')
    ap.add_argument('--godkann-nyckel', action='store_true', help='spara ut/<nyckelbilden>.png som REF-cj0-iso.png')
    ap.add_argument('--max', type=int, default=0, help='högst så många bilder den här körningen')
    ap.add_argument('--parallellt', type=int, default=2, help='anrop samtidigt (standard 2)')
    ap.add_argument('--takt', type=float, default=6.0, help='minst så många sekunder mellan två anrop (standard 6)')
    ap.add_argument('--rita-om-fel', action='store_true',
                    help='rita om (en gång, ny seed) de bilder där skärningen hittade fel antal motiv; kostar en bild var')
    ap.add_argument('--utan-seed', action='store_true', help='skicka ingen seed')
    ap.add_argument('--torr', action='store_true', help='visa vad som skulle köras och vad som väntar, anropa inget')
    ap.add_argument('--modeller', action='store_true', help='lista bildmodellerna som projektet når och avsluta')
    a = ap.parse_args()
    if a.extra and not a.om: ap.error('--extra hör till --om')
    bilder = las_bilder()
    namn = {b['bild'] for b in bilder}
    for x in (a.om or []) + (a.bara or []):
        if x not in namn: ap.error(f'okänd bild {x} (se PROMPTLISTA.md)')

    if a.godkann_nyckel:
        b = next(b for b in bilder if b['nyckel'])
        src = os.path.join(UT, b['bild'] + '.png')
        if not os.path.exists(src): sys.exit(f'{src} finns inte: kör --nyckel först')
        shutil.copyfile(src, NYCKEL_REF)
        print(f'Sparad som {NYCKEL_REF}. Den följer nu med som förlaga till alla bilder med Carl-Johan.')
        return

    if a.om:  # gör om: bort med de skurna rutorna, så att bilden räknas som ej klar
        for x in a.om:
            shutil.rmtree(os.path.join(SKURNA, x), ignore_errors=True)
            for slut in ('.png', '.md'):
                f = os.path.join(UT, x + slut)
                if os.path.exists(f): os.remove(f)

    sk = skurna()
    jobb = [b for b in valda(bilder, a) if not klar(b, sk)]
    if a.max: jobb = jobb[:a.max]
    if a.torr:
        vant = {b['bild']: vantar_pa(b, sk) for b in jobb}
        kan = [b for b in jobb if not vant[b['bild']]]
        print(f'{len(jobb)} bilder att köra ({sum(len(b["rutor"]) for b in jobb)} rutor), {len(kan)} kan köras nu.')
        for b in jobb:
            v = vant[b['bild']]
            print(f'  {b["bild"]:52} P{b["prio"]} {b["aspect_ratio"]:5} {b["image_size"]} {len(b["rutor"]):3} rutor'
                  + (f'  väntar på {v}' if v else ''))
        # bygg varje anrop utan att skicka det, så att förlagor och sammansatta bilder prövas
        try:
            import google.genai  # noqa: F401
            for b in kan: innehall(b, sk, a.extra)
            print('Alla anrop som kan köras nu går att bygga (förlagorna finns och går att läsa).')
        except ImportError:
            print('google-genai är inte installerat: pip install google-genai pillow numpy')
        return

    ritas = a.modeller or a.rita_om_fel or any(not os.path.exists(os.path.join(UT, b['bild'] + '.png')) for b in jobb)
    klient = None
    if ritas:  # bara skärning av det som redan ligger i ut/ behöver varken projekt eller inloggning
        if not a.projekt: ap.error('ange --projekt (eller skriv det i installningar.json)')
        from google import genai
        klient = genai.Client(vertexai=True, project=a.projekt, location=a.plats)
    if a.modeller:
        # Googles egna modeller (query_base), inte projektets finjusterade. Provar sedan att varje bildmodell svarar.
        try:
            namn = sorted({m.name.split('/')[-1] for m in klient.models.list(config={'query_base': True})
                           if 'image' in m.name.lower() or 'banana' in m.name.lower()})
        except Exception as e:  # listningen kräver ibland andra rättigheter än att rita; proven nedan räcker
            print(f'(listan över Googles modeller gick inte att hämta: {type(e).__name__}; provar de kända namnen)', flush=True)
            namn = []
        kandidater = list(dict.fromkeys([MODELL, 'gemini-nano-banana-2.1', 'gemini-3.1-flash-image',
                                         'gemini-3.1-flash-lite-image'] + namn))
        from google.genai import types
        print('Provar bildmodellerna en i taget (varje prov ritar en liten bild och tar 10-60 sekunder).')
        print('Namnet på en som svarar ges med --modell eller skrivs i installningar.json:', flush=True)
        for m in kandidater:
            print(f'  {m}: provar ...', flush=True)
            try:
                klient.models.generate_content(model=m, contents='A single red pixel on magenta.', config=types.GenerateContentConfig(
                    response_modalities=['IMAGE'], image_config=types.ImageConfig(aspect_ratio='1:1', image_size='1K')))
                print(f'  {m}: SVARAR' + ('  (standard i installningar.json)' if m == a.modell else ''), flush=True)
            except Exception as e:
                print(f'  {m}: nej ({type(e).__name__}: {str(e)[:120]})', flush=True)
        return

    seed_ok = [not a.utan_seed]; bara_1k = [False]; _TAKT['mellan'] = max(0.0, a.takt)
    klara = fel = 0
    while jobb:
        sk = skurna()
        nu = [b for b in jobb if not vantar_pa(b, sk)]
        if not nu:
            for b in jobb: print(f'väntar: {b["bild"]} på {vantar_pa(b, sk)}')
            break
        jobb = [b for b in jobb if b not in nu]
        print(f'kör {len(nu)} bilder ({len(jobb)} väntar på dem eller på nyckelbilden)', flush=True)
        with cf.ThreadPoolExecutor(max_workers=max(1, a.parallellt)) as ex:
            fut = {ex.submit(kor_en, klient, a.modell, b, sk, a.extra, seed_ok, bara_1k, a.rita_om_fel): b for b in nu}
            for f in cf.as_completed(fut):
                b = fut[f]
                try:
                    n, fe = f.result()
                    klara += 1
                    print(f'  klar {b["bild"]}: {n}/{len(b["rutor"])} rutor' + (f'  FEL {fe}' if fe else ''), flush=True)
                    fel += bool(fe)
                except Exception as e:
                    fel += 1
                    logga({'bild': b['bild'], 'modell': a.modell, 'fel': f'{type(e).__name__}: {e}'})
                    print(f'  FEL {b["bild"]}: {type(e).__name__}: {e}', flush=True)
    print(f'Klart: {klara} bilder ritade, {fel} med fel (se ut/logg.jsonl). Bilderna ligger i {UT}, rutorna i {SKURNA}.')
    if any(b['nyckel'] for b in valda(bilder, a)) and not os.path.exists(NYCKEL_REF):
        print('Titta på nyckelbilden i ut/. Ser den rätt ut: python3 vertex_kor.py --godkann-nyckel')


if __name__ == '__main__':
    main()

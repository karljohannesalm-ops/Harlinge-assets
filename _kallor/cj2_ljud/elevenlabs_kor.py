"""Körskriptet för ljudeffekterna i Carl-Johan Alm 2: Originalet (ElevenLabs Sound Effects API).

Bara Pythons standardbibliotek: inget att installera. Nyckeln läses ur miljövariabeln ELEVENLABS_API_KEY.

  python elevenlabs_kor.py --torr                 visar vad som skulle göras och vad det kostar, anropar inget
  python elevenlabs_kor.py --saldo                visar hur många credits kontot har kvar
  python elevenlabs_kor.py --prio 1               gör alla prio 1-ljud som inte redan finns (frågar först)
  python elevenlabs_kor.py --prio 1 --prio 2      flera prio på en gång; utan --prio: allt som återstår
  python elevenlabs_kor.py --kategori strid       bara en kategori (mappen ut/strid/)
  python elevenlabs_kor.py --id sfx_buy,sfx_hit   bara vissa ljud
  python elevenlabs_kor.py --om sfx_buy --extra "softer, less bright"   gör om ett ljud (det gamla sparas)
  python elevenlabs_kor.py --matcha               föreslår vilka gamla ljud i befintliga/ som täcker vilket id
  python elevenlabs_kor.py --tackt sfx_buy gammal_kop.wav                markera ett id som täckt av ett gammalt ljud

Återuppta: ett ljud som redan finns i ut/ görs aldrig om (utom med --om), så ett avbrott är ofarligt.
Kostnadsspärr: --tak (standard 20 000) är det mesta skriptet får ha använt sammanlagt, alla körningar räknade
(ur ut/logg.jsonl). En körning som skulle gå över taket startar inte. Kontots saldo prövas också före start.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import os
import re
import shutil
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROT = Path(__file__).resolve().parent
LISTA = ROT / "ljud.json"
UT = ROT / "ut"
LOGG = UT / "logg.jsonl"
BEFINTLIGA = ROT / "befintliga"
TACKTA = ROT / "tackta.csv"
BAS = os.environ.get("ELEVENLABS_BAS_URL", "https://api.elevenlabs.io").rstrip("/")
MODELL = "eleven_text_to_sound_v3"
FORMAT = "mp3_44100_128"  # fungerar på alla abonnemang (44,1 kHz PCM/WAV kräver Pro)
LJUDFILER = (".mp3", ".wav", ".ogg", ".oga", ".m4a", ".aac", ".flac", ".opus", ".webm")
FORSOK_VANTAN = (5, 15, 45, 120, 300)  # sekunder vid 429, 5xx och nätfel

try:
    sys.stdout.reconfigure(encoding="utf-8")  # åäö i PowerShell
    sys.stderr.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass


class Stopp(Exception):
    """Fel som gör att resten av körningen inte är meningsfull (nyckel, saldo, spärr)."""


def tal(n: float) -> str:
    return f"{n:,.0f}".replace(",", " ")


def las_lista() -> list[dict]:
    data = json.loads(LISTA.read_text(encoding="utf-8"))
    ljud = data["ljud"]
    ids = [l["id"] for l in ljud]
    if len(ids) != len(set(ids)):
        raise Stopp("ljud.json har samma id två gånger.")
    return ljud


def utfil(l: dict) -> Path:
    return UT / l["kategori"] / f"{l['id']}.mp3"


def befintlig_utfil(l: dict) -> Path | None:
    """Filen för id:t i ut/, oavsett ändelse (ett täckt ljud kan vara .wav eller .ogg)."""
    mapp = UT / l["kategori"]
    for ext in LJUDFILER:
        f = mapp / f"{l['id']}{ext}"
        if f.is_file() and f.stat().st_size > 0:
            return f
    return None


# ---------------------------------------------------------------- täckta ljud (gamla CJA-ljud)

def las_tackta(ids: set[str]) -> dict[str, Path]:
    """tackta.csv: id;fil (filen i befintliga/). Rader med # och tomma rader hoppas över."""
    ut: dict[str, Path] = {}
    if not TACKTA.is_file():
        return ut
    for nr, rad in enumerate(TACKTA.read_text(encoding="utf-8-sig").splitlines(), 1):
        rad = rad.strip()
        if not rad or rad.startswith("#"):
            continue
        delar = [d.strip() for d in re.split(r"[;,\t]", rad, maxsplit=1)]
        if len(delar) != 2 or not delar[0] or not delar[1]:
            print(f"  tackta.csv rad {nr}: förstår inte '{rad}' (ska vara id;fil). Hoppar över.")
            continue
        lid, fil = delar
        if lid not in ids:
            print(f"  tackta.csv rad {nr}: okänt id '{lid}'. Hoppar över.")
            continue
        f = (BEFINTLIGA / fil).resolve()
        if BEFINTLIGA.resolve() not in f.parents or not f.is_file():
            print(f"  tackta.csv rad {nr}: hittar inte befintliga/{fil}. {lid} räknas inte som täckt.")
            continue
        if f.suffix.lower() not in LJUDFILER:
            print(f"  tackta.csv rad {nr}: {fil} är ingen ljudfil jag känner igen. Hoppar över.")
            continue
        ut[lid] = f
    return ut


def kopiera_tackta(ljud: list[dict], tackta: dict[str, Path]) -> int:
    """Lägg varje täckt ljud i ut/<kategori>/<id><ändelse>, så att spelet får det kanoniska namnet."""
    n = 0
    for l in ljud:
        kalla = tackta.get(l["id"])
        if kalla is None:
            continue
        mal = UT / l["kategori"] / f"{l['id']}{kalla.suffix.lower()}"
        if mal.is_file() and mal.stat().st_size == kalla.stat().st_size:
            continue
        mal.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(kalla, mal)
        n += 1
    return n


def ord_i(text: str) -> set[str]:
    return {o for o in re.split(r"[^a-z0-9åäö]+", text.lower()) if len(o) >= 3}


SYNONYMER = {
    "klick": {"click", "tap"}, "kop": {"buy", "purchase"}, "köp": {"buy", "purchase"},
    "mjolk": {"milk"}, "mjölk": {"milk"}, "klunk": {"gulp"}, "kyl": {"fridge"}, "kylskap": {"fridge"},
    "telefon": {"phone"}, "sms": {"message"}, "meddelande": {"message"}, "bil": {"clion", "car"},
    "stampel": {"stamp"}, "stämpel": {"stamp"}, "klocka": {"clock"}, "uppgradering": {"upgrade"},
    "lasupp": {"unlock"}, "upplast": {"unlock"}, "nivå": {"level"}, "niva": {"level"}, "traff": {"hit"},
    "träff": {"hit"}, "boss": {"boss"}, "faglar": {"birds"}, "fåglar": {"birds"}, "ladugard": {"barn"},
    "ladugård": {"barn"}, "sjo": {"lake"}, "sjö": {"lake"}, "arkiv": {"archive"}, "papper": {"paper"},
    "fagel": {"birds"}, "fågel": {"birds"}, "drick": {"gulp", "milk"}, "dricka": {"gulp", "milk"},
    "levelup": {"level"}, "dod": {"death", "defeat"}, "död": {"death", "defeat"}, "dead": {"defeat", "death"},
    "vinst": {"defeat", "achievement"}, "fel": {"error"}, "notis": {"toast", "message"}, "kassett": {"cassette"},
    "motor": {"clion", "start", "idle"}, "start": {"start"}, "tickar": {"tick", "clock"}, "spola": {"rewind"},
    "rewind": {"rewind"}, "glitch": {"glitch"}, "ko": {"cow"}, "hona": {"hen"}, "höna": {"hen"}, "fiske": {"fish"},
    "steg": {"steps"}, "fotsteg": {"steps"}, "gasp": {"yawn"}, "gäsp": {"yawn"}, "loot": {"drop"},
}


def matcha(ljud: list[dict]) -> None:
    filer = sorted(f for f in BEFINTLIGA.rglob("*") if f.is_file() and f.suffix.lower() in LJUDFILER) if BEFINTLIGA.is_dir() else []
    if not filer:
        print(f"Inga ljudfiler i {BEFINTLIGA}. Lägg de gamla CJA-ljuden där först.")
        return
    print(f"{len(filer)} gamla ljud. Förslag (lyssna själv och markera med --tackt ID FIL):\n")
    for f in filer:
        stam = f.stem.lower()
        o = ord_i(stam) | ord_i(f.parent.name if f.parent != BEFINTLIGA else "")
        o |= {w for w in re.split(r"[^a-z0-9åäö]+", stam) if len(w) == 2}  # korta svenska ord som "ko"
        for nyck, syn in SYNONYMER.items():
            if nyck in o or (len(nyck) >= 4 and nyck in stam):
                o |= syn
        poang = []
        for l in ljud:
            id_ord = ord_i(l["id"].replace("_", " ")) - {"sfx", "amb"}
            p = 3 * len(o & id_ord) + 2 * sum(1 for w in id_ord if len(w) >= 4 and w in stam)
            p += len(o & ord_i(l["beskrivning"])) + len(o & ord_i(l["prompt"].split(".")[0]))
            if p:
                poang.append((p, l["id"]))
        poang.sort(key=lambda x: (-x[0], x[1]))
        forslag = ", ".join(i for _, i in poang[:4]) or "(inget förslag: välj id i LJUDLISTA.md)"
        print(f"  {f.relative_to(BEFINTLIGA).as_posix()}  ->  {forslag}")


def markera_tackt(ljud: list[dict], lid: str, fil: str) -> None:
    ids = {l["id"] for l in ljud}
    if lid not in ids:
        raise Stopp(f"Okänt id: {lid}. Se LJUDLISTA.md.")
    f = (BEFINTLIGA / fil).resolve()
    if BEFINTLIGA.resolve() not in f.parents or not f.is_file():
        raise Stopp(f"Hittar inte {BEFINTLIGA / fil}. Filen ska ligga i befintliga/.")
    if f.suffix.lower() not in LJUDFILER:
        raise Stopp(f"{fil} är ingen ljudfil jag känner igen ({', '.join(LJUDFILER)}).")
    rader = TACKTA.read_text(encoding="utf-8-sig").splitlines() if TACKTA.is_file() else []
    rader = [r for r in rader if not re.match(rf"^\s*{re.escape(lid)}\s*[;,\t]", r)]
    rader.append(f"{lid};{f.relative_to(BEFINTLIGA.resolve()).as_posix()}")
    TACKTA.write_text("\n".join(rader) + "\n", encoding="utf-8")
    print(f"{lid} är täckt av befintliga/{fil}. Det genereras inte, och filen kopieras till ut/ vid nästa körning.")


# ---------------------------------------------------------------- logg och kostnad

def las_logg() -> list[dict]:
    if not LOGG.is_file():
        return []
    ut = []
    for rad in LOGG.read_text(encoding="utf-8").splitlines():
        try:
            ut.append(json.loads(rad))
        except json.JSONDecodeError:
            continue
    return ut


def skriv_logg(post: dict) -> None:
    LOGG.parent.mkdir(parents=True, exist_ok=True)
    post = {"tid": dt.datetime.now().isoformat(timespec="seconds"), **post}
    with LOGG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(post, ensure_ascii=False) + "\n")


def anvant_hittills() -> int:
    return sum(int(p.get("kredit", 0)) for p in las_logg() if p.get("status") == "ok")


def kostnad(l: dict, kredit_per_s: int) -> int:
    return int(math.ceil(kredit_per_s * float(l["langd_s"])))


# ---------------------------------------------------------------- API

def nyckel() -> str:
    k = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not k:
        raise Stopp("ELEVENLABS_API_KEY saknas. Sätt den i PowerShell: $env:ELEVENLABS_API_KEY = Read-Host \"Nyckel\"")
    return k


def saldo(k: str) -> tuple[int, int] | None:
    """(kvar, gräns) i credits, eller None om nyckeln inte får läsa kontot."""
    req = urllib.request.Request(f"{BAS}/v1/user/subscription", headers={"xi-api-key": k})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            d = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 401 and b"invalid_api_key" in e.read():
            raise Stopp("Nyckeln godtas inte (401 invalid_api_key). Kontrollera ELEVENLABS_API_KEY.")
        return None
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return None
    try:
        grans, anv = int(d["character_limit"]), int(d["character_count"])
    except (KeyError, TypeError, ValueError):
        return None
    return max(0, grans - anv), grans


def generera(k: str, l: dict, modell: str, fmt: str, extra: str = "") -> tuple[bytes, int | None]:
    prompt = l["prompt"] if not extra else f"{l['prompt']} {extra.strip()}"
    kropp = {"text": prompt, "duration_seconds": float(l["langd_s"]), "loop": bool(l["loop"]),
             "prompt_influence": float(l.get("prompt_influence", 0.3)), "model_id": modell}
    url = f"{BAS}/v1/sound-generation?output_format={fmt}"
    data = json.dumps(kropp).encode("utf-8")
    for forsok in range(len(FORSOK_VANTAN) + 1):
        req = urllib.request.Request(url, data=data, method="POST",
                                     headers={"xi-api-key": k, "Content-Type": "application/json", "Accept": "audio/mpeg"})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                ljud = r.read()
                kost = r.headers.get("character-cost")
                return ljud, (int(float(kost)) if kost and re.fullmatch(r"[0-9.]+", kost.strip()) else None)
        except urllib.error.HTTPError as e:
            text = e.read().decode("utf-8", "replace")[:500]
            if e.code == 401 or "quota" in text.lower() or e.code == 402:
                if "quota" in text.lower() or e.code == 402:
                    raise Stopp(f"Kontot har inte credits nog ({e.code}): {text}")
                raise Stopp(f"Nyckeln godtas inte (401): {text}")
            if e.code in (429,) or e.code >= 500:
                if forsok < len(FORSOK_VANTAN):
                    v = FORSOK_VANTAN[forsok]
                    print(f"    {e.code}, väntar {v} s och försöker igen ({forsok + 1}/{len(FORSOK_VANTAN)})")
                    time.sleep(v)
                    continue
            raise RuntimeError(f"HTTP {e.code}: {text}")
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if forsok < len(FORSOK_VANTAN):
                v = FORSOK_VANTAN[forsok]
                print(f"    nätfel ({e}), väntar {v} s och försöker igen ({forsok + 1}/{len(FORSOK_VANTAN)})")
                time.sleep(v)
                continue
            raise RuntimeError(f"nätfel: {e}")
    raise RuntimeError("gav upp efter alla försök")


def ar_ljud(b: bytes, fmt: str) -> bool:
    if len(b) < 256:
        return False
    if fmt.startswith("mp3"):
        return b[:3] == b"ID3" or (b[0] == 0xFF and (b[1] & 0xE0) == 0xE0)
    return not b.lstrip()[:1] in (b"{", b"<")


# ---------------------------------------------------------------- huvudprogram

def urval(ljud: list[dict], a: argparse.Namespace) -> list[dict]:
    val = ljud
    if a.prio:
        val = [l for l in val if l["prio"] in a.prio]
    if a.kategori:
        kat = {k.strip() for k in ",".join(a.kategori).split(",") if k.strip()}
        okanda = kat - {l["kategori"] for l in ljud}
        if okanda:
            raise Stopp(f"Okänd kategori: {', '.join(sorted(okanda))}. Finns: {', '.join(sorted({l['kategori'] for l in ljud}))}.")
        val = [l for l in val if l["kategori"] in kat]
    if a.id:
        ids = {i.strip() for i in ",".join(a.id).split(",") if i.strip()}
        okanda = ids - {l["id"] for l in ljud}
        if okanda:
            raise Stopp(f"Okänt id: {', '.join(sorted(okanda))}. Se LJUDLISTA.md.")
        val = [l for l in val if l["id"] in ids]
    return val


def main() -> int:
    p = argparse.ArgumentParser(description="Ljudeffekter till Carl-Johan Alm 2 med ElevenLabs.")
    p.add_argument("--torr", action="store_true", help="visa plan och kostnad, anropa inget")
    p.add_argument("--saldo", action="store_true", help="visa kontots credits")
    p.add_argument("--prio", type=int, action="append", choices=(1, 2, 3))
    p.add_argument("--kategori", action="append")
    p.add_argument("--id", action="append")
    p.add_argument("--om", help="gör om ett id (det gamla flyttas till ut/underkanda/)")
    p.add_argument("--extra", default="", help="text på engelska som läggs sist i prompten vid --om")
    p.add_argument("--tak", type=int, default=20000, help="kostnadsspärr: mest credits totalt, alla körningar (20 000)")
    p.add_argument("--reserv", type=int, default=500, help="credits som alltid ska finnas kvar på kontot (500)")
    p.add_argument("--ja", action="store_true", help="fråga inte före start")
    p.add_argument("--modell", default=MODELL)
    p.add_argument("--format", default=FORMAT)
    p.add_argument("--takt", type=float, default=1.0, help="sekunder mellan anropen (1)")
    p.add_argument("--matcha", action="store_true")
    p.add_argument("--tackt", nargs=2, metavar=("ID", "FIL"))
    a = p.parse_args()

    try:
        ljud = las_lista()
        kps = int(json.loads(LISTA.read_text(encoding="utf-8")).get("kredit_per_s", 40))
        if a.matcha:
            matcha(ljud)
            return 0
        if a.tackt:
            markera_tackt(ljud, *a.tackt)
            return 0
        if a.saldo:
            s = saldo(nyckel())
            print("Saldot gick inte att läsa: nyckeln saknar läsrätt för kontot. Det gör inget: kostnadsspärren räknar själv "
                  f"(använt hittills: {tal(anvant_hittills())} av {tal(a.tak)}). Saldot ser du på elevenlabs.io." if s is None
                  else f"Kvar: {tal(s[0])} av {tal(s[1])} credits. Skriptet har använt {tal(anvant_hittills())}.")
            return 0
        if a.extra and not a.om:
            raise Stopp("--extra gäller bara tillsammans med --om.")
        if a.tak < 0 or a.reserv < 0 or a.takt < 0:
            raise Stopp("--tak, --reserv och --takt kan inte vara negativa.")

        tackta = las_tackta({l["id"] for l in ljud})
        if a.om:
            val = urval(ljud, argparse.Namespace(prio=None, kategori=None, id=[a.om]))
            if a.om in tackta:
                raise Stopp(f"{a.om} är markerat som täckt i tackta.csv. Ta bort raden först om det ska genereras.")
        else:
            val = urval(ljud, a)

        klara = [l for l in val if befintlig_utfil(l) is not None and l["id"] not in tackta]
        tackt = [l for l in val if l["id"] in tackta]
        if a.om:
            kvar = val
        else:
            kvar = [l for l in val if l["id"] not in tackta and befintlig_utfil(l) is None]
        plan = sum(kostnad(l, kps) for l in kvar)
        anv = anvant_hittills()

        print(f"Urval: {len(val)} ljud. Redan gjorda: {len(klara)}. Täckta av gamla ljud: {len(tackt)}. Att göra: {len(kvar)}.")
        per_kat: dict[str, list[dict]] = {}
        for l in kvar:
            per_kat.setdefault(l["kategori"], []).append(l)
        for kat, d in per_kat.items():
            print(f"  {kat:<12} {len(d):>3} ljud  {sum(x['langd_s'] for x in d):>6.1f} s  {tal(sum(kostnad(x, kps) for x in d)):>6} credits")
        print(f"Beräknad kostnad: {tal(plan)} credits ({kps} per sekund). Använt hittills: {tal(anv)}. Spärr: {tal(a.tak)}.")
        if a.torr:
            for l in kvar:
                print(f"  - {l['kategori']}/{l['id']}.mp3  {l['langd_s']} s{' loop' if l['loop'] else ''}  {kostnad(l, kps)} cr  prio {l['prio']}")
            for l in tackt:
                print(f"  = {l['id']} täckt av befintliga/{tackta[l['id']].name}")
            print("Torrprov: inget anropades.")
            return 0

        n_kop = kopiera_tackta(ljud, tackta)
        if n_kop:
            print(f"Kopierade {n_kop} gamla ljud till ut/ med kanoniska namn.")
        if not kvar:
            print("Inget att göra.")
            return 0
        if anv + plan > a.tak:
            raise Stopp(f"Kostnadsspärren: {tal(anv)} använt + {tal(plan)} planerat = {tal(anv + plan)} > {tal(a.tak)}. "
                        f"Välj färre ljud (--prio, --kategori, --id) eller höj --tak medvetet.")
        k = nyckel()
        s = saldo(k)
        if s is None:
            print("Obs: saldot gick inte att läsa. Spärren räknar bara med det skriptet självt har använt.")
        else:
            print(f"Kontot har {tal(s[0])} credits kvar.")
            if plan > s[0] - a.reserv:
                raise Stopp(f"Saldot räcker inte: {tal(plan)} planerat, {tal(s[0])} kvar och {tal(a.reserv)} i reserv.")
        if not a.ja:
            svar = input(f"Generera {len(kvar)} ljud för cirka {tal(plan)} credits? Skriv ja: ").strip().lower()
            if svar not in ("ja", "j", "yes", "y"):
                print("Avbrutet. Inget gjordes.")
                return 0

        gjorda = fel = 0
        anvant_nu = 0
        for i, l in enumerate(kvar, 1):
            mal = utfil(l)
            mal.parent.mkdir(parents=True, exist_ok=True)
            uppskatt = kostnad(l, kps)
            if anv + anvant_nu + uppskatt > a.tak:
                print(f"Kostnadsspärren nådd före {l['id']}. Stannar.")
                break
            print(f"[{i}/{len(kvar)}] {l['kategori']}/{l['id']} ({l['langd_s']} s{', loop' if l['loop'] else ''}) ...", flush=True)
            try:
                b, verklig = generera(k, l, a.modell, a.format, a.extra if a.om else "")
            except RuntimeError as e:
                fel += 1
                print(f"    FEL: {e}")
                skriv_logg({"id": l["id"], "status": "fel", "fel": str(e), "kredit": 0})
                continue
            if not ar_ljud(b, a.format):
                fel += 1
                print("    FEL: svaret var inte en ljudfil. Sparas inte.")
                skriv_logg({"id": l["id"], "status": "fel", "fel": "inte ljud", "kredit": uppskatt})
                continue
            if a.om:
                gammal = befintlig_utfil(l)
                if gammal is not None:
                    und = UT / "underkanda"
                    und.mkdir(parents=True, exist_ok=True)
                    stampel = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
                    gammal.replace(und / f"{l['id']}-{stampel}{gammal.suffix}")
            tmp = mal.with_suffix(".part")
            tmp.write_bytes(b)
            os.replace(tmp, mal)
            kost = verklig if verklig is not None else uppskatt
            anvant_nu += kost
            gjorda += 1
            skriv_logg({"id": l["id"], "status": "ok", "fil": str(mal.relative_to(ROT)), "bytes": len(b),
                        "kredit": kost, "kredit_kalla": "api" if verklig is not None else "uppskattat",
                        "modell": a.modell, "extra": a.extra if a.om else ""})
            print(f"    ok, {tal(len(b) / 1024)} kB, {kost} credits")
            if i < len(kvar) and a.takt:
                time.sleep(a.takt)
        print(f"\nKlart: {gjorda} gjorda, {fel} fel. Den här körningen: {tal(anvant_nu)} credits. Totalt: {tal(anv + anvant_nu)}.")
        if fel:
            print("Kör samma kommando igen för att försöka med de som gick fel. Det som är gjort görs inte om.")
        skriv_status(ljud, tackta)
        return 1 if fel else 0
    except Stopp as e:
        print(f"STOPP: {e}")
        return 2
    except KeyboardInterrupt:
        print("\nAvbrutet. Det som är klart ligger kvar; kör samma kommando igen för att fortsätta.")
        return 130


def skriv_status(ljud: list[dict], tackta: dict[str, Path]) -> None:
    UT.mkdir(parents=True, exist_ok=True)
    with (UT / "status.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["id", "kategori", "prio", "status", "fil"])
        for l in ljud:
            fil = befintlig_utfil(l)
            st = "täckt" if l["id"] in tackta else ("klar" if fil else "saknas")
            w.writerow([l["id"], l["kategori"], l["prio"], st, fil.relative_to(ROT).as_posix() if fil else ""])


if __name__ == "__main__":
    sys.exit(main())

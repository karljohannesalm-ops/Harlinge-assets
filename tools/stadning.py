#!/usr/bin/env python3
"""Städning av runda 1–2 i assets_sorted och de källbilder som saknas i biblioteket.

    python stadning.py --del=kallor [--torr]       steg 3 och 4 → manifest_stadning.json (bara kopiering)
    python stadning.py --del=dubbletter [--torr]   steg 1 och 2 → manifest_dubbletter.json (tar bort och flyttar)

1. Runda 2 lade varje räddad sprite på två ställen med samma bytes: i _review_needed/rework_v2/<skäl>/ (som om den
   behövde omarbete) och som godkänd __v2 i pixel_art/32px/. Kopian i rework_v2 tas bort; den godkända behålls.
   Bara filer vars sha256 är exakt samma som den godkända tas bort, så ingen grafik försvinner (och allt finns kvar i
   git-historiken, commit 4bbf24a).
2. 18 godkända originaltal (v1) där runda 2 lade en bättre __v2 bredvid i samma mapp: originalet flyttas till
   _review_needed/ersatta/pixel_art_32px/… så att bara en version av motivet ligger bland de godkända.
3. Källbilder i projektmappen som inte fanns i biblioteket kopieras in (kopiera, aldrig flytta, aldrig skriva över):
   Pixelsprites råbilder och tidigare testkörningar, cartoonpipelinens prov, UI-inspiration och Idle rpg fighters
   anteckningar och skärminspelning.
4. Den enskilda bläckfiskbossen från runda 1 kopplas till sitt ark (figur turquoise_abyssal_octopus).
Allt skrivs i manifest_stadning.json.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

PROJ = Path("C:/Users/Johannes/Desktop/Idle clicker afk spel")
MAL = PROJ / "assets_sorted"
TORR = "--torr" in sys.argv
DEL = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--del=")), "")
if DEL not in ("kallor", "dubbletter"):
    raise SystemExit("ange --del=kallor eller --del=dubbletter")
NU = time.strftime("%Y-%m-%d %H:%M")


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main() -> int:
    poster: list[dict] = []
    m1 = {p["till"].removeprefix("assets_sorted/"): p for p in json.loads((MAL / "manifest.json").read_text(encoding="utf-8"))["filer"]}
    m2 = json.loads((MAL / "manifest_v2.json").read_text(encoding="utf-8"))["filer"]

    # 1 och 2
    for p in (m2 if DEL == "dubbletter" else []):
        mal = p["mal"].removeprefix("assets_sorted/")
        if not mal.endswith("__v2.png"):
            continue
        godkand = MAL / mal
        kopia_rel = p["kalla"].removeprefix("assets_sorted/")
        kopia = MAL / kopia_rel
        if not godkand.exists():
            raise SystemExit(f"den godkända v2-filen saknas: {mal}")
        s = sha(godkand)
        if s != p["sha256"]:
            raise SystemExit(f"sha256 skiljer från manifest_v2: {mal}")
        if kopia_rel.startswith("_review_needed/rework_v2/") and kopia.exists():
            if sha(kopia) != s:
                raise SystemExit(f"rework-kopian är inte samma bytes som den godkända: {kopia_rel}")
            if not TORR:
                kopia.unlink()
            poster.append({"fran": kopia_rel, "till": mal, "status": "borttagen_dubblett", "sha256": s,
                           "skal": f"samma bytes som den godkända {mal}: räddad i runda 2, ska inte ligga kvar som omarbete"})
        v1_rel = mal.replace("__v2.png", ".png")
        v1 = MAL / v1_rel
        if p["skal"].startswith("v2 bättre än godkänd original") and v1.exists():
            ny_rel = "_review_needed/ersatta/pixel_art_32px/" + v1_rel.removeprefix("pixel_art/32px/")
            if (MAL / ny_rel).exists():
                raise SystemExit(f"krock: {ny_rel} finns redan")
            gammal = m1.get(v1_rel, {})
            s1 = sha(v1)
            if not TORR:
                (MAL / ny_rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(v1), str(MAL / ny_rel))
            post = {k: v for k, v in gammal.items() if k not in ("till", "status", "beslut", "skal")}
            post.update(till=f"assets_sorted/{ny_rel}", flyttad_fran=v1_rel, status="flyttad", sha256=s1, beslut="ersatt",
                        skal=f"ersatt av {mal} (runda 2: bättre version); originalet sparat här")
            poster.append(post)

    # 3: källbilder som saknas
    kallor = []
    if DEL != "kallor":
        return skriv(poster, "manifest_dubbletter.json", "runda 2:s identiska rework-kopior av räddade spritar bort och "
                     "ersatta original flyttade till _review_needed/ersatta; ingen unik grafik raderas")
    ps = PROJ / "Pixelsprites" / "sprite-factory"
    for f in sorted((ps / "raw_flux").glob("*.png")):
        kallor.append((f, f"_kallor/pixelsprites/raw_flux/{f.name}", "kalla",
                       "råbild ur FLUX (före pixelrensning); de 32 px stora spritarna i pixel_art/32px är gjorda ur den"))
    for under in ("output_sprites", "output_v2"):
        for f in sorted((ps / under).rglob("*.png")):
            kallor.append((f, f"_kallor/pixelsprites/{under}/{f.relative_to(ps / under).as_posix()}", "kalla",
                           f"tidigare testkörning av spritefabriken ({under}); ersatt av final_sprites"))
    kallor.append((ps / "final_sprites" / "spritesheet_preview.png", "_kallor/pixelsprites/final_sprites/spritesheet_preview.png",
                   "kalla", "förhandsark över final_sprites (alla spritar i ett ark)"))
    lib = PROJ / "assets" / "library"
    for f in sorted((lib / "cartoon").glob("*.png")):
        kallor.append((f, f"_review_needed/rework_cartoon/{f.name}", "omarbete",
                       "prov ur den pausade cartoonpipelinen (SDXL); inte spelets stil ännu"))
    for f in sorted((lib / "cartoon_raw").glob("*.png")):
        kallor.append((f, f"_kallor/cartoon_raw/{f.name}", "kalla", "råbild ur cartoonpipelinen (före utskärning)"))
    for f in sorted((lib / "cartoon_rejected").glob("*")):
        kallor.append((f, f"_review_needed/rejected/cartoon/{f.name}", "kasserad", "underkänd av cartoonpipelinens QA"))
    for f in sorted(lib.glob("*.json")):
        kallor.append((f, f"docs/cartoon_pipeline/{f.name}", "dokumentation", "cartoonpipelinens promptar/QA-resultat"))
    for f in sorted((PROJ / "Idle UI och utseende").iterdir()):
        if f.is_file():
            kallor.append((f, f"_review_needed/references/ui_inspiration/{f.name}", "referens",
                           "UI-inspiration: skärmdump från ett annat spel, lånad bild, får inte användas i spelet"))
    irf = PROJ / "Idle rpg fighter"
    for f in sorted(irf.glob("*.txt")):
        kallor.append((f, f"docs/idle_rpg_fighter/{f.name}", "dokumentation", "johannes anteckningar (spelidé och design)"))
    for f in sorted(irf.glob("*.mp4")):
        kallor.append((f, f"_review_needed/references/videos/{f.name}", "referens", "skärminspelning (referens)"))
    kanda: dict[str, str] = {}
    for f in MAL.rglob("*"):
        if f.is_file() and ".git" not in f.relative_to(MAL).parts:
            kanda.setdefault(sha(f), f.relative_to(MAL).as_posix())
    for kalla, rel, beslut, skal in kallor:
        if kalla.stat().st_size == 0:  # tomma filer (anteckningar som aldrig skrevs) är ingen tillgång
            poster.append({"fran": kalla.relative_to(PROJ).as_posix(), "status": "tom_fil", "beslut": "ej_inkopierad",
                           "skal": "filen är tom (0 byte): inget att lägga i biblioteket"})
            continue
        s = sha(kalla)
        post = {"fran": kalla.relative_to(PROJ).as_posix(), "beslut": beslut, "skal": skal, "sha256": s,
                "bytes": kalla.stat().st_size, "namn": kalla.stem}
        if kanda.get(s) == rel:  # redan inkopierad till just den här platsen (en tidigare körning av skriptet)
            post.update(till=f"assets_sorted/{rel}", status="kopierad")
        elif s in kanda:
            post.update(till=f"assets_sorted/{kanda[s]}", status="fanns_redan")
        elif (MAL / rel).exists():
            raise SystemExit(f"krock: {rel} finns redan med annat innehåll")
        else:
            if not TORR:
                (MAL / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(kalla, MAL / rel)
                if sha(MAL / rel) != s:
                    raise SystemExit(f"kopian blev fel: {rel}")
            kanda[s] = rel
            post.update(till=f"assets_sorted/{rel}", status="kopierad")
        poster.append(post)

    # 4: bläckfisken
    okto = "pixel_art/hd_single/characters/enemies/bosses/abyssal_octopus_boss.png"
    g = dict(m1[okto])
    g.update(till=f"assets_sorted/{okto}", status="komplettering", figur="turquoise_abyssal_octopus",
             namn="Turquoise Abyssal Octopus (enskild bild)",
             skal="enskild bild till bossarket turquoise_abyssal_octopus (runda 4); samma figur, granskad sida vid sida")
    poster.append(g)

    return skriv(poster, "manifest_stadning.json", "källbilder som saknades i biblioteket inkopierade (kopiera, aldrig "
                 "flytta, aldrig skriva över) och bläckfiskbossen kopplad till sitt ark")


def skriv(poster: list[dict], namn: str, regel: str) -> int:
    summa: dict[str, int] = {}
    for p in poster:
        summa[p["status"]] = summa.get(p["status"], 0) + 1
    if (MAL / namn).exists():
        raise SystemExit(f"{namn} finns redan (skrivs aldrig över)")
    if not TORR:
        (MAL / namn).write_text(json.dumps({"skapad": NU, "regel": regel, "summa": summa, "filer": poster},
                                           ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(namn, summa)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Kopierar runda 3 och 4 in i assets_sorted. Regeln: kopiera, flytta aldrig, skriv aldrig över, radera aldrig.

    python kopiera_in.py [--torr]

Källor:
  v3: r3_ut (runda 3 ur projektets uploads, omskuren med dagens pipeline)          → manifest_v3.json
  v4: final5_cja2 (Carl johan alm 2), final5_boss (bossarken + utrustningsarket),
      bossarnas enskilda bilder, porträttet, det felgenererade arket och dokumentationen → manifest_v4.json

En fil vars sha256 redan finns någonstans i assets_sorted kopieras inte (status "fanns_redan", posten pekar på den
befintliga filen): samma grafik ska bara ligga på ett ställe. En målsökväg som redan finns med annat innehåll är en
krock: inget skrivs, posten får status "krock" och skriptet avslutar med kod 1.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
import time
from pathlib import Path

S = Path("C:/Users/Johannes/AppData/Local/Temp/claude/s/058448932220/scratchpad")
PROJ = Path("C:/Users/Johannes/Desktop/Idle clicker afk spel")
MAL = PROJ / "assets_sorted"
BOSSMAPP = PROJ / "boss assets och animations"
CJA2 = PROJ / "Carl johan alm 2"
TORR = "--torr" in sys.argv
NU = time.strftime("%Y-%m-%d %H:%M")


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def befintliga() -> dict[str, str]:
    """sha256 → första relativa sökvägen i assets_sorted (utom .git)."""
    ut: dict[str, str] = {}
    for p in sorted(MAL.rglob("*")):
        if p.is_file() and ".git" not in p.relative_to(MAL).parts:
            ut.setdefault(sha(p), p.relative_to(MAL).as_posix())
    return ut


KANDA = befintliga()
KROCKAR: list[str] = []


def kopiera(kalla: Path, rel: str, post: dict) -> dict:
    """Kopierar kalla till assets_sorted/rel enligt regeln och fyller i status, sha256, bytes och till."""
    if not kalla.is_file():
        raise SystemExit(f"källan saknas: {kalla}")
    s = sha(kalla)
    post = dict(post)
    post["sha256"] = s
    post["bytes"] = kalla.stat().st_size
    mal = MAL / rel
    if mal.exists():
        if sha(mal) == s:
            post.update(till=f"assets_sorted/{rel}", status="fanns_redan")
        else:
            post.update(till=f"assets_sorted/{rel}", status="krock")
            KROCKAR.append(rel)
        return post
    if s in KANDA:
        post.update(till=f"assets_sorted/{KANDA[s]}", status="fanns_redan",
                    skal=(post.get("skal", "") + f"; samma bytes finns redan som {KANDA[s]}").lstrip("; "))
        return post
    if not TORR:
        mal.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(kalla, mal)
        if sha(mal) != s:
            raise SystemExit(f"kopian blev fel: {mal}")
    KANDA[s] = rel
    post.update(till=f"assets_sorted/{rel}", status="kopierad")
    return post


def fran_utmapp(ut: Path, runda: str) -> list[dict]:
    """Poster ur pipelinens manifest; filerna kopieras från utmappen till samma relativa sökväg."""
    m = json.loads((ut / f"manifest_{runda}.json").read_text(encoding="utf-8"))
    poster = []
    for p in m["filer"]:
        rel = p["till"]
        if rel.startswith("assets_sorted/"):
            raise SystemExit(f"oväntad sökväg i {ut}: {rel}")
        ny = kopiera(ut / rel, rel, {k: v for k, v in p.items() if k not in ("till", "status", "sha256", "bytes")})
        if ny["sha256"] != p["sha256"]:
            raise SystemExit(f"manifestets sha256 stämmer inte med filen: {ut / rel}")
        poster.append(ny)
    # inga filer i utmappen utan post (utom granskning och manifestet)
    listade = {p["till"] for p in m["filer"]}
    for f in ut.rglob("*"):
        r = f.relative_to(ut).as_posix()
        if f.is_file() and not r.startswith("_granskning/") and r != f"manifest_{runda}.json" and r not in listade:
            raise SystemExit(f"fil utan manifestpost i {ut}: {r}")
    return poster


def slug(t: str) -> str:
    t = t.lower().replace("å", "a").replace("ä", "a").replace("ö", "o")
    return re.sub(r"[^a-z0-9]+", "_", t).strip("_")


def enskilda_bossar() -> list[dict]:
    klass = json.loads((S / "klass" / "bossar.json").read_text(encoding="utf-8"))
    poster = []
    sedda: dict[str, str] = {}
    for fil, k in sorted(klass.items()):
        if fil.startswith("_") or k.get("typ") != "enskild":
            continue
        kalla = BOSSMAPP / fil if (BOSSMAPP / fil).exists() else S / "proj" / fil
        fran = f"boss assets och animations/{fil}" if (BOSSMAPP / fil).exists() else f"projektets bibliotek/{fil}"
        if sha(kalla) != k["sha256"]:
            raise SystemExit(f"{fil}: sha256 skiljer från klassningen")
        boss = k["boss"]
        if boss == "ingen_boss_spelarportratt":
            rel = "pixel_art/hd_single/characters/npcs/swedish_gamer_pixel_portrait.png"
            post = {"fran": fran, "stil": "pixel_art", "storlek": "x".join(map(str, k["storlek"])),
                    "kategori": "characters/npcs", "beslut": "godkand",
                    "skal": "pixelporträtt av en ung man med headset vid en dator; låg i bossmappen men är ingen boss",
                    "prompt": "Swedish Gamer Pixel Portrait", "id": "swedish_gamer_pixel_portrait",
                    "namn": "Svensk gamer (porträtt)", "taggar": ["portratt", "spelare", "npc"]}
        else:
            if boss in sedda:
                raise SystemExit(f"två enskilda bilder för {boss}: {sedda[boss]} och {fil}")
            sedda[boss] = fil
            rel = f"pixel_art/hd_single/characters/enemies/bosses/{boss}.png"
            anm = k.get("kvalitet", "ok")
            post = {"fran": fran, "stil": "pixel_art", "storlek": "x".join(map(str, k["storlek"])),
                    "kategori": "characters/enemies/bosses", "beslut": "godkand" if anm == "ok" else "godkand_med_anmarkning",
                    "skal": "enskild bossbild (riktig alfa), orörd" + ("" if anm == "ok" else f"; {anm}"),
                    "prompt": k["namn"], "id": boss, "namn": k["namn"], "figur": boss,
                    "taggar": ["boss", "enskild", "bossar"]}
        poster.append(kopiera(kalla, rel, post))
    return poster


def ovrigt_v4() -> list[dict]:
    poster = []
    fel = CJA2 / "Carl-Johan_Alm_2_asset_sheets_34-69" / "alternativ" / "48_Felgenererad_anvand_ej.png"
    poster.append(kopiera(fel, "_review_needed/rejected/cja2_48_felgenererad_anvand_ej.png", {
        "fran": "Carl johan alm 2/Carl-Johan_Alm_2_asset_sheets_34-69/alternativ/48_Felgenererad_anvand_ej.png",
        "stil": "pixel_art", "kategori": "rejected", "beslut": "kasserad",
        "skal": "felgenererat alternativ till ark 48: vit bakgrund och magentafärgade motiv (nyckeln omvänd), går inte att frilägga; "
                "ark 48 finns i rätt version (48_Skorderedskap)",
        "prompt": "Carl-Johan Alm 2 – ark 48, felgenererat", "id": "cja2_48_felgenererad", "taggar": ["cja2", "kasserad"]}))
    docs = [
        (CJA2 / "story och gameplay.txt", "docs/carl_johan_alm_2/story_och_gameplay.txt", "berättelse och spelupplägg för Carl-Johan Alm 2"),
        (CJA2 / "Carl-Johan_Alm_2_33_asset_sheets" / "Carl-Johan_Alm_2_ASSETS.csv", "docs/carl_johan_alm_2/Carl-Johan_Alm_2_ASSETS_01-33.csv", "motivlista ark 01–33 (ark;fil;rad;kolumn;motiv)"),
        (CJA2 / "Carl-Johan_Alm_2_33_asset_sheets" / "Carl-Johan_Alm_2_ASSETS.md", "docs/carl_johan_alm_2/Carl-Johan_Alm_2_ASSETS_01-33.md", "motivlista ark 01–33 (läsbar)"),
        (CJA2 / "Carl-Johan_Alm_2_asset_sheets_34-69" / "Carl-Johan_Alm_2_ASSETS_34-69.csv", "docs/carl_johan_alm_2/Carl-Johan_Alm_2_ASSETS_34-69.csv", "motivlista ark 34–69 (ark;fil;rad;kolumn;motiv)"),
        (CJA2 / "Carl-Johan_Alm_2_asset_sheets_34-69" / "Carl-Johan_Alm_2_ASSETS_34-69.md", "docs/carl_johan_alm_2/Carl-Johan_Alm_2_ASSETS_34-69.md", "motivlista ark 34–69 (läsbar)"),
        (S / "klass" / "bossar.json", "docs/bossar/bossar_klassning.json", "klassning av bossmappens 94 filer: boss-id, typ (ark/enskild), rutnät, kvalitet"),
    ]
    for kalla, rel, beskr in docs:
        poster.append(kopiera(kalla, rel, {"fran": str(kalla.relative_to(PROJ)).replace("\\", "/") if PROJ in kalla.parents else f"klassning ({kalla.name})",
                                           "kategori": "docs", "beslut": "dokumentation", "skal": beskr}))
    return poster


def skriv(namn: str, regel: str, poster: list[dict]) -> None:
    summa: dict[str, int] = {}
    for p in poster:
        summa[p["status"]] = summa.get(p["status"], 0) + 1
        summa[f"beslut:{p.get('beslut', '')}"] = summa.get(f"beslut:{p.get('beslut', '')}", 0) + 1
    m = {"skapad": NU, "regel": regel, "summa": dict(sorted(summa.items())), "filer": poster}
    if (MAL / namn).exists():
        raise SystemExit(f"{namn} finns redan i assets_sorted (skrivs aldrig över)")
    if not TORR:
        (MAL / namn).write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(namn, m["summa"])


def main() -> int:
    v3 = fran_utmapp(S / "r3_ut", "v3")
    v4 = fran_utmapp(S / "final5_cja2", "v4") + fran_utmapp(S / "final5_boss", "v4") + enskilda_bossar() + ovrigt_v4()
    if KROCKAR:
        print("KROCKAR (inget skrivet för dessa):", *KROCKAR, sep="\n  ")
    skriv("manifest_v3.json", "runda 3: projektets uploads (monster-, husdjurs- och raidbossark), omskurna med dagens arkpipeline; "
          "kopiera, aldrig flytta, aldrig skriva över, aldrig radera", v3)
    skriv("manifest_v4.json", "runda 4: Carl johan alm 2 (69 ark), bossmappen (47 ark, 45 enskilda bilder, utrustningsarket), "
          "porträtt, kasserat ark och dokumentation; kopiera, aldrig flytta, aldrig skriva över, aldrig radera", v4)
    return 1 if KROCKAR else 0


if __name__ == "__main__":
    raise SystemExit(main())

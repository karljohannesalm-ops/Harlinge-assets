#!/usr/bin/env python3
"""Inventarium över assets_sorted: en post per fil (sökväg, sha256, bytes, bildstorlek, vad den föreställer och vilket
manifest som beskriver den) och en sha256-dubblettkontroll över hela repot. Dessutom en täckningskontroll: varje
bildfil i projektmappens källmappar (utanför assets_sorted) ska finnas i assets_sorted med samma sha256, eller stå i
UNDANTAG med ett skäl.

    python inventarium.py            skriver assets_sorted/INVENTARIUM.json och INVENTARIUM.md
    python inventarium.py --koll     skriver inget; kod 1 om något saknas, är odokumenterat eller dubblerat
Ligger i assets_sorted/tools/ (verktygen räknas inte som tillgångar).

Dubbletter delas upp: "fel" (samma bytes på två ställen i biblioteket) och "avsedda" (inga: varje kopia som har en
tvilling ska vara förklarad i AVSEDDA_DUBBLETTER med skäl, annars är den ett fel).
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

PROJ = Path("C:/Users/Johannes/Desktop/Idle clicker afk spel")
MAL = PROJ / "assets_sorted"
BILD = {".png", ".webp", ".jpg", ".jpeg", ".gif"}
KALLMAPPAR = ["Pixelsprites", "Idle rpg fighter", "Idle UI och utseende", "assets", "boss assets och animations", "Carl johan alm 2"]
# filer i källmapparna som medvetet inte ligger i biblioteket (sökväg relativt projektmappen, eller mappens prefix)
UNDANTAG: dict[str, str] = {}
AVSEDDA_DUBBLETTER: dict[str, str] = {}
KOLL = "--koll" in sys.argv


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def bildstorlek(p: Path) -> str | None:
    if p.suffix.lower() not in BILD:
        return None
    from PIL import Image

    try:
        with Image.open(p) as im:
            return f"{im.width}x{im.height}"
    except Exception as e:  # noqa: BLE001 – en trasig bild ska synas i inventariet, inte stoppa det
        return f"OLÄSBAR ({type(e).__name__})"


NARA_MAPPAR = ("pixel_art/hd_sheets/", "pixel_art/hd_single/", "2d_painted/hd_sheets/", "2d_painted/hd_single/")
NARA_GRANS = 6  # bitar av 256 i bildhashen: under så är två original samma bild (omkodad, omskalad eller beskuren lite)


def bildhash(p: Path):
    """256 bitars differenshash (17×16 gråskala på grått underlag), oberoende av storlek och kodning."""
    import numpy as np
    from PIL import Image

    with Image.open(p) as im:
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (128, 128, 128, 255))
        g = np.asarray(Image.alpha_composite(bg, im).convert("L").resize((17, 16), Image.LANCZOS), float)
    return (g[:, 1:] > g[:, :-1]).ravel()


def nara_dubbletter(rel_filer: list[str]) -> list[dict]:
    import numpy as np

    valda = [r for r in rel_filer if r.startswith(NARA_MAPPAR) and Path(r).suffix.lower() in BILD]
    if len(valda) < 2:
        return []
    H = np.array([bildhash(MAL / r) for r in valda])
    ut = []
    for i in range(len(valda)):
        d = (H[i + 1:] != H[i]).sum(axis=1)
        for j in np.flatnonzero(d <= NARA_GRANS):
            ut.append({"a": valda[i], "b": valda[i + 1 + j], "bitar": int(d[j])})
    return ut


def manifestposter() -> dict[str, tuple[str, dict]]:
    """Biblioteksrelativ sökväg → (manifestets namn, posten) ur alla manifest i roten."""
    ut: dict[str, tuple[str, dict]] = {}
    for m in sorted(MAL.glob("manifest*.json")):
        data = json.loads(m.read_text(encoding="utf-8"))
        for p in data["filer"] if isinstance(data, dict) else data:
            mal = p.get("till") or p.get("mal")
            if not mal:
                continue
            rel = mal.removeprefix("assets_sorted/")
            if p.get("status") == "komplettering" and rel in ut:  # fler uppgifter om en fil ett tidigare manifest beskriver
                ut[rel] = (f"{ut[rel][0]}+{m.name}", {**ut[rel][1], **p})
                continue
            if p.get("status") == "fanns_redan" and rel in ut:
                continue
            if p.get("status") in ("borttagen_dubblett", "tom_fil"):
                continue  # beskriver en fil som inte (längre) finns i biblioteket
            ut.setdefault(rel, (m.name, p))
    return ut


def beslut_for(rel: str, p: dict) -> str:
    """Manifestets beslut; runda 2:s manifest saknar fältet, då avgör platsen i biblioteket."""
    if p.get("beslut"):
        return str(p["beslut"])
    for prefix, b in (("_review_needed/rework", "omarbete"), ("_review_needed/rejected", "kasserad"),
                      ("_review_needed/references", "referens"), ("_review_needed/ersatta", "ersatt"),
                      ("_review_needed/duplicates", "dubblett"), ("_kallor/", "kalla"), ("docs/", "dokumentation")):
        if rel.startswith(prefix):
            return b
    return "godkand"


def beskriv(p: dict) -> str:
    for k in ("namn", "prompt"):
        if p.get(k):
            return str(p[k])
    return str(p.get("skal", ""))


def main() -> int:
    poster = manifestposter()
    filer = sorted(f for f in MAL.rglob("*") if f.is_file() and ".git" not in f.relative_to(MAL).parts)
    egna = {"INVENTARIUM.json", "INVENTARIUM.md", ".gitattributes"}
    inv = []
    per_sha: dict[str, list[str]] = {}
    odokumenterade = []
    for f in filer:
        rel = f.relative_to(MAL).as_posix()
        if rel in egna or rel.startswith("tools/") or (rel.startswith("manifest") and rel.endswith(".json")) or rel == "sort_log.txt":
            continue
        s = sha(f)
        per_sha.setdefault(s, []).append(rel)
        post = poster.get(rel)
        rad = {"fil": rel, "sha256": s, "bytes": f.stat().st_size, "storlek": bildstorlek(f)}
        if post:
            mn, p = post
            if p.get("sha256") and p["sha256"] != s:
                rad["fel"] = f"sha256 skiljer från {mn}"
            rad.update(manifest=mn, foreställer=beskriv(p), kategori=p.get("kategori"), beslut=beslut_for(rel, p),
                       fran=p.get("fran") or p.get("kalla"), skal=p.get("skal"))
            for k in ("id", "ark", "figur", "animation", "taggar", "spel"):
                if p.get(k) is not None:
                    rad[k] = p[k]
        else:
            odokumenterade.append(rel)
            rad["fel"] = "ingen manifestpost"
        inv.append(rad)
    dubbletter = {s: v for s, v in per_sha.items() if len(v) > 1}
    fel_dubbletter = {s: v for s, v in dubbletter.items() if not all(x in AVSEDDA_DUBBLETTER for x in v[1:])}
    for rad in inv:
        if rad["sha256"] in fel_dubbletter:
            rad["dubblett_av"] = [x for x in fel_dubbletter[rad["sha256"]] if x != rad["fil"]]

    nara = nara_dubbletter([r["fil"] for r in inv])
    for n in nara:
        print("NÄRA-DUBBLETT", n["bitar"], n["a"], n["b"], sep="\n  ")

    # täckning: varje bild i källmapparna finns i biblioteket
    i_bibl = set(per_sha)
    saknas = []
    kallor = 0
    for mapp in KALLMAPPAR:
        for f in sorted((PROJ / mapp).rglob("*")):
            if not f.is_file() or f.suffix.lower() not in BILD:
                continue
            rel = f.relative_to(PROJ).as_posix()
            if any(rel == u or rel.startswith(u.rstrip("/") + "/") for u in UNDANTAG):
                continue
            kallor += 1
            if sha(f) not in i_bibl:
                saknas.append(rel)

    summa = {"filer": len(inv), "unika_sha256": len(per_sha), "dubblettgrupper": len(fel_dubbletter), "nara_dubbletter": len(nara),
             "utan_manifestpost": len(odokumenterade), "kallbilder_kontrollerade": kallor, "kallbilder_saknas": len(saknas),
             "per_beslut": {}, "per_manifest": {}}
    for r in inv:
        summa["per_beslut"][str(r.get("beslut"))] = summa["per_beslut"].get(str(r.get("beslut")), 0) + 1
        summa["per_manifest"][str(r.get("manifest"))] = summa["per_manifest"].get(str(r.get("manifest")), 0) + 1
    print(json.dumps(summa, ensure_ascii=False, indent=1))
    for s, v in fel_dubbletter.items():
        print("DUBBLETT", s[:12], *v, sep="\n  ")
    for x in odokumenterade[:50]:
        print("UTAN POST", x)
    for x in saknas:
        print("SAKNAS I BIBLIOTEKET", x)
    if not KOLL:
        (MAL / "INVENTARIUM.json").write_text(json.dumps(
            {"skapad": time.strftime("%Y-%m-%d %H:%M"), "summa": summa, "undantag": UNDANTAG,
             "dubbletter": fel_dubbletter, "nara_dubbletter": nara, "saknas_i_biblioteket": saknas, "filer": inv},
            ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        md = ["# Inventarium över assetbiblioteket", "",
              f"Skapat {time.strftime('%Y-%m-%d %H:%M')} av inventarium.py. En post per fil finns i `INVENTARIUM.json` "
              "(sökväg, sha256, bytes, bildstorlek, vad filen föreställer, manifest, källa, beslut).", "",
              "| | Antal |", "|---|---|"]
        md += [f"| {k} | {v} |" for k, v in summa.items() if not isinstance(v, dict)]
        md += ["", "## Per beslut", "", "| Beslut | Filer |", "|---|---|"]
        md += [f"| {k} | {v} |" for k, v in sorted(summa["per_beslut"].items())]
        md += ["", "## Per manifest", "", "| Manifest | Filer |", "|---|---|"]
        md += [f"| {k} | {v} |" for k, v in sorted(summa["per_manifest"].items())]
        md += ["", "## Per kategori (godkända)", "", "| Kategori | Filer |", "|---|---|"]
        kat: dict[str, int] = {}
        for r in inv:
            if str(r.get("beslut", "")).startswith("godkand"):
                kat[str(r.get("kategori"))] = kat.get(str(r.get("kategori")), 0) + 1
        md += [f"| {k} | {v} |" for k, v in sorted(kat.items())]
        md += ["", "## Medvetet utanför biblioteket", ""]
        md += [f"- `{k}`: {v}" for k, v in UNDANTAG.items()] or ["- inga"]
        md += ["", "## Dubbletter (samma sha256 på flera ställen)", ""]
        md += [f"- {', '.join(f'`{x}`' for x in v)}" for v in fel_dubbletter.values()] or ["- inga"]
        (MAL / "INVENTARIUM.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return 1 if (fel_dubbletter or odokumenterade or saknas or any("fel" in r for r in inv)) else 0


if __name__ == "__main__":
    raise SystemExit(main())

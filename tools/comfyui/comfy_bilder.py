#!/usr/bin/env python3
"""Spelbilder ur bildpromptarna med ComfyUI (lokalt API): en egen stil per spel, ren genomskinlighet.

Läser spel-generade/<spel>.bildprompts.json (motivet tas ur flashy-prompten) och spelstilar.json (stilen per spel)
och skriver <ut>/<stilmapp>/<spel>/<kategori>/<id>.png. Körs med ComfyUI:s egen python (numpy och Pillow finns där):

    python_embeded\\python.exe comfy_bilder.py --spel=airport_empire --max=5 --provark=prov.png
    python_embeded\\python.exe comfy_bilder.py --alla          # allt; hoppar över färdiga bilder (går att avbryta)

Kedjan per bild: SDXL + Lightning (8 steg; pixelspel även pixel-art-xl) på en känd enfärgad bakgrund -> mask från
BiRefNet -> färgerna räknas fram ur blandningen med den kända bakgrunden (ingen ljus eller mörk kant) -> beskärs och
centreras -> pixelspel skalas ner till sitt rutnät med begränsad palett och hård kant. Spel med `sken` (neon) genereras
på svart och ljuset blir genomskinlighet. Fröet kommer ur spel+objekt, så samma körning ger samma bild.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

API = "http://127.0.0.1:8188"
MODELL = "sd_xl_base_1.0.safetensors"
VAE = "sdxl_vae_fp16fix.safetensors"
PIXEL_LORA = "pixel-art-xl.safetensors"
SNABB_LORA = "sdxl_lightning_8step_lora.safetensors"
BG_MODELL = "birefnet.safetensors"
GRA = (128, 128, 128)

KATEGORI = {"gen": "generatorer", "uppg": "uppgraderingar", "res": "resurser", "mil": "milstolpar",
            "lager": "lager", "fiende": "fiender", "bygg": "byggnader", "akt": "aktiviteter"}

NEG = ("text, letters, words, numbers, watermark, signature, logo, stamp, frame, border, multiple objects, "
       "cropped, cut off, blurry, jpeg artifacts, scenery, landscape, room, floor, ground, cast shadow, drop shadow, "
       "gradient background, white background, paper background, vignette, photo, pattern, seamless, tiled, "
       "repeating, wallpaper, texture sheet, collage, grid, card, label text, typography, scattered pieces")
NEG_PIXEL = ", smooth shading, anti-aliasing, 3d render, realistic"

STILORD = re.compile(r"cartoon|illustration|\b2d\b|outline|vivid|vibrant|colors|colorful|transparent|no text|"
                     r"pixel|snes|8-bit|16-bit|neon|noir|black and white|monochrome|ink|backdrop|style", re.I)


def motiv(prompt: str) -> str:
    """Motivet = flashy-promptens bitar fram till den första som beskriver stil."""
    bitar = [b.strip() for b in prompt.split(",")]
    ut = []
    for b in bitar:
        if STILORD.search(b):
            break
        ut.append(b)
    return ", ".join(ut) or bitar[0]


def skriv_prompt(mot: str, stil: dict) -> str:
    if stil.get("sken"):
        bg = "glowing on a pure solid black background"
    elif stil.get("morkbg"):
        bg = "isolated on a plain flat solid dark charcoal background"
    else:
        bg = "isolated on a plain flat solid medium gray background"
    return f"one single {mot} as a game icon, {stil['stil']}, one compact centered object with empty space around it, {bg}"


def fro(spel: str, objekt: str) -> int:
    return int(hashlib.sha256(f"{spel}|{objekt}".encode()).hexdigest()[:12], 16)


def anrop(vag: str, data: dict | None = None) -> dict:
    req = urllib.request.Request(API + vag, data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def arbetsflode(pos: str, stil: dict, seed: int, storlek: int, steg: int, cfg: float) -> dict:
    g = {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": MODELL}},
        "2": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "lora_name": SNABB_LORA, "strength_model": 1.0}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": VAE}},
        "6": {"class_type": "EmptyLatentImage", "inputs": {"width": storlek, "height": storlek, "batch_size": 1}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["3", 0]}},
        "9": {"class_type": "SaveImage", "inputs": {"images": ["8", 0], "filename_prefix": "spelbild/bild"}},
        "10": {"class_type": "LoadBackgroundRemovalModel", "inputs": {"bg_removal_name": BG_MODELL}},
        "11": {"class_type": "RemoveBackground", "inputs": {"bg_removal_model": ["10", 0], "image": ["8", 0]}},
        "12": {"class_type": "MaskToImage", "inputs": {"mask": ["11", 0]}},
        "13": {"class_type": "SaveImage", "inputs": {"images": ["12", 0], "filename_prefix": "spelbild/mask"}},
    }
    modell, clip = ["2", 0], ["1", 1]
    if stil.get("pixel"):
        g["5b"] = {"class_type": "LoraLoader", "inputs": {"model": modell, "clip": clip, "lora_name": PIXEL_LORA,
                                                          "strength_model": 1.0, "strength_clip": 1.0}}
        modell, clip = ["5b", 0], ["5b", 1]
    neg = NEG + (NEG_PIXEL if stil.get("pixel") else "")
    g["4"] = {"class_type": "CLIPTextEncode", "inputs": {"text": pos, "clip": clip}}
    g["5"] = {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": clip}}
    g["7"] = {"class_type": "KSampler", "inputs": {
        "model": modell, "positive": ["4", 0], "negative": ["5", 0], "latent_image": ["6", 0],
        "seed": seed, "steps": steg, "cfg": cfg, "sampler_name": "euler", "scheduler": "sgm_uniform", "denoise": 1.0}}
    return g


def kor(graf: dict) -> dict[str, Image.Image]:
    pid = anrop("/prompt", {"prompt": graf, "client_id": "spelbilder"})["prompt_id"]
    while True:
        h = anrop(f"/history/{pid}")
        if pid in h:
            st = h[pid].get("status", {})
            if st.get("status_str") == "error":
                raise RuntimeError(json.dumps(st.get("messages", []))[:800])
            if st.get("completed"):
                break
        time.sleep(0.5)
    ut = {}
    for nod, o in h[pid]["outputs"].items():
        for b in o.get("images", []):
            q = urllib.parse.urlencode({"filename": b["filename"], "subfolder": b["subfolder"], "type": b["type"]})
            with urllib.request.urlopen(f"{API}/view?{q}", timeout=60) as r:
                ut[nod] = Image.open(io.BytesIO(r.read())).copy()
    return ut


# ---------- efterbehandling ----------

def kantfarg(rgb: np.ndarray) -> np.ndarray:
    k = np.concatenate([rgb[:8].reshape(-1, 3), rgb[-8:].reshape(-1, 3), rgb[:, :8].reshape(-1, 3), rgb[:, -8:].reshape(-1, 3)])
    return np.median(k, axis=0)


def avblanda(rgb: np.ndarray, a: np.ndarray, bg: np.ndarray) -> np.ndarray:
    """Pixeln = a*F + (1-a)*B  =>  F = (I - (1-a)B)/a. Tar bort bakgrundens färg ur kanterna."""
    f = (rgb - (1 - a[..., None]) * bg) / np.maximum(a, 1e-3)[..., None]
    return np.clip(f, 0, 1)


def sken(rgb: np.ndarray, mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Neon på svart: ljuset är genomskinligheten (additivt), så skenet följer med men inte den svarta rutan."""
    svart = kantfarg(rgb)
    ljus = np.clip(rgb - svart, 0, 1).max(-1) / max(1e-3, 1 - float(svart.max()))
    a = np.maximum(np.clip((ljus - 0.06) / 0.94, 0, 1), mask)
    f = np.clip((rgb - (1 - a[..., None]) * svart) / np.maximum(a, 1e-3)[..., None], 0, 1)
    return f, a


def beskar(img: Image.Image, luft: float) -> Image.Image:
    a = np.asarray(img)[..., 3]
    ys, xs = np.nonzero(a > 8)
    if len(xs) == 0:
        return img
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    sida = int(max(x1 - x0, y1 - y0) * (1 + 2 * luft))
    ny = Image.new("RGBA", (sida, sida), (0, 0, 0, 0))
    ny.paste(img.crop((x0, y0, x1, y1)), ((sida - (x1 - x0)) // 2, (sida - (y1 - y0)) // 2))
    return ny


def pixla(img: Image.Image, rutnat: int, farger: int) -> Image.Image:
    # Förmultiplicera, skala ner med medelvärde, dela tillbaka: inga mörka eller ljusa kanter.
    arr = np.asarray(img).astype(np.float32) / 255
    pm = arr.copy()
    pm[..., :3] *= pm[..., 3:4]
    liten = np.asarray(Image.fromarray((pm * 255).astype(np.uint8)).resize((rutnat, rutnat), Image.BOX)).astype(np.float32) / 255
    a = liten[..., 3]
    rgb = np.clip(liten[..., :3] / np.maximum(a, 1e-3)[..., None], 0, 1)
    hard = a >= 0.5
    p = Image.fromarray((rgb * 255).astype(np.uint8)).quantize(colors=farger, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    ut = np.zeros((rutnat, rutnat, 4), np.uint8)
    ut[..., :3] = np.asarray(p.convert("RGB"))
    ut[..., 3] = np.where(hard, 255, 0)
    ut[~hard, :3] = 0
    # En pixels mörk kontur runt motivet, som i biblioteket (assets_sorted/pixel_art/32px).
    p = np.pad(hard, 1)
    granne = p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
    kontur = granne & ~hard
    ut[kontur] = (24, 18, 22, 255)
    return Image.fromarray(ut)


def rakant(mask: Image.Image) -> float:
    """Andel av den råa bildens kant som är motiv: ett mönster eller en ruta som fyller hela bilden."""
    m = np.asarray(mask.convert("L")) > 127
    kant = np.concatenate([m[:6].ravel(), m[-6:].ravel(), m[:, :6].ravel(), m[:, -6:].ravel()])
    return float(kant.mean())


def kvalitet(img: Image.Image) -> list[str]:
    """Enkla prov på färdig bild: tom, för liten, eller uppdelad i flera bitar (skräp bredvid motivet)."""
    a = np.asarray(img)[..., 3] > 127
    fel = []
    andel = a.mean()
    if andel < 0.08:
        fel.append(f"liten({andel:.2f})")
    # Flera stora delar: räkna fyllda rader/kolumner med luckor (billigt, utan scipy).
    for axel in (0, 1):
        proj = a.any(axis=axel).astype(int)
        hopp = np.count_nonzero(np.diff(proj) == 1) + int(proj[0])
        if hopp > 2:
            fel.append(f"delar{axel}({hopp})")
    return fel


def efterbehandla(bild: Image.Image, mask: Image.Image, stil: dict, storlek: int) -> Image.Image:
    rgb = np.asarray(bild.convert("RGB")).astype(np.float32) / 255
    m = np.asarray(mask.convert("L")).astype(np.float32) / 255
    if stil.get("sken"):
        f, a = sken(rgb, m)
    else:
        a = m
        f = avblanda(rgb, a, kantfarg(rgb))
    a = np.where(a < 0.02, 0, a)
    ut = np.concatenate([f, a[..., None]], -1)
    ut[a == 0, :3] = 0
    img = beskar(Image.fromarray((ut * 255 + 0.5).astype(np.uint8), "RGBA"), 0.06)
    if stil.get("pixel"):
        return pixla(img, stil["pixel"], stil.get("farger", 32))
    return img.resize((storlek, storlek), Image.LANCZOS)


def provark(bilder: list[tuple[str, Image.Image]], fil: Path, per_rad: int = 5) -> None:
    """Bilderna på mörk, ljus och rutig bakgrund (tre rader per grupp), för att se kanterna."""
    cell = 128
    rader = (len(bilder) + per_rad - 1) // per_rad
    ark = Image.new("RGB", (cell * per_rad, cell * 3 * rader), (60, 60, 60))
    for i, (_, b) in enumerate(bilder):
        stor = b.resize((cell - 12, cell - 12), Image.NEAREST if b.width <= 128 else Image.LANCZOS)
        r, k = divmod(i, per_rad)
        for j, bg in enumerate([(24, 24, 30), (245, 243, 238), None]):
            ruta = Image.new("RGB", (cell, cell), bg or (200, 200, 200))
            if bg is None:
                for y in range(0, cell, 16):
                    for x in range(0, cell, 16):
                        if (x + y) // 16 % 2:
                            ruta.paste((150, 150, 150), (x, y, x + 16, y + 16))
            ruta.paste(stor, (6, 6), stor)
            ark.paste(ruta, (k * cell, (r * 3 + j) * cell))
    ark.save(fil)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--promptar", default=r"C:\Users\Johannes\Idle-Harlinge\spel-generade")
    ap.add_argument("--stilar", default=str(Path(__file__).with_name("spelstilar.json")))
    ap.add_argument("--ut", default=r"C:\Users\Johannes\Idle-Harlinge-bilder")
    ap.add_argument("--spel", default="")
    ap.add_argument("--alla", action="store_true")
    ap.add_argument("--objekt", default="", help="kommaseparerade objekt, t.ex. gen:taxi,res:guld")
    ap.add_argument("--max", type=int, default=0, help="högst så många bilder per spel")
    ap.add_argument("--storlek", type=int, default=1024)
    ap.add_argument("--slutstorlek", type=int, default=512)
    ap.add_argument("--steg", type=int, default=8)
    ap.add_argument("--cfg", type=float, default=1.5)
    ap.add_argument("--forsok", type=int, default=3, help="nya frön för en bild som inte klarar proven")
    ap.add_argument("--om", action="store_true", help="gör om bilder som redan finns")
    ap.add_argument("--provark", default="")
    a = ap.parse_args()

    if sys.platform == "win32":  # håll datorn vaken medan skriptet kör (ändrar ingen inställning)
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
    stilar = json.loads(Path(a.stilar).read_text(encoding="utf-8"))["spel"]
    filer = sorted(Path(a.promptar).glob("*.bildprompts.json"))
    if not a.alla:
        valda = set(a.spel.split(","))
        filer = [f for f in filer if f.name.split(".")[0] in valda]
    if not filer:
        sys.exit("Inga bildpromptar valda (--spel=<id> eller --alla).")
    objekt = set(filter(None, a.objekt.split(",")))
    ut = Path(a.ut)
    ut.mkdir(parents=True, exist_ok=True)
    logg = ut / "logg.jsonl"
    totalt, prov, t0 = 0, [], time.time()
    for f in filer:
        d = json.loads(f.read_text(encoding="utf-8"))
        spel = d["spel"]
        stil = stilar.get(spel)
        if not stil:
            print(f"HOPPAR ÖVER {spel}: ingen stil i spelstilar.json", flush=True)
            continue
        # Ett motiv per objekt: flashy-prompten, annars den första prompten för objektet.
        motiven: dict[str, str] = {}
        for p in d["promptar"]:
            if p["tema"] == "flashy" or p["objekt"] not in motiven:
                motiven[p["objekt"]] = motiv(p["prompt"])
        gjorda = 0
        for obj, mot in motiven.items():
            if objekt and obj not in objekt:
                continue
            sort, _, oid = obj.partition(":")
            mal = ut / stil["mapp"] / spel / KATEGORI.get(sort, sort) / f"{oid}.png"
            if mal.exists() and not a.om:
                continue
            pos = skriv_prompt(mot, stil)
            seed = fro(spel, obj)
            b0 = time.time()
            img, fel, forsok = None, ["inget"], 0
            try:
                # Nytt frö tills bilden klarar proven (högst --forsok gånger); annars behålls den med minst fel.
                for forsok in range(a.forsok):
                    s = seed + forsok * 7919
                    res = kor(arbetsflode(pos, stil, s, a.storlek, a.steg, a.cfg))
                    ny = efterbehandla(res["9"], res["13"], stil, a.slutstorlek)
                    nyfel = kvalitet(ny) + ([f"fyller({rakant(res['13']):.2f})"] if rakant(res["13"]) > 0.12 else [])
                    if img is None or len(nyfel) < len(fel):
                        img, fel, bast, seed_ut = ny, nyfel, res, s
                    if not nyfel:
                        break
                res = bast
            except Exception as e:  # noqa: BLE001 - en trasig bild ska inte stoppa resten
                print(f"FEL {spel} {obj}: {e}", flush=True)
                continue
            mal.parent.mkdir(parents=True, exist_ok=True)
            img.save(mal, optimize=True)
            ra = ut / "_ra" / spel / KATEGORI.get(sort, sort)
            ra.mkdir(parents=True, exist_ok=True)
            res["9"].save(ra / f"{oid}.png")
            post = {"spel": spel, "objekt": obj, "fil": str(mal.relative_to(ut)).replace("\\", "/"), "stil": stil["mapp"],
                    "seed": seed_ut, "forsok": forsok + 1, "prompt": pos, "steg": a.steg, "cfg": a.cfg, "granska": fel,
                    "sek": round(time.time() - b0, 1), "tid": time.strftime("%Y-%m-%d %H:%M")}
            with logg.open("a", encoding="utf-8") as lf:
                lf.write(json.dumps(post, ensure_ascii=False) + "\n")
            gjorda += 1
            totalt += 1
            prov.append((f"{spel} {obj}", img))
            print(f"[{totalt}] {spel} {obj} {time.time() - b0:.1f}s x{forsok + 1} {' '.join(fel)}", flush=True)
            if a.max and gjorda >= a.max:
                break
    if a.provark and prov:
        provark(prov, Path(a.provark))
    if totalt:
        print(f"Klart: {totalt} bilder på {time.time() - t0:.0f}s ({(time.time() - t0) / totalt:.1f}s/bild)")


if __name__ == "__main__":
    main()

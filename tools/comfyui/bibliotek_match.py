"""Förslag: vilka objekt i pixelspelen kan ta en befintlig bild ur assets_sorted/pixel_art/32px (bara läser).

Skriver match_<spel>.json (objekt -> bästa kandidater) och ett kontaktark för att granska förslagen med ögonen.
"""
import json
import re
import sys
from pathlib import Path

from PIL import Image

LIB = Path(r"C:\Users\Johannes\Desktop\Idle clicker afk spel\assets_sorted\pixel_art\32px")
PROMPTAR = Path(r"C:\Users\Johannes\Idle-Harlinge\spel-generade")
sys.path.insert(0, str(Path(__file__).parent))
from comfy_bilder import motiv  # noqa: E402

STOPP = set("a an the of with and on in at by to from for its into small large big tall single pair".split())
SYN = {"coins": "coin", "coin": "coin", "gold": "gold", "gemstone": "gem", "gems": "gem", "jewel": "gem", "potion": "potion",
       "bottle": "potion", "vial": "potion", "flask": "potion", "tonic": "potion", "key": "key", "keys": "key",
       "sword": "sword", "swords": "sword", "blade": "sword", "dagger": "dagger", "axe": "axe", "axes": "axe",
       "pickaxe": "pickaxe", "pickaxes": "pickaxe", "hammer": "hammer", "shield": "shield", "helmet": "helmet",
       "scroll": "scroll", "book": "book", "ledger": "book", "fish": "fish", "bread": "bread", "ore": "ore",
       "ingots": "ingot", "ingot": "ingot", "chest": "chest", "coffer": "chest", "gauntlet": "gauntlet",
       "ring": "ring", "amulet": "amulet", "lantern": "lantern", "skull": "skull", "skeleton": "skeleton",
       "boot": "boot", "boots": "boot", "herbs": "herb", "herb": "herb", "crown": "crown", "log": "log", "logs": "log",
       "wheat": "wheat", "grain": "wheat", "mushroom": "mushroom", "crystal": "crystal", "shard": "crystal"}


def ord_(s: str) -> set[str]:
    w = [x for x in re.split(r"[^a-z]+", s.lower()) if x and x not in STOPP]
    return {SYN.get(x, x) for x in w}


def huvud(s: str) -> str | None:
    for x in reversed(re.split(r"[^a-z]+", s.lower().split(" with ")[0])):
        if x in SYN:
            return SYN[x]
    return None


def main(spel: str) -> None:
    lib = [(p, ord_(p.stem.split("__")[0]), str(p.relative_to(LIB)).replace("\\", "/")) for p in LIB.rglob("*.png")]
    d = json.loads((PROMPTAR / f"{spel}.bildprompts.json").read_text(encoding="utf-8"))
    mot = {}
    for p in d["promptar"]:
        if p["tema"] == "flashy" or p["objekt"] not in mot:
            mot[p["objekt"]] = motiv(p["prompt"])
    ut, rader = {}, []
    for obj, m in mot.items():
        h = huvud(m)
        if not h:
            continue
        w = ord_(m)
        kand = []
        for p, lw, rel in lib:
            if h not in lw:
                continue
            kand.append((len(w & lw) / len(w), rel, p))
        kand.sort(key=lambda k: -k[0])
        if kand:
            ut[obj] = {"motiv": m, "kandidater": [k[1] for k in kand[:4]]}
            rader.append((obj, m, [k[2] for k in kand[:4]]))
    Path(__file__).with_name(f"match_{spel}.json").write_text(json.dumps(ut, indent=1, ensure_ascii=False), encoding="utf-8")
    cell = 96
    ark = Image.new("RGB", (cell * 4, cell * max(1, len(rader))), (40, 40, 48))
    for r, (_, _, ps) in enumerate(rader):
        for k, p in enumerate(ps):
            im = Image.open(p).convert("RGBA").resize((cell - 8, cell - 8), Image.NEAREST)
            ark.paste(im, (k * cell + 4, r * cell + 4), im)
    ark.save(Path(__file__).with_name(f"match_{spel}.png"))
    print(spel, len(mot), "objekt,", len(ut), "med kandidater")
    for i, (obj, m, ps) in enumerate(rader):
        print(i, obj, "|", m, "|", " ; ".join(p.stem[:40] for p in ps))


if __name__ == "__main__":
    for s in sys.argv[1:]:
        main(s)

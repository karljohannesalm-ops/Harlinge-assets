# CJ2: johannes GPT-ark 2026-12-11

Sexton ark på magenta (15 med saker i 6 × 5 rutor, ett är skärmen Utrustning som stilreferens) och sex lösa
stilreferenser på svart (kylskåp, glasögon, medalj, höbal, grind, Clio), skickade av johannes 2026-12-11 med orden
"Mer assets … Tänk att gården ska vara schysst att vara på".

- `ARK/` originalen, orörda (namnen är våra; sha256 i `MANIFEST.json`).
- `SKURNA/<ark>/<id>.png` en bild per sak, friläggd och beskuren. `SKURNA/referenser/` de sex lösa bilderna, friläggda.
- `_granskning/<ark>.png` alla saker i ett ark på rutigt underlag.
- `MANIFEST.json` en post per sak: id, svenskt namn, kategori (byggnad, rekvisita, husdel, markruta, ikon), ark, rad,
  kolumn, fil, storlek och sha256.

Skuret med `tools/gpt_ark.py` i spelrepot Carl-Johan-Alm2 (namnen står i `tools/gpt-ark/ark.json` där).
Status: johannes eget material, skuret men inte granskat bild för bild. Det spelet använder står i spelets
`public/vy/carljohan/*/KALLOR.json`.

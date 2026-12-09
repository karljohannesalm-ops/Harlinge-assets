# Spelbilder till de 35 massgenererade spelen (ComfyUI, ogranskade)

Säkrat 2026-12-09 från johannes dator (`C:\Users\Johannes\Idle-Harlinge-bilder`), kopierat oförändrat.

- `platt_vektor/<spel>/<kategori>/<id>.png`: färdig bild (frilagd), stil per spel ur `tools/comfyui/spelstilar.json`.
- `_ra/<spel>/...`: rå SDXL-utdata före friläggning.
- `logg.jsonl`: en rad per bild (prompt, seed, steg, försök, `granska` = prov som inte klarades).
- `kor.log`: körningens logg. Körningen stannade efter `airport_empire` (90 bilder): skriptet hittade inte
  `spel-generade/<spel>.bildprompts.json` i Idle-Harlinge.

Ligger under `_review_needed` tills varje spel är granskat; därefter kopieras det in i biblioteket med egen manifestfil.
Skripten som gjorde bilderna ligger i `tools/comfyui/`.

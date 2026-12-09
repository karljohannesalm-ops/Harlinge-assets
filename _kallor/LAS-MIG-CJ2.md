# Källor för Carl-Johan Alm 2

Säkrat från `C:\Users\Johannes\Desktop\SpelAssets` 2026-12-09, så att inget ligger bara lokalt.

- `cj2_vertex/`: allt Vertex-arbete. `VERTEX/ut/` är råbilderna med en `.md` per bild (prompten), `VERTEX/block/` och
  `VERTEX/ref/` är indata, `SKURNA/` är de skurna spritesen med json, `REF-*.png` är referensbilderna,
  `fardiga_assets/` och `generera.py`/`assets.csv` den första omgången. Skriptet `VERTEX/vertex_kor.py` läser projektet ur
  `VERTEX/installningar.json` eller `GOOGLE_CLOUD_PROJECT`; inga nycklar ligger här.
- `cj2_ljud/`: ElevenLabs-ljuden (`ut/`, 254 mp3 i Git LFS), körloggen `ut/logg.jsonl`, `ut/status.csv`, listorna
  `ljud.json` och `LJUDLISTA.md` och skriptet `elevenlabs_kor.py`, som läser nyckeln ur `ELEVENLABS_API_KEY`.

Ingenting här är granskat eller inlagt i inventariet ännu. Zip-paketen som fanns på skrivbordet är utelämnade, eftersom
de bara innehöll samma filer som mapparna.

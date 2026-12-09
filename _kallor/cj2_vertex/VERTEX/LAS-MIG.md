# Vertex: så kör du beställningen

Allt som återstår av grafiken (det som inte redan är skuret i `SKURNA/`) är **422 bilder med 3 149 rutor**, en bild
per motiv. Varje animation ritas i en och samma bild, så att bildrutorna blir lika, och riktningen bakifrån (nv) får
den färdiga framifrån (sv) som förlaga. Små enstaka saker, som ikoner och rekvisita, samlas högst 12 i en bild.
Skriptet skickar bilderna till Vertex, sparar svaren och skär dem direkt till rutor i `SKURNA/<bild>/`.

Promptlistan finns i `PROMPTLISTA.md`: en tabell först och sedan varje prompt i sin helhet. Den listan är bara för
att läsa: skriptet hämtar samma prompter ur `bilder.json`.

## Varför inte Imagen
Google har avvecklat Imagen i Vertex. Ändpunkterna skrevs av 2026-03-24 och skulle vara bortflyttade före
2026-06-30. Ersättaren är Geminis bildmodeller ("Nano Banana"), som tar en text och upp till 14 förlagor per bild.
- **Standard: `gemini-3-pro-image` (Nano Banana Pro).** Den här modellen har uttryckligt stöd för stilförlagor, och
  det är det som håller stilen lika från bild till bild. Den kostar cirka 0,134 USD per bild, alltså cirka 57 USD
  om allt körs en gång.
- **Billigare: `--modell gemini-nano-banana-2.1`.** Cirka 0,034–0,05 USD per bild. Den har inga uttryckliga
  stilförlagor.
- Imagens "negativa prompt" finns inte i de här modellerna. Förbuden står därför i klartext i prompten. Seed skickas
  med, och tar modellen inte emot det fortsätter skriptet utan seed.

## På johannes dator (PowerShell, C:\Users\Johannes\Desktop\SpelAssets)
Ditt eget `generera.py` ligger kvar som det är. Paketet hamnar i en egen mapp, `cj2-vertex`. Projekt, plats (`global`)
och modell står redan i `assets\VERTEX\installningar.json`, så de behöver du inte skriva.
```
Set-Location "C:\Users\Johannes\Desktop\SpelAssets"
Expand-Archive -Path ".\VERTEX-PAKET.zip" -DestinationPath ".\cj2-vertex" -Force
Set-Location ".\cj2-vertex\assets\VERTEX"
python -m pip install --upgrade google-genai pillow numpy
python vertex_kor.py --modeller
python vertex_kor.py --torr
python vertex_kor.py --nyckel
python vertex_kor.py --godkann-nyckel
python vertex_kor.py --prio 1
python vertex_kor.py --prio 2
python vertex_kor.py --prio 3
```
`--modeller` provar vilka bildmodeller som svarar i ditt projekt. Står `gemini-3-pro-image` som "svarar" är allt
klart. Står den som "nej", skriv en modell som svarar i `installningar.json`. `gemini-3.1-flash-lite-image`, som
ditt eget skript använder, fungerar också, men den ritar bara i 1K. Då blir husen, närbilderna och bossarna mindre
skarpa, och skriptet växlar själv ner till 1K.

## En gång: förbered datorn
1. Packa upp `VERTEX-PAKET.zip`. Du får mappen `assets/`, med `VERTEX/`, `skript/`, förlagorna `REF-*.png` och de
   rutor ur `SKURNA/` som behövs som förlaga.
2. Installera Python 3.10 eller senare och kör `pip install google-genai pillow numpy`.
3. Installera gcloud, logga in med `gcloud auth application-default login` och slå på Vertex AI i projektet:
   `gcloud services enable aiplatform.googleapis.com --project MITT-PROJEKT`. Projektet måste ha betalning påslagen.
4. Gå till `assets/VERTEX/` och kontrollera att modellen finns:
   `python3 vertex_kor.py --projekt MITT-PROJEKT --modeller`. Heter den något annat i listan, till exempel med
   `-preview` på slutet, så ger du det namnet med `--modell`.

## Körningen, i fyra steg
```
python3 vertex_kor.py --projekt MITT-PROJEKT --torr       # visar vad som körs och vad som väntar, anropar inget
python3 vertex_kor.py --projekt MITT-PROJEKT --nyckel     # 1. nyckelbilden av Carl-Johan (sv och nv, utan keps)
python3 vertex_kor.py --godkann-nyckel                    # 2. när den ser rätt ut: blir REF-cj0-iso.png
python3 vertex_kor.py --projekt MITT-PROJEKT --prio 1     # 3. allt P1, sedan --prio 2 och --prio 3
```
- **Steg 1:** titta på `ut/vx_char_cj0_key.png`. Ser den fel ut, kör om den med en rättelse:
  `--om vx_char_cj0_key --extra "Hair smaller, sweater dark charcoal."`
- **Nyckelbilden låser resten.** Carl-Johans grundkropp, porträtt och dockans lager (49 bilder) startar inte förrän
  `REF-cj0-iso.png` finns. Dockans lager väntar dessutom på grundkroppens skurna rutor, eftersom plaggen ritas exakt
  på dem.
- **Avbrott är ofarligt.** Det som redan är skuret körs inte igen. Det betyder att du kan avbryta och starta om
  när du vill, och köra flera gånger.
- **Kvoten (429):** två anrop går samtidigt (`--parallellt`) med minst 6 s mellan (`--takt`). Vid 429 pausar alla
  och försöker igen (1, 2, 4, 8 min, högst 10 min); brutna anslutningar och 5xx försöks också igen.
- **`--rita-om-fel`:** bilder där skärningen hittar fel antal motiv ritas om en gång med ny seed (den gamla sparas i
  `ut\underkanda\`), högst två gånger per bild. Det som redan är skuret rörs aldrig.

## Granska och göra om
- Svaren hamnar i `ut/<bild>.png` och rutorna i `SKURNA/<bild>/<ruta>.png`. Arkskäraren skriver `rapport.json` i
  samma mapp och skriver ut rutor med fel direkt, till exempel ett motiv som är större än sin ruta.
- **Gör om en bild:** `python3 vertex_kor.py --projekt MITT-PROJEKT --om <bild> --extra "<rättelse på engelska>"`.
  Det tar bort bildens skurna rutor och ritar den igen, med rättelsen sist i prompten.
- **Gör om något från GPT-arken:** skriv rutans eller assetens id i `omgors.txt` och bygg om listan med
  `python3 skript/vertex.py` (i projektmappen). Två rader står där redan: blanketten K-77 med texten "Approva"
  och eken som blev för bred.
- Allt som körts står i `ut/logg.jsonl`, med fel och rättelser.

## Skicka tillbaka
Zippa `assets/SKURNA/vx_*` och `assets/VERTEX/ut/` och skicka dem i tråden. Rutorna har samma namn som i
beställningen, så granskningen och spelet tar dem som de är.

## Hur det hänger ihop (för den som ändrar)
- `skript/vertex.py` bygger `bilder.json`, `block/*.md`, `PROMPTLISTA.md`, `ref/PROV-*.png` och `VERTEX-PAKET.zip`
  ur arkblocken i `ARK/`, ur PROMPT-MALL.md (avsnitt 2–4, samma stilregler som GPT fick) och ur det som redan är
  skuret. Den körs sist i `skript/bygg.py`.
- **Förlagorna** väljs som i GPT-beställningen (`bestallning.forlagor`). Till dem kommer stilprov ur rutor som redan
  är godkända (`ref/PROV-*.png`: hus, rekvisita, närbilder, effekter, fordon). Figurer och porträtt är inte med,
  eftersom de godkända har rödbrunt hår. Därför står det också i prompten att håret alltid är ljusbrunt, även när
  förlagan för den andra riktningen visar det rödare.
- **Rutnätet:** varje ruta har ett magenta mellanrum (4 konstpixlar, 8 för hus och närbilder), så att motiven aldrig
  rör varandra. Varje bild får det minsta formatet där en konstpixel blir minst 4×4 bildpunkter (3×3 från 128 px).
  `skar.py` läser `GUTTER` och `ART_PIXEL` ur blocket. Ger modellen en annan storlek än den beställda, skalar
  skriptet rutnätet efter svaret.
- **Prov utan nätet:** `python3 -I skript/vertex_prov.py` (kräver google-genai). Det kör `vertex_kor.py` mot en
  låtsad Vertex som ritar kända figurer i 30 olika rutnät, i 93 % av storleken och lätt suddiga. Sedan skärs allt och
  jämförs med figurerna.

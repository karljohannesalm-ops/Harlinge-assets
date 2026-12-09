# Ljudeffekterna med ElevenLabs: så kör du

Det här paketet gör alla ljudeffekter som Carl-Johan Alm 2: Originalet behöver: **254 ljud** (UI, mjölken, telefonen,
Clion, gården, kommunen, tiden, progression och prestige, strid, alla förmågor, bossarnas och monstrens varningar,
loot, händelser, karaktärer och 11 miljöloopar). Musik är inte med. Hela listan med prompter står i `LJUDLISTA.md`.

**Kostnad:** ElevenLabs tar 40 credits per sekund ljud när längden anges, och skriptet anger alltid längden.
Allt tillsammans är 457,8 s, alltså cirka **18 312 credits**. Du har 23 000, så cirka 4 700 blir kvar till omgörningar.

| Prio | Vad | Ljud | Credits |
| --- | --- | --- | --- |
| 1 | Kapitel 0–3 och det som hörs hela tiden | 68 | 4 688 |
| 2 | Strid, förmågor, loot, kommunen, mitten av spelet | 143 | 9 572 |
| 3 | Sent spel och endgame | 43 | 4 052 |

Skriptet behöver bara Python (samma som för Vertex). Inget annat ska installeras.

## 1. Skaffa API-nyckeln (en gång)
1. Logga in på https://elevenlabs.io och öppna https://elevenlabs.io/app/settings/api-keys
   (profilbilden → **API Keys** om länken inte går direkt).
2. Tryck **Create API Key**. Namn: `cj2-ljud`.
3. Under behörigheterna: slå på **Sound Effects** (eller "Text to Sound Effects"). Det är den enda som behövs.
   Finns en behörighet för kontot/användaren att läsa (User, Read), slå på den också, så visar skriptet saldot.
   Finns den inte gör det inget: kostnadsspärren räknar själv allt skriptet har använt.
   Sätt gärna **Credit quota** till `20000` om rutan finns: då kan nyckeln aldrig använda mer, vad som än händer.
4. Kopiera nyckeln (den börjar med `sk_`). Den visas bara en gång. Skicka den aldrig i chatten.

## 2. Packa upp och gör torrprovet
Öppna PowerShell och kör rad för rad:
```
Set-Location "C:\Users\Johannes\Desktop\SpelAssets"
Expand-Archive -Path ".\ELEVENLABS-PAKET.zip" -DestinationPath "." -Force
Set-Location ".\cj2-ljud"
python elevenlabs_kor.py --torr
```
Torrprovet anropar ingenting och behöver ingen nyckel. Det visar hur många ljud som ska göras, per kategori, och vad
det kostar.

## 3. Lägg in de gamla CJA-ljuden (valfritt, sparar credits)
1. Kopiera ljuden från första CJA-spelet till mappen `cj2-ljud\befintliga\` (mp3, wav, ogg, m4a och flac går bra,
   undermappar också).
2. Kör `python elevenlabs_kor.py --matcha`. Det föreslår vilket id varje gammal fil kan ersätta.
3. Lyssna, och markera de som duger, en rad per ljud:
   `python elevenlabs_kor.py --tackt sfx_milk_gulp_1 klunk1.wav`
   (det skrivs i `tackta.csv`, som du också kan skriva i för hand: `id;fil`).
4. Kör `python elevenlabs_kor.py --torr` igen. De täckta ljuden räknas bort från kostnaden och kopieras till `ut\`
   med rätt namn när du kör.

## 4. Sätt nyckeln
Varje gång du öppnar ett nytt PowerShell-fönster (nyckeln syns inte på skärmen och hamnar inte i historiken):
```
$env:ELEVENLABS_API_KEY = Read-Host "Klistra in ElevenLabs-nyckeln"
python elevenlabs_kor.py --saldo
```
`--saldo` visar hur många credits kontot har kvar. Saknar nyckeln läsrätt för kontot säger det det i stället, och då ser du saldot på elevenlabs.io. Vill du slippa sätta nyckeln varje gång, kör en gång
`[Environment]::SetEnvironmentVariable("ELEVENLABS_API_KEY", (Read-Host "Nyckel"), "User")` och öppna ett nytt fönster.

## 5. Kör
```
python elevenlabs_kor.py --prio 1
```
Skriptet visar vad det ska göra och vad det kostar, och frågar. Skriv `ja`. Lyssna på några ljud i `ut\` innan du
fortsätter:
```
python elevenlabs_kor.py --prio 2
python elevenlabs_kor.py --prio 3
```
- **Avbrott är ofarligt.** Ett ljud som redan finns i `ut\` görs aldrig om. Kör samma kommando igen så fortsätter det.
- **Kostnadsspärren:** skriptet räknar allt det har använt i alla körningar (`ut\logg.jsonl`) och startar inte en
  körning som skulle gå över 20 000. Kan nyckeln läsa kontot prövas också saldot, och 500 lämnas alltid kvar. Taket ändras med
  till exempel `--tak 22000`, om du själv vill.
- **429 (för många anrop), serverfel och nätfel** försöks igen efter 5, 15, 45, 120 och 300 s. Ett ljud som ändå går
  fel hoppas över och syns i loggen. Kör igen så görs bara det som fattas.
- **Bara en del:** `--kategori strid` eller `--id sfx_buy,sfx_hit`.

## 6. Gör om ett ljud som inte låter rätt
```
python elevenlabs_kor.py --om sfx_buy --extra "softer and shorter, less bright"
```
Den gamla filen flyttas till `ut\underkanda\`, och rättelsen (på engelska) läggs sist i prompten. En omgörning kostar
som ljudet självt (sfx_buy: 24 credits).

## 7. Skicka tillbaka
Ljuden ligger i `ut\<kategori>\<id>.mp3` (täckta gamla ljud behåller sin ändelse, till exempel `.wav`).
`ut\status.csv` säger vad som är klart, täckt och saknas. Zippa hela `ut`-mappen och skicka den i tråden:
```
Compress-Archive -Path ".\ut\*" -DestinationPath ".\CJ2-LJUD-UT.zip" -Force
```

## Bra att veta
- Modell: `eleven_text_to_sound_v3` (v2 tas bort 2027-03-01). Format: mp3 44,1 kHz 128 kbps, som fungerar på alla
  abonnemang. De 11 miljöljuden och tre till (Clions tomgång, klockan, låg stabilitet) görs med ElevenLabs loopfunktion.
- **Rättigheter:** på ett betalt abonnemang får ljuden användas i spelet. På gratisnivån krävs attribution och
  icke-kommersiell användning, så kontrollera att kontot är betalt innan du kör.
- Prompterna är på engelska, eftersom modellen följer engelska bäst. Ändra en prompt i `skript/ljudlista.py`
  (i projektets `cj2/ljud`), inte i `ljud.json`, som är genererad.
- Spelet hittar ljuden på id:t i filnamnet (designens 8.7 och 8.8: `sfx_<id>`, `amb_<id>`). Saknas ett ljud loggas
  det, men inget stannar.

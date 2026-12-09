# Spelgrafikens palett (grafikriktningen 2026-12-08 eftermiddag, johannes: "All grafik i spelet ska se ut exakt så här").
# FORLAGA är tagen ur johannes tre referensark i isometrisk stil (REF-iso-mark.png, REF-iso-byggnader.png,
# REF-iso-rekvisita.png, utan etiketter och rutnät): alla motivens pixlar klustrade i Lab med k-means (k = 48, frö 1,
# 30 varv), varje kluster som sin medianfärg. Den svartaste (#0C090B) är struken: konturen är aldrig ren svart.
# FAST är färger som återkommande motiv måste ha och som arken saknar: Carl-Johans ljusbruna hår och skägg
# (johannes 2026-12-08), hans koksgrå tröja och blåa jeans, och Clions röda lack.
# Därefter epokernas färger (1847 sepia, digitalt cyan på svart, Drömmaberg lila).
# Rarityfärgerna (designens 8.8) är inte spelgrafik och får bara användas i rarityeffekter.
FORLAGA = """#272030 #24231F #37211D #1C264E #5E2C37 #553424 #403C55 #314620 #443F3E #2B4A8F #774526 #91343A
#694C61 #715140 #625C63 #874E49 #416C20 #6A6688 #9D5E2D #796F66 #3E78D3 #D24E49 #A27256 #7E8248 #917D85 #C27932
#F15E2C #6A9B24 #F372AA #A99891 #8E9DBE #4FAFF7 #E6983C #E19C6D #C7B5A5 #99C92D #E2BB90 #F8B665 #FBC048 #62D7FD
#B8CFFD #FDE33E #FEE26C #F2E0C7 #FBE3AF #F1F0E8 #EAF0FE""".split()
KONTUR = '#37211D'       # 1 px kontur, mörkbrun (johannes: mörkbrun eller mörklila, aldrig ren svart)
KONTUR_LILA = '#272030'  # den mörklila: konturen i skugga, mörka material och kastskuggan
FAST = ['#70532F', '#8A6C49', '#B78D49', '#BDA96F',   # Carl-Johans hår och skägg: skugga, bas, ljus, glans
        '#3E3631', '#4E453F',                         # hans koksgrå stickade tröja
        '#2C3D50', '#455369', '#566F95',              # jeansen
        '#82382A', '#9F3F2F', '#B25642']              # Clion: skugga, lack, ljus
EPOKER = ['#704214', '#D9B48A', '#F3E2C7', '#00BCD4', '#0B0B12', '#6E3B7A', '#A86CC1', '#FFFFFF']
PALETT = FORLAGA + [c for c in FAST if c not in FORLAGA]
PALETT += [c for c in EPOKER if c not in PALETT]
RARITY = ['#9E9E9E', '#4CAF50', '#2196F3', '#9C27B0', '#FF9800', '#F44336', '#00BCD4', '#FFC107', '#000000']  # sist: paradoxical (svart <-> vitt)
BAKGRUND = '#FF00FF'
assert len(set(PALETT)) == len(PALETT) and BAKGRUND not in PALETT and KONTUR in PALETT and KONTUR_LILA in PALETT

def rgb(h): return int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)

def narmast(h):
    """Närmaste palettfärg (vägt RGB-avstånd, som ögat: grönt väger mest)."""
    r, g, b = rgb(h)
    return min(PALETT, key=lambda p: 2 * (rgb(p)[0] - r) ** 2 + 4 * (rgb(p)[1] - g) ** 2 + 3 * (rgb(p)[2] - b) ** 2)

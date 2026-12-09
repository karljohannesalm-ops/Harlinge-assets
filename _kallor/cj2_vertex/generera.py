import os
import pandas as pd
from google import genai
from google.genai import types

client = genai.Client(
    vertexai=True,
    project="project-ada03684-6de2-4430-89c",
    location="global"
)

INSTRUKTION_1 = "Beskriv spelobjektet kort i 1 mening."
INSTRUKTION_2 = "Skriv en engelsk bildprompt för ett 2D pixel art game icon på vit bakgrund."

os.makedirs("fardiga_assets", exist_ok=True)
df = pd.read_csv("assets.csv")

for index, row in df.iterrows():
    grund_ide = row["prompt"]
    filnamn = f"fardiga_assets/asset_{index:04d}.png"
    if os.path.exists(filnamn):
        continue
    print(f"Skapar {index + 1}/{len(df)}: {grund_ide}...")
    
    # Steg 1: Text-expansion
    svar_1 = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=grund_ide,
        config=types.GenerateContentConfig(system_instruction=INSTRUKTION_1)
    ).text
    
    # Steg 2: Bildprompt
    bild_prompt = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=svar_1,
        config=types.GenerateContentConfig(system_instruction=INSTRUKTION_2)
    ).text
    
    # Steg 3: Skapa bild med Gemini Image
    resultat = client.models.generate_content(
        model="gemini-3.1-flash-lite-image",
        contents=f"Generate an image: {bild_prompt}",
        config=types.GenerateContentConfig(
            response_modalities=["IMAGE"],
            safety_settings=[
                types.SafetySetting(category="HARM_CATEGORY_DANGEROUS_CONTENT", threshold="BLOCK_ONLY_HIGH"),
                types.SafetySetting(category="HARM_CATEGORY_HARASSMENT", threshold="BLOCK_ONLY_HIGH"),
            ]
        )
    )
    
    kandidat = resultat.candidates[0] if resultat.candidates else None
    if kandidat and kandidat.content and kandidat.content.parts:
        for part in kandidat.content.parts:
            if part.inline_data:
                with open(filnamn, "wb") as f:
                    f.write(part.inline_data.data)
                print(f"  -> Sparad: {filnamn}")
    else:
        orsak = kandidat.finish_reason if kandidat else "Okänt"
        print(f"  -> Hoppade över {grund_ide} (Orsak: {orsak})")

print("Klar!")

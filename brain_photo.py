#!/usr/bin/env python3
"""
WHALE HUNTER — the brain, v2: guess a whale's location from its clue PHOTO.
--------------------------------------------------------------------------------
v1 could only read captions, and captions often name no place at all
(Snow's caption was just a holiday joke). v2 looks at the clue photo
itself, using Google's Gemini API (free tier) to identify the spot,
then matches that place against yale_places.json to get coordinates.

How it works, in CS terms:
  - The photo is sent to a vision model as part of an API request.
    The model returns structured JSON (place / confident / why) — the
    "structured output" trick from Eric Yoon's article: asking for a
    fixed shape makes the answer machine-readable instead of prose.
  - The place NAME then goes through the same matcher as v1, so the
    coordinates still come from your own dictionary. The AI names the
    place; your data pins it on the map.
  - If the model names a place that is NOT in yale_places.json, the
    script says so instead of guessing coordinates. Add it to the
    dictionary and the brain gets smarter.

Setup (once):
  1. Get a free key at https://aistudio.google.com (sign in with
     Google -> "Get API key" -> "Create API key").
  2. pip install -r requirements.txt        (adds google-genai)
  3. export GEMINI_API_KEY="your-key"       (never paste the key in chat)

Usage:
  python3 brain_photo.py clue.jpg "optional caption"
  python3 brain_photo.py clue.jpg            (photo only is fine)
"""

import json
import os
import sys
import time
from pathlib import Path

from google import genai
from google.genai import types

from brain import find_matches, load_places

HERE = Path(__file__).parent
MODEL = "gemini-3.5-flash-lite"  # if the API says this model is not found,
# check the current model list at https://aistudio.google.com

MIME_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".heic": "image/heic",
    ".heif": "image/heif",
}

PROMPT = """You are helping with a scavenger hunt at Yale University in New Haven, CT.
The attached photo is a clue: it shows the exact spot on campus where a small
hidden object was left. Read the place from the ARCHITECTURE in the
background — that is the strongest signal. Yale's buildings look very
different from each other, so study the bricks (their color, texture, and
pattern), the stonework, the doors (their wood, shape, and hardware), the
windows, the floors, the walls, and the ceilings, plus furniture, signs,
and any visible landmarks. For example, the Starr Reading Room is
recognizable by its carved wood paneling and old bookshelves, and a
residential college courtyard by its distinctive doors and stonework.
Bass Library and Sterling Memorial Library are in the same building and
are easy to confuse — Bass is the underground library directly below
Sterling. Tell them apart by the room: Bass's reading room has brick
columns, wooden cabinetry and a scanner/printer station, and octagonal
study desks with overhead lights. The Sterling stacks are tall, narrow
aisles of bookshelves with strange-colored brick. If the photo shows
Bass's reading-room features, say Bass Library, not Sterling.
The caption that came with the photo is: "{caption}"
(It may or may not name the place — use it only as a hint, trust the photo.)
What specific Yale place is shown? Name the most specific place you can — a
building, courtyard, room, or quad, not just "Yale". Name the place IN the
photo, the thing the camera is pointing at — NOT where the photographer was
standing. If you cannot tell from the photo, say so."""


def generate_with_retry(client, model, contents, config, tries=4):
    """Call the model, retrying when it says it is busy (503).

    Google's free tier sometimes answers 503 UNAVAILABLE ("high demand,
    try again later"). That is temporary and says nothing about your key
    or your code, so the fix is just to wait a bit and ask again. The
    waits grow — 5s, then 15s, then 30s — so a short spike clears
    quickly and a long one does not hammer the server. Anything that is
    NOT a 503 (a bad key, a bad request) is raised straight away, since
    retrying cannot fix it.
    """
    waits = [5, 15, 30]
    last_error = None
    for attempt in range(tries):
        try:
            return client.models.generate_content(
                model=model, contents=contents, config=config
            )
        except Exception as e:
            last_error = e
            is_busy = getattr(e, "code", None) == 503 or "503" in str(e)
            if not is_busy or attempt == tries - 1:
                raise
            wait = waits[min(attempt, len(waits) - 1)]
            print(f"  Model is busy (503) — waiting {wait}s, try {attempt + 2}/{tries}...")
            time.sleep(wait)
    raise last_error


def identify_place(client, image_path, caption="(no caption given)"):
    """Ask Gemini to name the place in one photo.

    Returns (place_name, confident, why). The model only NAMES the
    place — the caller still matches that name against yale_places.json
    to get coordinates, so the AI never invents a location.
    This is also stage 1 of match_photo.py: name the place first, then
    only compare against that place's reference photos.
    """
    mime = MIME_TYPES.get(image_path.suffix.lower())
    response = generate_with_retry(
        client,
        MODEL,
        [
            PROMPT.format(caption=caption),
            types.Part.from_bytes(data=image_path.read_bytes(), mime_type=mime),
        ],
        types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema={
                "type": "object",
                "properties": {
                    "place": {"type": "string"},
                    "confident": {"type": "boolean"},
                    "why": {"type": "string"},
                },
                "required": ["place", "confident", "why"],
            },
        ),
    )
    result = json.loads(response.text)
    return result.get("place", ""), result.get("confident", False), result.get("why", "")


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 brain_photo.py clue.jpg \"optional caption\"")
        return

    image_path = Path(sys.argv[1])
    caption = sys.argv[2] if len(sys.argv) > 2 else "(no caption given)"

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("No API key found. Set it first:")
        print('  export GEMINI_API_KEY="your-key"')
        print("Get a free key at https://aistudio.google.com")
        return

    if not image_path.exists():
        print(f"Could not find the photo: {image_path}")
        return

    mime = MIME_TYPES.get(image_path.suffix.lower())
    if not mime:
        print(f"Unsupported photo type: {image_path.suffix}")
        print("Use a .jpg, .png, .webp, or .heic photo.")
        return

    client = genai.Client(api_key=api_key)
    place_name, confident, why = identify_place(client, image_path, caption)

    print(f"Model says: {place_name}")
    print(f"Confident: {'yes' if confident else 'NO — treat this as a rough lead'}")
    print(f"Why: {why}")
    print()

    hits = find_matches(place_name, load_places())
    if not hits:
        print("That place is not in yale_places.json, so I have no coordinates for it.")
        print("Tell me the place and I will add it to the dictionary.")
        return

    place, _keyword = hits[0]
    print(f"Guess: {place['name']} ({place['address']})")
    print(f"  coords: {place['lat']}, {place['lng']}")
    print()
    print("Paste this into whales.json as a live entry (fill in name/date):")
    print("{")
    print('  "name": "???", "date": "???", "status": "live",')
    print(f"  \"found_at\": \"{place['name']}, {place['address']}\",")
    print(f"  \"lat\": {place['lat']}, \"lng\": {place['lng']},")
    print(f"  \"guess\": \"{place['name']} (photo guess, model confident: {confident})\"")
    print("}")


if __name__ == "__main__":
    main()

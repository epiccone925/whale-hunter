#!/usr/bin/env python3
"""
WHALE HUNTER — match a clue photo against your reference photos.
--------------------------------------------------------------------------------
This is Eric Yoon's reference-photo idea: instead of asking the AI to NAME
the place in a clue photo (brain_photo.py), you ask it to FIND the clue's
place among photos you already took of known spots. That works even when the
AI cannot name the place — it just has to recognize the same walls, floors,
furniture, and trees it has seen before. The matching prompt puts the
heaviest weight on ARCHITECTURE — brick color and pattern, stonework,
doors, windows — because Yale's buildings are very distinct, and the hidden
object itself is different in every photo, so it is ignored as a signal.

How it works, in CS terms:
  - This is a "nearest neighbor" search: the clue photo is compared against
    every photo in a small database (reference_photos.json), and the closest
    match wins. The vision model does the comparing; your photos are the
    database. As the database grows past ~20 photos, sending them all in
    one request gets slow and expensive — the next upgrade is to pre-filter
    by tags (only compare against photos tagged "courtyard", say) before
    asking the model.
  - The model never sees place names: it only gets numbered images and must
    match them visually. The script then maps the winning number back to a
    place and looks up coordinates in yale_places.json. Keeping the names
    out of the prompt stops the model from matching by guessing the name
    instead of looking at the photo.

Setup (same as brain_photo.py):
  export GEMINI_API_KEY="your-key"       (never paste the key in chat)

Usage:
  python3 match_photo.py clue.jpg
"""

import json
import os
import sys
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
The FIRST image is a clue photo: it shows the exact spot on campus where a
small hidden object was left. The following images are reference photos of
known campus spots, in order, numbered starting at 2. Which reference photo
shows the SAME PLACE as the clue photo? If none of them shows the same place,
say so.

Match on the ARCHITECTURE in the background — that is the strongest signal.
Yale's buildings look very different from each other, so study the bricks
(their color, texture, and pattern), the stonework, the doors (their wood,
shape, and hardware), the windows, the floors, the walls, and the ceilings.
Two photos of the same place can be framed very differently or taken from
different angles — even different aisles of the same library — so do not
expect an identical framing. Look for the shared architectural signature:
the same brick color and design, the same stone, the same door style, the
same carved woodwork. For example, the Starr Reading Room is recognizable
by its carved wood paneling and old bookshelves, and a residential college
courtyard by its distinctive doors and stonework.
Ignore the small hidden object itself — it is a different object in every
photo and tells you nothing about the place. Match the background, not
the object."""


def load_references():
    path = HERE / "reference_photos.json"
    if not path.exists():
        return []
    return json.loads(path.read_text())["photos"]


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 match_photo.py clue.jpg")
        return

    clue_path = Path(sys.argv[1])

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("No API key found. Set it first:")
        print('  export GEMINI_API_KEY="your-key"')
        print("Get a free key at https://aistudio.google.com")
        return

    if not clue_path.exists():
        print(f"Could not find the photo: {clue_path}")
        return

    mime = MIME_TYPES.get(clue_path.suffix.lower())
    if not mime:
        print(f"Unsupported photo type: {clue_path.suffix}")
        print("Use a .jpg, .png, .webp, or .heic photo.")
        return

    refs = load_references()
    # Never let the clue match itself: drop any reference with the same file name.
    refs = [r for r in refs if r["file"] != clue_path.name]
    if not refs:
        print("No reference photos to compare against.")
        print("Add photos to reference_photos/ and list them in reference_photos.json.")
        return

    contents = [PROMPT, types.Part.from_bytes(data=clue_path.read_bytes(), mime_type=mime)]
    for i, ref in enumerate(refs):
        photo_path = HERE / "reference_photos" / ref["file"]
        ref_mime = MIME_TYPES.get(photo_path.suffix.lower(), "image/jpeg")
        contents.append(
            types.Part.from_bytes(data=photo_path.read_bytes(), mime_type=ref_mime)
        )
        print(f"  reference {i + 2}: {ref['file']}")

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=MODEL,
        contents=contents,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema={
                "type": "object",
                "properties": {
                    "match_index": {"type": "integer"},
                    "confident": {"type": "boolean"},
                    "why": {"type": "string"},
                },
                "required": ["match_index", "confident", "why"],
            },
        ),
    )

    result = json.loads(response.text)
    match_index = result.get("match_index", 0)
    confident = result.get("confident", False)
    why = result.get("why", "")

    if match_index == 0:
        print()
        print("No reference photo matched this clue.")
        print(f"Why: {why}")
        print("Try brain_photo.py instead — it asks the model to name the place.")
        return

    ref = refs[match_index - 2]
    print()
    print(f"Best match: {ref['file']}  ({ref['place']})")
    print(f"Confident: {'yes' if confident else 'NO — treat this as a rough lead'}")
    print(f"Why: {why}")
    print()

    hits = find_matches(ref["place"], load_places())
    if not hits:
        print(f"{ref['place']} is not in yale_places.json, so I have no coordinates for it.")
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
    print(f"  \"guess\": \"{place['name']} (matched reference photo {ref['file']})\"")
    print("}")


if __name__ == "__main__":
    main()

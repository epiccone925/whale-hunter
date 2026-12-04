#!/usr/bin/env python3
"""
WHALE HUNTER — match a clue photo against your reference photos.
--------------------------------------------------------------------------------
This is Eric Yoon's reference-photo idea: instead of asking the AI to NAME
the place in a clue photo (brain_photo.py), you ask it to FIND the clue's
place among photos you already took of known spots. That works even when
the AI cannot name the place — it just has to recognize the same walls,
floors, furniture, and trees it has seen before. The matching prompt puts
the heaviest weight on ARCHITECTURE — brick color and pattern, stonework,
doors, windows — because Yale's buildings are very distinct, and the hidden
object itself is different in every photo, so it is ignored as a signal.

How it works, in CS terms — TWO stages, because the set outgrew one call:
  - Stage 1 (narrow down): the brain (brain_photo.py's identify_place)
    names the place in the clue photo from its architecture. That turns
    254 reference photos into a shortlist: only the photos of THAT place
    (at most 12 — Sterling and Beinecke have the most).
  - Stage 2 (confirm visually): the clue is compared against just that
    shortlist, with place names hidden — numbered images only, exactly
    like the old version. The model must match by looking, not by
    guessing a name. If it confirms a photo, you get the place and
    coordinates; if it matches nothing, the brain's guess is still
    reported, flagged as unconfirmed.
  - This is the standard fix when a database gets too big to scan in
    one go: filter first (cheap, rough), then compare carefully (slow,
    precise) inside the small filtered set. A database index works the
    same way — it narrows the search before the real work starts.
  - The weak link is stage 1: if the brain names the WRONG place, stage
    2 only checks the wrong place's photos. That is what --place is for:
    if you have a hunch (or the brain was wrong), skip stage 1 and force
    the shortlist yourself.

Setup (same as brain_photo.py):
  export GEMINI_API_KEY="your-key"       (never paste the key in chat)

Usage:
  python3 match_photo.py clue.jpg
  python3 match_photo.py clue.jpg "optional caption"
  python3 match_photo.py clue.jpg --place "Bass Library"
"""

import json
import os
import sys
from pathlib import Path

from google import genai
from google.genai import types

from brain import find_matches, load_places
from brain_photo import MIME_TYPES, generate_with_retry, identify_place

HERE = Path(__file__).parent
MODEL = "gemini-3.5-flash-lite"  # if the API says this model is not found,
# check the current model list at https://aistudio.google.com

# The visual-match prompt: the model sees numbered images only, no names.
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
Bass Library and Sterling Memorial Library are in the same building and
look similar — Bass's reading room has brick columns, wooden cabinetry
and octagonal study desks, while the Sterling stacks are tall narrow
aisles of bookshelves. Match the specific room, not just the building.
Ignore the small hidden object itself — it is a different object in every
photo and tells you nothing about the place. Match the background, not
the object."""


def load_references():
    path = HERE / "reference_photos.json"
    if not path.exists():
        return []
    return json.loads(path.read_text())["photos"]


def print_guess(place, guess_note):
    """Print the place, its coords, and a paste-ready whales.json entry."""
    print()
    print(f"Guess: {place['name']} ({place['address']})")
    print(f"  coords: {place['lat']}, {place['lng']}")
    print()
    print("Paste this into whales.json as a live entry (fill in name/date):")
    print("{")
    print('  "name": "???", "date": "???", "status": "live",')
    print(f"  \"found_at\": \"{place['name']}, {place['address']}\",")
    print(f"  \"lat\": {place['lat']}, \"lng\": {place['lng']},")
    print(f"  \"guess\": \"{guess_note}\"")
    print("}")


def parse_args(args):
    """Split the command line into (clue photo, caption, --place hint).

    The clue photo is the first word that is not a flag; an optional
    caption is the next plain word; --place takes the next word as the
    place to force. Anything else is treated as more caption.
    """
    place_hint = None
    rest = []
    i = 0
    while i < len(args):
        if args[i] == "--place" and i + 1 < len(args):
            place_hint = args[i + 1]
            i += 2
        else:
            rest.append(args[i])
            i += 1
    clue = rest[0] if rest else None
    caption = rest[1] if len(rest) > 1 else "(no caption given)"
    return clue, caption, place_hint


def main():
    clue, caption, place_hint = parse_args(sys.argv[1:])
    if not clue:
        print('Usage: python3 match_photo.py clue.jpg ["optional caption"] [--place "Place Name"]')
        return

    clue_path = Path(clue)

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

    places = load_places()
    client = genai.Client(api_key=api_key)

    # ---- Stage 1: name the place (or take the user's word for it). ----
    if place_hint:
        hits = find_matches(place_hint, places)
        if not hits:
            print(f'"{place_hint}" is not in yale_places.json, so I have no coordinates for it.')
            return
        place, _keyword = hits[0]
        print(f"Stage 1 skipped — you said the place is {place['name']}.")
    else:
        place_name, brain_confident, why = identify_place(client, clue_path, caption)
        print(f"Stage 1 — the brain names the place: {place_name}")
        print(f"  Confident: {'yes' if brain_confident else 'NO — the photo check below is the real test'}")
        print(f"  Why: {why}")
        hits = find_matches(place_name, places) if place_name else []
        if not hits:
            print()
            print("That place is not in yale_places.json, so I have no coordinates for it.")
            print("Try again with --place and a place from the dictionary,")
            print('e.g.  python3 match_photo.py clue.jpg --place "Bass Library"')
            return
        place, _keyword = hits[0]

    # ---- Shortlist: only this place's reference photos. ----
    refs = load_references()
    # Never let the clue match itself: drop any reference with the same file name.
    refs = [r for r in refs if r["file"] != clue_path.name]

    def canonical(place_name):
        # The index sometimes uses a nickname ("Kline Tower") for the
        # dictionary's full name ("Kline Biology Tower") — resolve it
        # so the comparison below is apples to apples.
        hits = find_matches(place_name, places)
        return hits[0][0]["name"] if hits else place_name

    candidates = [r for r in refs if canonical(r["place"]) == place["name"]]
    print()
    print(f"Shortlist: {len(candidates)} reference photo(s) of {place['name']} (out of {len(refs)} total).")

    if not candidates:
        print(f"There are no reference photos of {place['name']} to check against,")
        print("so this is a brain-only guess — no visual confirmation possible.")
        print_guess(place, f"{place['name']} (photo guess, no reference photos to confirm)")
        return

    # ---- Stage 2: visual match inside the shortlist only. ----
    contents = [PROMPT, types.Part.from_bytes(data=clue_path.read_bytes(), mime_type=mime)]
    for i, ref in enumerate(candidates):
        photo_path = HERE / "reference_photos" / ref["file"]
        ref_mime = MIME_TYPES.get(photo_path.suffix.lower(), "image/jpeg")
        contents.append(
            types.Part.from_bytes(data=photo_path.read_bytes(), mime_type=ref_mime)
        )
        print(f"  reference {i + 2}: {ref['file']}")

    response = generate_with_retry(
        client,
        MODEL,
        contents,
        types.GenerateContentConfig(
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
        print(f"The brain still says {place['name']} — the photos just did not confirm it.")
        print_guess(place, f"{place['name']} (brain guess, not confirmed by photo match)")
        return

    ref = candidates[match_index - 2]
    print()
    print(f"Best match: {ref['file']}  ({ref['place']})")
    print(f"Confident: {'yes' if confident else 'NO — treat this as a rough lead'}")
    print(f"Why: {why}")
    print_guess(place, f"{place['name']} (matched reference photo {ref['file']})")


if __name__ == "__main__":
    main()

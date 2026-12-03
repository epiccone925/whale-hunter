#!/usr/bin/env python3
"""
WHALE HUNTER — the brain, v1: guess a whale's location from its caption.
------------------------------------------------------------------------
This is the simplest version of the brain. It does NOT look at photos —
it just reads the caption and checks whether it names a Yale place it
knows about (from yale_places.json).

How it works, in CS terms:
  - The places file is a small knowledge base: names, nicknames, and
    coordinates. The brain is only as smart as this file, so add to it.
  - Matching is plain string search, but with one important trick:
    short nicknames like "lc" are matched on word boundaries, so the
    word "welcome" (which contains "lc") does NOT count as a match.
    That is the whole lesson of v1: naive matching has false positives.
  - When the caption names no place at all (like Snow's caption), the
    honest answer is "no idea" — that is what the photo-reading upgrade
    (v2) is for.

Usage:
  python3 brain.py "hiding out in Davies today, come find him"
  python3 brain.py            (then paste a caption when asked)
"""

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent


def load_places():
    with open(HERE / "yale_places.json") as f:
        return json.load(f)["places"]


def find_matches(caption, places):
    """Return [(place, keyword)] for every known place named in the caption."""
    text = caption.lower()
    hits = []
    for place in places:
        keywords = [place["name"]] + place.get("nicknames", [])
        for keyword in keywords:
            # \b = word boundary: "lc" matches "LC" but not "welcome".
            if re.search(r"\b" + re.escape(keyword.lower()) + r"\b", text):
                hits.append((place, keyword))
                break  # one hit per place is enough
    return hits


def main():
    if len(sys.argv) > 1:
        caption = " ".join(sys.argv[1:])
    else:
        caption = input("Paste the whale caption: ")

    if not caption.strip():
        print("No caption given.")
        return

    hits = find_matches(caption, load_places())

    if not hits:
        print("No place name found in this caption.")
        print("That happens a lot — Snow's caption had no place in it either.")
        print("Next upgrade: read the clue photo, not just the caption.")
        return

    for place, keyword in hits:
        print(f"Guess: {place['name']} ({place['address']})")
        print(f"  matched on: \"{keyword}\"")
        print(f"  coords: {place['lat']}, {place['lng']}")
        print()
        print("  Paste this into whales.json as a live entry (fill in name/date):")
        print("  {")
        print('    "name": "???", "date": "???", "status": "live",')
        print(f"    \"found_at\": \"{place['name']}, {place['address']}\",")
        print(f"    \"lat\": {place['lat']}, \"lng\": {place['lng']},")
        print(f"    \"guess\": \"{place['name']} (from caption keyword '{keyword}')\"")
        print("  }")
        print()


if __name__ == "__main__":
    main()

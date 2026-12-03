# 🐳 Whale Hunter

A tool that runs on your own computer to help you find Whales of Yale
crochet whales hidden around campus. Inspired by Eric Yoon's
["How I Solved Yale's Scavenger Hunts with Code"](https://medium.com/@yoonicode/how-i-solved-yales-scavenger-hunts-with-code-c16d622440b4)
— same idea, built as a local tool instead of a phone app.

## What it is

- **The map** (`index.html`) — a local page that plots every whale found
  so far on a campus map, plus the live whale and its best-guess location.
  Double-click it to open in your browser. No server, no build step.
- **The watcher** (`watcher.py`) — a Python script that checks
  @whalesofyale for new posts and alerts you (Discord + desktop popup).
- **The data** (`whales.json`) — every whale we know about, with dates,
  found locations, coordinates, and post links. This is the file the
  watcher updates and the map reads from (eventually — see below).
- **The plan** (`PLAN.md`) — the full architecture, phases, stack,
  honest hard parts, and what CS you'll learn from each piece.

## Quickstart

### See the map

Just open `index.html` in any browser. (It loads Leaflet and map tiles
from the internet, so you need to be online.)

### Run the watcher

```bash
pip install -r requirements.txt
export IG_USERNAME="your_throwaway_username"
export IG_PASSWORD="your_throwaway_password"
export DISCORD_WEBHOOK_URL="https://discord.com/api/webhooks/..."   # optional
python3 watcher.py
```

To check automatically every 5 minutes, schedule it with cron (Mac) or
Task Scheduler (Windows). Example cron line:

```
*/5 * * * * cd /path/to/whale-hunter && python3 watcher.py >> watcher.log 2>&1
```

### No-login alternative — if the throwaway account is the blocker

`watcher_nologin.py` does the same check with no Instagram login at all.
It uses Apify's Instagram Scraper (`apify/instagram-scraper`), which reads
the public, logged-out version of @whalesofyale. Sign up for Apify with
your normal email, copy an API token from Settings → Integrations, and run:

```bash
export APIFY_TOKEN="your-apify-token"
python3 watcher_nologin.py
```

Keep it at every 30 minutes, with `RESULTS_LIMIT = 1`. The free plan is
$5/month of credit at $2.70 per 1,000 results (~1,851 results), so one
check every 30 minutes is ~1,440/month and fits; every 5 minutes would
blow through it. It appends a new post to `whales.json` as status "live"
with no location guess — the guess is still the next step to build.
Test the same input in the Apify Console first if the script errors.

## ⚠️ Read this before running the watcher

- Instagram has **no official API** for reading another account's posts.
  `instagrapi` is unofficial: it pretends to be the Instagram app. It
  needs a login, can break when Instagram changes things, and can get
  the account rate-limited. **Use a throwaway account, never your main.**
- **Never put passwords or API keys in code.** Use environment variables
  (or a `.env` file that you never commit). Never paste keys in chat.
- Don't run the watcher more often than every ~5 minutes.

## Where things stand

- [x] Phase 3 (v1): local map page with 10 real whales plotted
- [x] Phase 1 (skeleton): watcher script — needs your throwaway IG login to run
- [x] Phase 1 (no-login variant): `watcher_nologin.py` — same check via Apify, no IG login; needs an Apify token instead
- [ ] Phase 2: archive — pull all past posts, extract locations with Gemini
- [ ] Wire the map to load `whales.json` directly (run `python3 -m http.server`
      in this folder, then open http://localhost:8000 — a good first lesson
      in how local servers and CORS work)
- [ ] Phase 4: reference-photo database (walk campus, photograph floors/walls,
      tag them, match clue photos)
- [ ] Phase 5: Veritas-style change detection for theveritassearch.com

## The live whale right now

**Snow (#296)**, posted Dec 1, 2026 at 6:52 PM, was FOUND outside
Rosenkranz Hall on the evening of Dec 1. My Cross Campus guess was wrong —
a good reminder that location guesses are hard, and exactly why the
reference-photo database (Phase 4) matters.

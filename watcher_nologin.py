"""
Whale Hunter — watcher_nologin.py (Phase 1, no-Instagram-login variant)
=======================================================================

WHAT THIS DOES
  Same job as watcher.py — check @whalesofyale for a new post and append
  it to whales.json — but WITHOUT any Instagram login, throwaway account,
  or throwaway email.

  It uses Apify's Instagram Scraper actor (apify/instagram-scraper),
  which reads the logged-out, public version of Instagram. You sign up
  for Apify with your *existing* email (no new inbox needed) and give
  the script an Apify API token instead of an Instagram password.

WHY THIS EXISTS
  watcher.py needs an Instagram login, and the throwaway-account setup
  is the part that got stuck (making a throwaway email). This variant
  removes that blocker entirely. Trade-off: it costs Apify credit
  instead of being free, and it is slower to start (each run spins up
  in the cloud). See "COST" below.

HOW TO RUN IT
  1. Sign up at apify.com (free plan, no card) with your normal email.
  2. In Apify Console, go to Settings -> Integrations -> API tokens
     and copy your token. NEVER paste it in chat or put it in code.
  3. Install the one extra dependency (requests is already in
     requirements.txt):
         pip install -r requirements.txt
  4. Run it once, with resultsLimit=1 (the default in this file):
         export APIFY_TOKEN="paste-your-token-here"
         python3 watcher_nologin.py
     The first run should print "No new post" (Snow #296 is already
     in whales.json) — that is the success signal.
  5. To check automatically, schedule it every 30 minutes with cron
     (Mac) or Task Scheduler (Windows). Do NOT run it every 5 minutes
     — see COST.

COST (free plan, checked 2026-12-02)
  - Apify free plan: $5 of platform credit per month, does not roll over.
  - apify/instagram-scraper: $2.70 per 1,000 results on the free plan,
    so $5 buys about 1,850 results/month.
  - This script asks for resultsLimit=1, so one check = ~1 result.
    Every 30 minutes = 48 checks/day = ~1,440 results/month — inside
    the free credit, with a little headroom. Every 15 minutes would
    be ~2,880/month and would run out. Every 5 minutes would be far
    over. Keep it at 30 minutes.
  - If a run ever returns more than 1 result, the script prints how
    many it got, so you can see the burn.

WHAT IT CANNOT DO
  - No private accounts, stories, or DMs — @whalesofyale is public,
    so that is fine here.
  - It does NOT guess the whale's location. A new post is appended
    with status "live", the caption, the post URL and the timestamp,
    and the location guess is left blank for you (or Muse) to fill in
    — exactly the "brain" step that comes next in the project.
  - Apify can be slow (a run can take 30-60 seconds to start). That
    is fine at a 30-minute cadence, but this is not the fastest
    possible alerter. Turning on post notifications for @whalesofyale
    in the Instagram app is still the fastest alert — and Muse's own
    watch already pings you when a whale drops.

SECRETS
  The Apify token goes in an environment variable, never in this file,
  never in chat. Same rule as the Instagram password in watcher.py.
"""

import json
import os
import sys
from datetime import datetime, timezone

import requests

TARGET_PROFILE_URL = "https://www.instagram.com/whalesofyale/"
TARGET_ACCOUNT = "whalesofyale"
DATA_FILE = os.path.join(os.path.dirname(__file__), "whales.json")
APIFY_TOKEN = os.environ.get("APIFY_TOKEN", "")
DISCORD_WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL", "")

# Keep at 1 for polling: one check = ~1 Apify result, ~1,440/month
# at every 30 minutes, inside the $5 free credit (~1,850 results).
# Use a larger limit only for a one-off backfill, never for polling.
RESULTS_LIMIT = 1

# Apify API: run the actor synchronously and return its dataset items.
# Actor id "apify/instagram-scraper" becomes "apify~instagram-scraper"
# in the URL. Input field names follow the actor's documented input:
# directUrls (profile URL), resultsType ("posts"), resultsLimit.
APIFY_RUN_URL = (
    "https://api.apify.com/v2/acts/apify~instagram-scraper"
    "/run-sync-get-dataset-items"
)


def load_known_whales():
    with open(DATA_FILE) as f:
        data = json.load(f)
    seen = {w["post_url"] for w in data["whales"] if w.get("post_url")}
    # Also match on shortCode, in case the URL form differs.
    seen_codes = set()
    for w in data["whales"]:
        url = w.get("post_url") or ""
        if "/p/" in url:
            seen_codes.add(url.rstrip("/").split("/p/")[-1])
    return data, seen, seen_codes


def save_whales(data):
    with open(DATA_FILE, "w") as f:
        json.dump(data, f, indent=2)


def send_discord(message):
    if not DISCORD_WEBHOOK_URL:
        return
    try:
        requests.post(DISCORD_WEBHOOK_URL, json={"content": message}, timeout=10)
    except Exception as exc:  # noqa: BLE001 - alerting must never crash the run
        print(f"Discord alert failed (non-fatal): {exc}", file=sys.stderr)


def fetch_latest_posts():
    """One Apify run, newest post(s) from @whalesofyale. Returns a list."""
    resp = requests.post(
        APIFY_RUN_URL,
        params={"token": APIFY_TOKEN},
        json={
            "directUrls": [TARGET_PROFILE_URL],
            "resultsType": "posts",
            "resultsLimit": RESULTS_LIMIT,
        },
        timeout=180,
    )
    resp.raise_for_status()
    items = resp.json()
    if not isinstance(items, list):
        raise ValueError(f"Unexpected Apify response (not a list): {items!r:.200}")
    return items


def main():
    if not APIFY_TOKEN:
        print("Set APIFY_TOKEN first (see the top of this file).")
        print("Get it in Apify Console -> Settings -> Integrations -> API tokens.")
        return

    try:
        items = fetch_latest_posts()
    except Exception as exc:  # noqa: BLE001 - show the real error, then stop
        print(f"Apify run failed: {exc}")
        print("Check your token, and try the same input in the Apify Console")
        print("first (apify/instagram-scraper, resultsType=posts, resultsLimit=1).")
        return

    print(f"Apify returned {len(items)} post(s) (~{len(items)} result(s) of credit).")
    if not items:
        print("No posts returned. Check the actor input in the Apify Console.")
        return

    data, seen_urls, seen_codes = load_known_whales()
    new_found = 0
    for item in items:
        url = item.get("url") or ""
        code = item.get("shortCode") or ""
        if url in seen_urls or code in seen_codes:
            continue
        whale = {
            "name": None,  # fill in from the caption / post when you review it
            "number": None,
            "date": (item.get("timestamp") or "")[:10],
            "caption": item.get("caption") or "",
            "status": "live",
            "found_at": None,
            "guess": None,
            "guess_confidence": None,
            "lat": None,
            "lng": None,
            "post_url": url,
            "timestamp": item.get("timestamp"),
        }
        data["whales"].insert(0, whale)
        new_found += 1
        print(f"NEW WHALE POST: {url}")
        print(f"  caption: {whale['caption'][:200]}")
        print("  -> appended to whales.json as status=live; add the name and")
        print("     location guess next (that is the 'brain' step).")
        send_discord(
            f"🐳 New @whalesofyale post: {url}\n"
            f"Caption: {whale['caption'][:200]}"
        )

    if new_found:
        data["updated"] = datetime.now(timezone.utc).date().isoformat()
        save_whales(data)
    else:
        print("No new post — latest is already in whales.json.")


if __name__ == "__main__":
    main()

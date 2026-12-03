"""
Whale Hunter — watcher.py (Phase 1: the alerter)
==================================================

WHAT THIS DOES
  1. Logs into Instagram as a THROWAWAY account and fetches the latest
     posts from @whalesofyale.
  2. Compares the newest post against whales.json (the file that holds
     every whale we know about).
  3. If there's a new post, it prints the details, appends the whale to
     whales.json, and tries to alert you (Discord webhook + a desktop
     notification on Mac).

HOW TO RUN IT
  1. Install the libraries:   pip install -r requirements.txt
  2. Create a THROWAWAY Instagram account (NOT your main one — see
     "THE HONEST HARD PART" below). Turn OFF two-factor auth on it
     if you can; instagrapi struggles with 2FA challenges.
  3. Set environment variables (never put passwords in this file):
         export IG_USERNAME="your_throwaway_username"
         export IG_PASSWORD="your_throwaway_password"
         export DISCORD_WEBHOOK_URL="https://discord.com/api/webhooks/..."  (optional)
     On Mac, you can put these in a file called .env and load them with
     `pip install python-dotenv`, or just export them in your terminal.
  4. Run it:   python3 watcher.py
  5. To check automatically, schedule it with cron (Mac) or Task
     Scheduler (Windows) every 5 minutes. Example cron line
     (runs every 5 minutes, logs to watcher.log):
         */5 * * * * cd /path/to/whale-hunter && python3 watcher.py >> watcher.log 2>&1

THE HONEST HARD PART
  Instagram has NO official API for reading another account's posts.
  This script uses `instagrapi`, an unofficial library that pretends
  to be the Instagram app. That means:
    - It needs a real login, and Instagram may ask it to prove it's
      human (a "challenge"). If that happens, log into the throwaway
      account in the real Instagram app once to clear it.
    - It can break when Instagram changes something. If it starts
      failing, the fix is usually `pip install --upgrade instagrapi`.
    - Don't hammer it. Checking every 5 minutes is fine; every 30
      seconds will get the account rate-limited or locked.
  The most robust detection is still the low-tech one Eric Yoon used
  on the day he caught whale #210: turn on post notifications for
  @whalesofyale in the Instagram app and let your phone buzz. This
  script is the automation layer on top of that.

WHAT YOU'LL LEARN FROM THIS FILE
  - How a script talks to a website: HTTP requests, JSON, APIs.
  - How to keep secrets out of code: environment variables.
  - How to store state in a file (whales.json) so the script
    remembers what it already saw, even between runs.
  - How to send a webhook (a plain HTTP POST that makes Discord
    show a message).
"""

import json
import os
import subprocess
import sys
from datetime import datetime, timezone

# --- configuration (from environment variables, never hardcoded) ------
IG_USERNAME = os.environ.get("IG_USERNAME")
IG_PASSWORD = os.environ.get("IG_PASSWORD")
DISCORD_WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL", "")
TARGET_ACCOUNT = "whalesofyale"          # the account we are watching
DATA_FILE = os.path.join(os.path.dirname(__file__), "whales.json")

# --- tiny helpers ----------------------------------------------------
def load_known_whales():
    """Read whales.json and return (data, set of post URLs we already know)."""
    with open(DATA_FILE) as f:
        data = json.load(f)
    seen = {w["post_url"] for w in data["whales"] if w.get("post_url")}
    return data, seen


def save_whales(data):
    """Write the updated whale list back to whales.json."""
    with open(DATA_FILE, "w") as f:
        json.dump(data, f, indent=2)


def send_discord(message):
    """Post a message to a Discord channel via webhook. No-op if unset."""
    if not DISCORD_WEBHOOK_URL:
        return
    import requests
    requests.post(DISCORD_WEBHOOK_URL, json={"content": message}, timeout=10)


def desktop_notify(title, message):
    """Best-effort desktop popup on Mac (osascript). Silently skips elsewhere."""
    if sys.platform == "darwin":
        script = f'display notification "{message}" with title "{title}"'
        subprocess.run(["osascript", "-e", script], capture_output=True)
    # Windows alternative: `pip install plyer` then plyer.notification.notify(...)


# --- the actual watching ----------------------------------------------
def main():
    if not IG_USERNAME or not IG_PASSWORD:
        print("Set IG_USERNAME and IG_PASSWORD first (see the top of this file).")
        return

    # instagrapi is imported here (not at the top) so the script still
    # shows its help text even before you install it.
    from instagrapi import Client

    cl = Client()
    cl.login(IG_USERNAME, IG_PASSWORD)   # <-- this is the fragile step

    # Look up the account and grab its most recent posts.
    user_id = cl.user_id_from_username(TARGET_ACCOUNT)
    medias = cl.user_medias(user_id, amount=5)

    data, seen_urls = load_known_whales()
    new_found = 0

    for m in medias:
        # Each media has a shortcode; the post URL is built from it.
        url = f"https://www.instagram.com/p/{m.code}/"
        if url in seen_urls:
            continue  # already in whales.json — skip it

        # A NEW POST. We don't know where the whale is yet (that's the
        # Brain's job, Phase 2) — so record what we do know and alert.
        whale = {
            "name": None,  # unknown until we read the caption/photo
            "number": None,
            "date": datetime.fromtimestamp(m.taken_at.timestamp(), tz=timezone.utc).strftime("%Y-%m-%d"),
            "status": "unfound",
            "found_at": None,
            "guess": None,
            "lat": None,
            "lng": None,
            "post_url": url,
            "caption": (m.caption_text or "")[:500],
        }
        data["whales"].insert(0, whale)  # newest first
        new_found += 1

        msg = f"🐳 NEW WHALE POSTED! {url}\n{(m.caption_text or '')[:200]}"
        print(msg)
        send_discord(msg)
        desktop_notify("New whale posted!", url)

    if new_found:
        data["updated"] = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        save_whales(data)
        print(f"Added {new_found} new whale(s) to whales.json.")
    else:
        print("No new posts.")


if __name__ == "__main__":
    main()

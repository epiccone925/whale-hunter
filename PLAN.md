# Whale Hunter — Project Plan

Working title. Eric Yoon called his version the "Whales of Yale: Intelligence Map."

## The goal

An app that (1) knows the instant @whalesofyale posts a new whale, (2) figures out
where on campus the photo was taken, and (3) tells you fast enough to get there
before someone else does. Whales are usually found within minutes to hours, with
~7,000 undergrads watching.

## How Eric Yoon did it (Nov 2025, Yale Computer Society blog)

- Downloaded every past post + caption with Python `instagrapi`.
- Captions hide the location in colloquial Yale names ("Davies" = Davies Auditorium,
  "WLH" = William L. Harkness Hall, "LC" = Linsly-Chittenden Hall). He used the
  Gemini API with Structured Outputs to pull out the place name and normalize it
  to the official building name, returning two fields: place name (string) and
  confident (boolean).
- Google Maps Places API (New) turned each place name into lat/lng, with a hint
  that the point of interest is in the New Haven area.
- Vibe-coded a Mapbox website plotting them: the Intelligence Map.
- Result: no discernible pattern between weekday/time of day and whale location.
- Next idea: a reference-photo database. He spent days walking campus photographing
  floors, walls, trees, and furniture (not the pretty architecture). A second
  pipeline extracted GPS from each photo's EXIF data and had Gemini tag each image
  with pre-defined tags. He plotted those reference photos on the map with tag
  filters, so a clue photo of a brick floor could be matched against known
  brick-floor spots.
- The catch: an Instagram new-post notification plus a BuzzKill (Android) rule
  set off an alarm. The clue showed a linoleum floor and concrete wall; the tags
  matched; he sprinted to Davies and found whale #210 on a bench.
- Veritas Search capsules: a vibe-coded bash script scraped theveritassearch.com,
  parsed out the JS file paths, downloaded all JS assets, and sent a Discord
  message whenever the site changed, using `diff` to include only the changed
  lines. A cronjob ran it every 15 minutes. One unusual diff had individual
  letters spelling "STOECKEL" in their own tags — Stoeckel Hall, capsule under
  the emergency staircase. Prize: a meal with Mark Cuban.

## The four parts of your app

1. **Watcher** — detect a new post within seconds/minutes.
2. **Brain** — turn the clue photo + caption into a location guess.
3. **Map** — show past whales (and later, reference photos) on a campus map.
4. **Alerter** — push the guess to your phone instantly.

## Recommended stack

- Watcher: Python + `instagrapi` (unofficial Instagram library) or a third-party
  Instagram API (e.g. via RapidAPI). There is NO official API for reading
  another account's posts — this is the hardest part of the project.
- Brain v1: a vision LLM (Gemini or GPT) that looks at the clue photo + caption
  and reasons about the location. Brain v2: Eric's reference-photo database.
- Map: Leaflet + OpenStreetMap (free, no billing surprises) or Mapbox like Eric.
- App: a tool that runs on your own computer — no phone app, no App Store, no
  hosting. A local map page (a single HTML file with Leaflet) you open in your
  browser, plus a Python watcher script that runs on your machine. If you later
  want it on your phone, the same page can be hosted free on Vercel or GitHub
  Pages.
- Data: Supabase (free Postgres) or a plain JSON/CSV file to start.
- Alerts: Discord webhook (free, instant — what Eric used for Veritas).
- Scheduler: your computer's built-in scheduler (cron on Mac, Task Scheduler on Windows) — or just run the watcher whenever you're at your desk.

## Phases

- **Phase 0 (tonight):** GitHub repo, README, API keys (Gemini, Discord webhook).
  Learn: git, keeping secrets in `.env` files.
- **Phase 1: the alerter.** A script that detects a new @whalesofyale post and
  messages you. Highest-value piece — without speed, the map doesn't matter.
  Learn: HTTP, JSON, APIs, cron.
- **Phase 2: the archive.** Download all past posts, extract locations with
  Gemini structured outputs, geocode them, store in a database. Learn:
  databases, structured LLM outputs, geocoding.
- **Phase 3: the local map page.** A single HTML file with Leaflet that plots past whales + the live guess, reading from whales.json. No server, no deployment — double-click to open. Learn: HTML/JS, maps, JSON.
- **Phase 4 (power move): the reference-photo database.** Walk campus,
  photograph floors/walls/furniture, pull GPS from EXIF, tag with Gemini,
  filterable map. Learn: image metadata, search/filter UX.
- **Phase 5 (optional): Veritas-style change detection** for
  theveritassearch.com — scrape, diff, Discord alert on change.

## Honest hard parts

- **Instagram access is the hardest part.** `instagrapi` pretends to be the
  Instagram app: it needs a login, breaks when Instagram changes things, and
  can get the account rate-limited or banned. Use a throwaway account, never
  your main one. Third-party scraper APIs cost money and can disappear. The
  most robust detection is notification-based (post notifications + an
  automation app), which is what Eric actually used on the day he caught #210.
- **Location guesses are probabilistic.** A photo of a floor is ambiguous —
  that's why Eric built the reference-photo database. Expect wrong guesses;
  the app's job is to narrow it to a few likely spots, fast.
- **Speed matters more than polish.** A plain text alert in 30 seconds beats
  a beautiful map in 10 minutes.
- **Secrets:** API keys go in a `.env` file, never in committed code.
  Never paste keys in chat.

## CS concepts you'll actually learn

APIs and HTTP; JSON; authentication; scheduling/cron; databases; geocoding;
LLM structured outputs; frontend + maps; deployment; git.

## First tasks

- [ ] Create a GitHub repo (the project lives on your computer; the repo is its home + backup)
- [ ] Get a Gemini API key (free tier) and a Discord webhook for alerts
- [ ] Phase 1: script that fetches the latest @whalesofyale post and prints it
- [ ] Phase 1: detect "new post" + send a Discord message

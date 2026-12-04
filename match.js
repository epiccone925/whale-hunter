// api/match.js — Whale Hunter photo matcher as a serverless function.
//
// POST /api/match with JSON { image, caption? } where image is a data URL
// (data:image/jpeg;base64,...) or raw base64. Returns the best-guess place.
//
// Two stages, the same as match_photo.py on the Mac:
//   1. Gemini names the place in the photo from its architecture.
//   2. The photo is compared against only that place's reference photos,
//      fetched from the public GitHub repo, with names hidden from the
//      model. If the photos confirm a match, you get the place and its
//      coordinates; if not, the brain's guess is still reported, flagged
//      as unconfirmed.
//
// The Gemini key lives in the GEMINI_API_KEY environment variable —
// never in this file, never in the web page. Set it in the hosting
// dashboard (Vercel: Project Settings -> Environment Variables).
//
// Deploy: this file lives in the same repo as the site. On Vercel it
// becomes https://<project>.vercel.app/api/match. The site (on GitHub
// Pages) calls that URL, so this function answers CORS preflights.

const REPO = "epiccone925/whale-hunter";
const BRANCH = "main";
const MODEL = "gemini-3.5-flash-lite";
const GEMINI_URL = `https://generativelanguage.googleapis.com/v1beta/models/${MODEL}:generateContent`;
const MAX_IMAGE_B64 = 1500000; // ~1.1 MB of image data (the page downsizes first)
const MAX_PHOTOS_PER_CALL = 12;

// The JSONs are fetched from the public repo and cached briefly, so a
// warm function does not re-download them on every call.
let cache = { at: 0, refs: null, places: null };
const CACHE_TTL_MS = 10 * 60 * 1000;

const BRAIN_PROMPT = `You are helping with a scavenger hunt at Yale University in New Haven, CT.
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
standing. If you cannot tell from the photo, say so.`;

const VISUAL_PROMPT = `You are helping with a scavenger hunt at Yale University in New Haven, CT.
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
the object.`;

function send(res, status, obj) {
  res.status(status).json(obj);
}

function escapeRegExp(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

// Same matcher as brain.py: a place matches when the text contains its
// name (or one of its nicknames) as a whole word.
function matchPlace(text, places) {
  const lower = (text || "").toLowerCase();
  const hits = [];
  for (const p of places) {
    const names = [p.name, ...(p.nicknames || [])];
    for (const n of names) {
      if (new RegExp(`\\b${escapeRegExp(n.toLowerCase())}\\b`).test(lower)) {
        hits.push(p);
        break;
      }
    }
  }
  return hits;
}

async function fetchJson(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`Could not load ${url} (${res.status})`);
  return res.json();
}

async function loadData() {
  const now = Date.now();
  if (cache.refs && now - cache.at < CACHE_TTL_MS) return cache;
  const base = `https://raw.githubusercontent.com/${REPO}/${BRANCH}`;
  const [refs, places] = await Promise.all([
    fetchJson(`${base}/reference_photos.json`).then((d) => d.photos),
    fetchJson(`${base}/yale_places.json`).then((d) => d.places),
  ]);
  cache = { at: now, refs, places };
  return cache;
}

// Call Gemini, retrying briefly on 503/429 ("busy") responses. The waits
// stay short on purpose — a serverless function has a time limit, so a
// long spike is reported as "try again" instead of timing out.
async function callGemini(apiKey, parts, schema) {
  const waits = [1000, 3000];
  let lastErr = null;
  for (let attempt = 0; attempt < 3; attempt++) {
    const res = await fetch(GEMINI_URL, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "x-goog-api-key": apiKey,
      },
      body: JSON.stringify({
        contents: [{ parts }],
        generationConfig: {
          responseMimeType: "application/json",
          responseSchema: schema,
        },
      }),
    });
    if (res.ok) {
      const data = await res.json();
      const text = data?.candidates?.[0]?.content?.parts?.[0]?.text;
      if (!text) throw new Error("Gemini returned no text");
      return JSON.parse(text);
    }
    const errBody = await res.json().catch(() => ({}));
    lastErr = new Error(
      `Gemini ${res.status}: ${errBody?.error?.message || res.statusText}`
    );
    if ((res.status === 503 || res.status === 429) && attempt < 2) {
      await new Promise((r) => setTimeout(r, waits[attempt]));
      continue;
    }
    throw lastErr;
  }
  throw lastErr;
}

function parseImage(input) {
  if (!input || typeof input !== "string") return null;
  const m = input.match(/^data:(image\/[a-z]+);base64,(.+)$/);
  const mime = m ? m[1] : "image/jpeg";
  const b64 = m ? m[2] : input;
  if (!["image/jpeg", "image/png", "image/webp"].includes(mime)) return null;
  if (b64.length > MAX_IMAGE_B64) return null;
  return { mime, b64 };
}

module.exports = async (req, res) => {
  // CORS: the site lives on GitHub Pages, so any origin may call this.
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Access-Control-Allow-Methods", "POST, OPTIONS");
  res.setHeader("Access-Control-Allow-Headers", "Content-Type");
  if (req.method === "OPTIONS") return res.status(204).end();
  if (req.method === "GET") {
    return send(res, 200, {
      ok: false,
      error: "POST a JSON body { image, caption? } to match a photo.",
    });
  }
  if (req.method !== "POST") {
    return send(res, 405, { ok: false, error: "Use POST." });
  }

  const apiKey = process.env.GEMINI_API_KEY;
  if (!apiKey) {
    return send(res, 500, {
      ok: false,
      error: "The matcher is not configured (no API key on the server).",
    });
  }

  const image = parseImage(req.body && req.body.image);
  if (!image) {
    return send(res, 400, {
      ok: false,
      error: "Send an image as a JPEG/PNG/WebP data URL, under ~1 MB.",
    });
  }
  const caption = (req.body && req.body.caption) || "(no caption given)";

  let data;
  try {
    data = await loadData();
  } catch (e) {
    return send(res, 502, { ok: false, error: `Could not load the map data: ${e.message}` });
  }
  const { refs, places } = data;

  // ---- Stage 1: name the place. ----
  let stage1;
  try {
    stage1 = await callGemini(
      apiKey,
      [
        { text: BRAIN_PROMPT.replace("{caption}", caption) },
        { inlineData: { mimeType: image.mime, data: image.b64 } },
      ],
      {
        type: "object",
        properties: {
          place: { type: "string" },
          confident: { type: "boolean" },
          why: { type: "string" },
        },
        required: ["place", "confident", "why"],
      }
    );
  } catch (e) {
    return send(res, 502, { ok: false, error: `The model could not be reached: ${e.message}` });
  }

  const hits = matchPlace(stage1.place, places);
  if (!hits.length) {
    return send(res, 200, {
      ok: true,
      stage: "unknown",
      place: stage1.place || null,
      confident: stage1.confident,
      why: stage1.why,
      message: "The model named a place that is not in the map's dictionary.",
    });
  }
  const place = hits[0];

  // ---- Shortlist: only this place's reference photos. ----
  const canonical = (name) => {
    const h = matchPlace(name, places);
    return h.length ? h[0].name : name;
  };
  const candidates = refs
    .filter((r) => canonical(r.place) === place.name)
    .slice(0, MAX_PHOTOS_PER_CALL);

  if (!candidates.length) {
    return send(res, 200, {
      ok: true,
      stage: "brain-only",
      place: place.name,
      address: place.address,
      lat: place.lat,
      lng: place.lng,
      confident: stage1.confident,
      why: stage1.why,
      message: "No reference photos of this place to confirm against — brain-only guess.",
    });
  }

  // ---- Stage 2: visual match inside the shortlist only. ----
  const parts = [
    { text: VISUAL_PROMPT },
    { inlineData: { mimeType: image.mime, data: image.b64 } },
  ];
  for (const ref of candidates) {
    try {
      const photoRes = await fetch(
        `https://raw.githubusercontent.com/${REPO}/${BRANCH}/reference_photos/${ref.file}`
      );
      if (!photoRes.ok) continue;
      const buf = Buffer.from(await photoRes.arrayBuffer());
      parts.push({
        inlineData: { mimeType: "image/jpeg", data: buf.toString("base64") },
      });
    } catch (e) {
      continue; // one missing photo must not break the whole call
    }
  }
  // parts[0] is the prompt, parts[1] is the clue — need at least one ref after them.
  if (parts.length < 3) {
    return send(res, 200, {
      ok: true,
      stage: "brain-only",
      place: place.name,
      address: place.address,
      lat: place.lat,
      lng: place.lng,
      confident: stage1.confident,
      why: stage1.why,
      message: "The reference photos could not be loaded — brain-only guess.",
    });
  }

  let stage2;
  try {
    stage2 = await callGemini(apiKey, parts, {
      type: "object",
      properties: {
        match_index: { type: "integer" },
        confident: { type: "boolean" },
        why: { type: "string" },
      },
      required: ["match_index", "confident", "why"],
    });
  } catch (e) {
    return send(res, 502, { ok: false, error: `The model could not be reached: ${e.message}` });
  }

  if (!stage2.match_index) {
    return send(res, 200, {
      ok: true,
      stage: "unconfirmed",
      place: place.name,
      address: place.address,
      lat: place.lat,
      lng: place.lng,
      confident: stage2.confident,
      why: stage2.why,
      message: "The brain named this place but the photos did not confirm it.",
    });
  }

  const ref = candidates[stage2.match_index - 2];
  return send(res, 200, {
    ok: true,
    stage: "matched",
    place: place.name,
    address: place.address,
    lat: place.lat,
    lng: place.lng,
    confident: stage2.confident,
    why: stage2.why,
    match_file: ref ? ref.file : null,
  });
};

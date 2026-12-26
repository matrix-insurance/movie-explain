"""Research + script writing with the Gemini API (free tier friendly). Same Gemini wrapper as our other
channels; only the prompts differ (movie/show breakdown instead of finance explainer)."""
import json
import re
import time

import requests

from . import config

BASE = "https://generativelanguage.googleapis.com/v1beta"
_MODELS = None


def _headers():
    return {"x-goog-api-key": config.env("GEMINI_API_KEY"), "Content-Type": "application/json"}


def _candidate_models():
    global _MODELS
    if _MODELS:
        return _MODELS
    forced = config.env("GEMINI_MODEL", required=False)
    r = requests.get(f"{BASE}/models", headers=_headers(), params={"pageSize": 200}, timeout=60)
    r.raise_for_status()
    scored = []
    bad = ("lite", "image", "tts", "live", "audio", "embedding", "computer", "robotics", "native", "learnlm", "nano")
    for m in r.json().get("models", []):
        name = m["name"].split("/")[-1]
        if "generateContent" not in m.get("supportedGenerationMethods", []):
            continue
        mm = re.match(r"gemini-(\d+(?:\.\d+)?)-(pro|flash)", name)
        if not mm or any(b in name for b in bad):
            continue
        version = float(mm.group(1))
        stable = 0 if ("preview" in name or "exp" in name) else 1
        tier = 1 if mm.group(2) == "pro" else 0
        scored.append(((version, tier, stable), name))
    scored.sort(reverse=True)
    names = [n for _, n in scored]
    _MODELS = ([forced] if forced else []) + [n for n in names if n != forced]
    if not _MODELS:
        raise SystemExit("No Gemini text model available for this key")
    print("Gemini models (in order):", _MODELS[:6])
    return _MODELS


def generate(prompt, search=False, json_mode=False, temperature=0.8, quick=False):
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": temperature, "maxOutputTokens": 32768},
    }
    if search:
        body["tools"] = [{"google_search": {}}]
    if json_mode:
        body["generationConfig"]["responseMimeType"] = "application/json"
    last = None
    models = _candidate_models()[:2] if quick else _candidate_models()
    for model in models:
        for attempt in range(1 if quick else 3):
            try:
                r = requests.post(f"{BASE}/models/{model}:generateContent", headers=_headers(), json=body,
                                  timeout=480)
            except requests.RequestException as e:
                last = f"{model}: network/timeout {e}"
                print("  [gemini]", last[:200])
                time.sleep(10)
                continue
            if r.status_code == 200:
                data = r.json()
                cands = data.get("candidates") or []
                if not cands:
                    last = f"{model}: empty response {data}"
                    break
                parts = cands[0].get("content", {}).get("parts", [])
                text = "".join(p.get("text", "") for p in parts).strip()
                if not text:
                    last = f"{model}: no text ({cands[0].get('finishReason')})"
                    break
                sources = []
                for ch in cands[0].get("groundingMetadata", {}).get("groundingChunks", []) or []:
                    web = ch.get("web") or {}
                    if web.get("title"):
                        sources.append(web["title"])
                print(f"  [gemini] {model} ok ({len(text)} chars)")
                return text, sorted(set(sources))
            last = f"{model}: HTTP {r.status_code} {r.text[:1500]}"
            if "limit: 0" in r.text or "free_tier" in r.text.lower() and r.status_code == 429:
                break
            if r.status_code in (429, 500, 503) and attempt < 2:
                time.sleep(30 * (attempt + 1))
                continue
            break
        print("  [gemini] fallback:", last)
    raise RuntimeError(f"All Gemini models failed. Last error: {last}")


def _json(text):
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    start = text.find("{")
    end = text.rfind("}")
    return json.loads(text[start:end + 1])


SCRIPT_PROMPT = """You write faceless YouTube "movie/show breakdown" scripts for "Drama & Cinema Junction", an
English-language entertainment channel (narrator voice + the title's OWN official poster/backdrop stills and
cast photos + on-screen stat cards, NO clips from the film/show itself, and NO unrelated generic stock imagery
of any kind - every image on screen must be real official art FROM THIS EXACT TITLE). Audience: people deciding
what to watch next, worldwide.
Energy: hyped, knowing film-fan voice, like a friend who already watched it and is hyping you up, never a dry
encyclopedia reading. Tone must stay SPOILER-LIGHT: tease the premise and the first act only, never reveal the
ending, twist or who lives/dies - the goal is "why everyone's talking about this", not a full recap.

TITLE: "{title}" ({media_type}, released {release_date})
TMDB FACTS (the ONLY source of plot/cast/crew facts - never invent a plot detail not implied here):
{facts}

STYLE (use all of these):
1. COLD OPEN HOOK: first line drops the viewer into the premise or the buzz ("Everyone on your timeline is
   talking about this right now, and here's why.") Second person, no greeting, no channel name.
2. THE PREMISE: 2-3 sentences, spoiler-light setup only (what the official synopsis already says), in your own
   words - never copy the synopsis wording.
3. WHY IT'S TRENDING: the real-world reason (cast, franchise, surprise, award buzz, streaming debut) - only facts
   given above.
4. CAST AND CREW spotlight: 2-3 names with one line each on why they matter here.
5. THE VERDICT: critics/audience reception in plain words using the rating given (never invent a specific review
   quote), honest about what kind of viewer will love it.
6. RHYTHM: short punchy fragments mixed with longer sentences. Contractions. Talk to "you". Rhetorical questions
   as section transitions.
7. ENDING: a direct recommendation (watch it / skip it / watch it for X reason), a comments question, like/subscribe,
   one-line tease of the next title. No spoiler disclaimer needed since none are given.
Never reveal: the ending, a plot twist, who dies, or any event beyond the first act / official trailer-level info.
Never use: "in today's video", "buckle up", "let's dive in", "delve", "landscape", "navigate", "game-changer",
"in conclusion", em dashes. Never invent a quote, award, box-office number or review line not in TMDB FACTS.

LENGTH: {min_words}-{max_words} words of narration across 6-8 sections (section 1 = hook + premise tease,
about 90-140 words).

VISUALS: for every section give an ordered list of visual beats, roughly one beat per 12 narration words, in the
order the narration mentions them. Beat types (ONLY these three - never anything else, never generic stock):
  {{"type":"poster","pick":"poster"|"backdrop"|"cast","caption":"optional 2-5 word on-screen label or empty"}}
    - pick="poster": the title's own official poster art.
    - pick="backdrop": an official scene/key-art still from this title.
    - pick="cast" (use during the CAST AND CREW section): a real cast member's official photo; set caption to
      that actor's name, e.g. "Tom Rhys Harries".
  {{"type":"stat","big":"short figure like 8.1/10 or 92% or #1","label":"plain-English meaning, max 9 words","source":"TMDB"}}
  {{"type":"title","text":"short on-screen heading, max 5 words"}}
Mostly "poster" beats (pick=backdrop/poster) for anything about the plot or buzz; "cast" beats during the cast
spotlight section; a stat beat for the rating. Start most body sections with a title beat. Never invent a visual
that isn't poster/backdrop/cast art of this exact title - no unrelated filler of any kind.

Return ONLY JSON:
{{
 "title": "YouTube title, max 70 chars, curiosity + the real title name, true to the content",
 "thumbnail_big": "a SHORT giant figure for the thumbnail's big numeral, e.g. the rating like '8.4', or '#1', or 'NEW' - true to TMDB FACTS, never invented",
 "thumbnail_text": "2-4 punchy words, ALL CAPS",
 "description": "2-3 sentence YouTube description summary (no hashtags, no links, no spoilers)",
 "tags": ["8-15 search tags"],
 "comment_question": "question for viewers (e.g. are you watching this one?)",
 "sources": ["TMDB"],
 "sections": [ {{"heading": "short chapter name", "narration": "...", "visuals": [ ... ]}} ]
}}"""


REVIEW_PROMPT = """You are a strict editor for an entertainment YouTube channel.
Compare the SCRIPT JSON to the TMDB FACTS.
Fix in place:
- Any plot detail, quote, award or number NOT supported by TMDB FACTS: remove or soften it.
- Any spoiler beyond the first act, the ending, or who lives/dies: remove it, replace with a tease instead.
- Weak hook: section 1 must open with a concrete hyped line about why people are talking about this, then the
  spoiler-light premise.
- Flat delivery: rewrite lecture-like sentences into spoken hype: rhetorical questions, punchy fragments.
- Generic AI phrasing ("delve", "landscape", "navigate", "game-changer", "in today's video", "buckle up"),
  em dashes: rewrite.
- Total narration must be {min_words}-{max_words} words (currently {words}). Expand with specific, true detail
  from TMDB FACTS or trim filler to hit the range.
- Keep the same JSON structure and visual beat rules (poster [pick=poster|backdrop|cast] / stat / title only -
  never stock or any other generic imagery).
Return ONLY the corrected JSON.

TMDB FACTS:
{facts}

SCRIPT JSON:
{script}"""


def word_count(script):
    return sum(len(s["narration"].split()) for s in script["sections"])


def _facts_brief(details, certification):
    d = details
    genres = ", ".join(g["name"] for g in d.get("genres", []))
    cast = d.get("credits", {}).get("cast", [])[:6]
    cast_lines = "\n".join(f"- {c['name']} as {c.get('character', '')}" for c in cast)
    crew = d.get("credits", {}).get("crew", [])
    directors = ", ".join(sorted({c["name"] for c in crew if c.get("job") == "Director"})) or "N/A"
    release = d.get("release_date") or d.get("first_air_date") or "unknown"
    runtime = d.get("runtime") or (d.get("episode_run_time") or [None])[0]
    keywords = ", ".join(k["name"] for k in d.get("keywords", {}).get("keywords", d.get("keywords", {}).get(
        "results", []))[:8])
    return f"""Title: {d.get('title') or d.get('name')}
Release date: {release}
Certification: {certification or 'N/A'}
Genres: {genres}
Director(s): {directors}
Runtime: {runtime} min (movie) or per-episode (series)
Rating: {d.get('vote_average', 0):.1f}/10 from {d.get('vote_count', 0)} TMDB votes
Popularity rank signal (TMDB popularity score): {d.get('popularity', 0):.0f}
Official synopsis: {d.get('overview', '')}
Top billed cast:
{cast_lines}
Keywords/themes: {keywords}
Number of seasons (if series): {d.get('number_of_seasons', 'N/A')}"""


def make_script(title, media_type, release_date, facts):
    print("Writing script for:", title)
    raw, _ = generate(SCRIPT_PROMPT.format(title=title, media_type=media_type, release_date=release_date,
                                           facts=facts, min_words=config.MIN_WORDS, max_words=config.MAX_WORDS),
                      json_mode=True, temperature=0.9)
    try:
        script = _json(raw)
    except Exception:
        print("  script JSON invalid, retrying once")
        raw, _ = generate(SCRIPT_PROMPT.format(title=title, media_type=media_type, release_date=release_date,
                                               facts=facts, min_words=config.MIN_WORDS, max_words=config.MAX_WORDS),
                          json_mode=True, temperature=0.8)
        script = _json(raw)
    for i in range(2):
        words = word_count(script)
        print(f"Review pass {i + 1} (words={words})")
        raw, _ = generate(REVIEW_PROMPT.format(facts=facts, script=json.dumps(script), words=words,
                                               min_words=config.MIN_WORDS, max_words=config.MAX_WORDS),
                          json_mode=True, temperature=0.5)
        try:
            fixed = _json(raw)
            if len(fixed.get("sections", [])) >= len(script["sections"]) - 1 and word_count(fixed) > words * 0.7:
                script = fixed
            else:
                print("  review output looked truncated; keeping previous version")
        except Exception as e:
            print("  review output not valid JSON; keeping previous version:", str(e)[:120])
        if config.MIN_WORDS * 0.9 <= word_count(script) <= config.MAX_WORDS * 1.1:
            break
    script["topic"] = title
    script["research"] = facts
    script["grounding_sources"] = []
    _sanitize(script)
    try:
        from . import package
        package.package(script)
    except Exception as e:
        print("  packaging step skipped:", e)
    print("Final words:", word_count(script), "sections:", len(script["sections"]))
    return script


def _sanitize(script):
    for s in script["sections"]:
        s["narration"] = s["narration"].replace("—", ", ").replace("–", "-").strip()
        clean = []
        for v in s.get("visuals", []):
            t = v.get("type")
            if t == "stock":
                # legacy/model slip - generic stock is never allowed; replace with the title's own art
                clean.append({"type": "poster", "pick": "backdrop", "caption": ""})
            elif t in ("poster", "stat", "title", "stamp"):
                if t == "poster" and v.get("pick") not in ("poster", "backdrop", "cast"):
                    v["pick"] = "backdrop"
                clean.append(v)
        if not clean:
            clean = [{"type": "poster", "pick": "backdrop", "caption": ""}]
        s["visuals"] = clean
    script["title"] = script["title"][:100]


def diagnose():
    models = _candidate_models()
    print("MODELS:", models)
    for m in models:
        body = {"contents": [{"role": "user", "parts": [{"text": "Reply with the word OK."}]}]}
        try:
            r = requests.post(f"{BASE}/models/{m}:generateContent", headers=_headers(), json=body, timeout=200)
            print(f"--- {m} HTTP {r.status_code}\n{r.text[:1800]}")
        except Exception as e:
            print(f"--- {m} EXC {e}")

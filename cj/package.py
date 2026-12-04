"""yt-script / yt-package / yt-seo rules from github.com/Jakeschincariol/youtube-agent-skill (MIT), automated.
- hooks: 8 candidates written against the 21 formulas, scored with hookscore.py, best one opens the video
- titles: 10 candidates linted with title.py against the thumbnail words, best one wins
- SEO: first two description lines carry the 3 search queries the video should win
"""
import importlib.util
import json

from . import config
from .script import _json, generate

VENDOR = config.ROOT / "vendor" / "yas"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, VENDOR / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


hookscore = _load("hookscore")
title_lint = _load("title")
FORMULAS = json.loads((VENDOR / "hooks.json").read_text())


def package(script):
    """Titles (10, linted), SEO description head. (Hooks are already baked into section 1 by script.py's
    own prompt, so we only run the title/SEO pass here.)"""
    narration = " ".join(s["narration"] for s in script["sections"])[:5000]
    thumb_words = script.get("thumbnail_text", "")
    prompt = f"""You package YouTube videos for an entertainment channel that does spoiler-light movie/show
breakdowns ("why everyone's watching this").
VIDEO SUBJECT: {script['topic']}
OPENING LINE: {script['sections'][0]['narration'][:400]}
THUMBNAIL WORDS (title must NOT repeat these words): {thumb_words}
SCRIPT (excerpt): {narration}

1. The 3 exact search queries (what a viewer would type into YouTube) this video should win, built around the
   real title name.
2. 10 titles. Rules: under 60 characters, the real title name in the first 4 words, at most 2 ALL-CAPS words,
   no vague hype words (amazing, insane, secret, ultimate, best...), must not reuse the thumbnail words, must
   contain the main words of the top search query, no spoilers, true to the content.
3. The first 2 lines of the description: say what the video gives them, name the title, no spoilers.
4. 10-15 tags: the title name, cast names, genre, "review", "breakdown", "explained", "should you watch".
Return ONLY JSON: {{"queries": ["", "", ""], "titles": ["..."], "description_head": "line 1\\nline 2", "tags": ["..."]}}"""
    raw, _ = generate(prompt, json_mode=True, temperature=0.8)
    p = _json(raw)
    scored = [title_lint.check(t, thumb_words) for t in p.get("titles", []) if t.strip()]
    q = " ".join(p.get("queries", [])).lower()
    for s in scored:
        s["score"] += 2 * sum(1 for w in title_lint.words(s["title"]) if w in q and w not in title_lint.STOP)
    scored.sort(key=lambda s: -s["score"])
    for s in scored[:3]:
        print(f"  title {s['score']:3d} {s['title']}  issues={[k for k, _ in s['issues']]}")
    if scored:
        script["title"] = scored[0]["title"]
        script["title_candidates"] = [{"title": s["title"], "score": s["score"]} for s in scored[:5]]
    if p.get("description_head"):
        script["description"] = p["description_head"].strip() + "\n\n" + script.get("description", "")
    if p.get("tags"):
        script["tags"] = p["tags"][:15]
    script["search_queries"] = p.get("queries", [])
    return script

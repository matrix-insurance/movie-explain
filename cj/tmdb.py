"""TMDB (The Movie Database) client: trending discovery + official poster/backdrop stills.
We NEVER fetch or download the movie/show itself, nor its trailer video - only metadata (title, overview,
cast, rating, release date) and still images (poster/backdrop) that TMDB serves for editorial/press use.
This is how entertainment-news sites and review channels legally illustrate a title without using its footage."""
import hashlib
from pathlib import Path

import requests

from . import config

API = "https://api.themoviedb.org/3"
IMG = "https://image.tmdb.org/t/p"


def _key():
    return config.env("TMDB_API_KEY").strip()


def _get(path, **params):
    """Accepts either TMDB key type: the short v3 'API Key' (query param) or the long v4
    'API Read Access Token' (JWT-looking, used as a Bearer header) - whichever the secret holds."""
    key = _key()
    headers = {}
    if key.count(".") == 2 and len(key) > 100:  # looks like a v4 JWT read-access token
        headers["Authorization"] = f"Bearer {key}"
    else:
        params["api_key"] = key
    r = requests.get(f"{API}{path}", params=params, headers=headers, timeout=40)
    if r.status_code == 401:
        raise SystemExit(
            "TMDB rejected the API key (401 Unauthorized). Check the TMDB_API_KEY secret: it must be the "
            "'API Key (v3 auth)' or the 'API Read Access Token (v4 auth)' from themoviedb.org > Settings > API, "
            "copied with no extra spaces/quotes.")
    r.raise_for_status()
    return r.json()


def trending(media_type="all", window="week"):
    """media_type: 'all' | 'movie' | 'tv'. Returns TMDB's own trending list (no footage, metadata only)."""
    return _get(f"/trending/{media_type}/{window}").get("results", [])


def details(media_type, tmdb_id):
    """movie|tv details with credits, keywords and content ratings appended in one call."""
    append = "credits,keywords,content_ratings,release_dates" if media_type == "movie" else \
             "credits,keywords,content_ratings"
    return _get(f"/{media_type}/{tmdb_id}", append_to_response=append)


def certification(media_type, d):
    if media_type == "movie":
        for c in d.get("release_dates", {}).get("results", []):
            if c["iso_3166_1"] == "US":
                for r in c["release_dates"]:
                    if r.get("certification"):
                        return r["certification"]
    else:
        for c in d.get("content_ratings", {}).get("results", []):
            if c["iso_3166_1"] == "US" and c.get("rating"):
                return c["rating"]
    return ""


def images(media_type, tmdb_id):
    """All poster + backdrop still paths (official marketing images), English/no-language textless preferred."""
    data = _get(f"/{media_type}/{tmdb_id}/images", include_image_language="en,null")
    posters = [p["file_path"] for p in data.get("posters", [])]
    backdrops = [b["file_path"] for b in data.get("backdrops", [])]
    return posters, backdrops


def cast_images(details, limit=8):
    """Top-billed cast's official TMDB profile photos (real actor headshots from THIS title's credits) -
    used so cast-spotlight beats show a real person from the cast, never an unrelated stock photo."""
    cast = details.get("credits", {}).get("cast", [])[:limit]
    return [c["profile_path"] for c in cast if c.get("profile_path")]


class Poster:
    """Downloads TMDB still images (posters/backdrops) with de-duplication across one video."""

    def __init__(self, cache: Path):
        self.cache = cache
        self.cache.mkdir(parents=True, exist_ok=True)
        self.used = set()

    def get(self, file_path, size="w1280"):
        if not file_path:
            raise RuntimeError("no TMDB image path given")
        name = hashlib.md5(file_path.encode()).hexdigest() + ".jpg"
        p = self.cache / name
        if not p.exists():
            url = f"{IMG}/{size}{file_path}"
            with requests.get(url, stream=True, timeout=60) as r:
                r.raise_for_status()
                with open(p, "wb") as f:
                    for c in r.iter_content(1 << 20):
                        f.write(c)
        self.used.add(file_path)
        return p

    def pick_unused(self, candidates, size="w1280"):
        for fp in candidates:
            if fp not in self.used:
                return self.get(fp, size)
        if candidates:  # ran out of fresh ones, re-use the first rather than crash
            return self.get(candidates[0], size)
        raise RuntimeError("no poster/backdrop candidates available")

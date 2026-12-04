"""Central settings for the Cinema Junction video pipeline."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK = Path(os.environ.get("CJ_WORK", ROOT / "work"))
OUTPUT = ROOT / "output"
TOPICS_CSV = ROOT / "topics.csv"

CHANNEL_NAME = "Drama & Cinema Junction"

# Voice: narrator. Alternatives: en-US-ChristopherNeural, en-US-BrianMultilingualNeural,
# en-US-AvaMultilingualNeural (female), en-GB-RyanNeural (British).
VOICE = os.environ.get("VOICE", "en-US-ChristopherNeural")
VOICE_RATE = os.environ.get("VOICE_RATE", "+8%")

# Script length: ~1,100-1,400 words is about 7-9 minutes of narration.
MIN_WORDS = int(os.environ.get("MIN_WORDS", "1100"))
MAX_WORDS = int(os.environ.get("MAX_WORDS", "1400"))

W, H, FPS = 1920, 1080, 30
SECONDS_PER_BEAT = 5.2

# Brand colors (cinematic: deep charcoal + crimson + gold)
NAVY = "#120a12"     # kept as the "background" color name used by visuals.py
NAVY_2 = "#1d0f1d"
RED = "#c81d4a"
GOLD = "#e8b84b"
WHITE = "#ffffff"
GREY = "#b7a7b0"

FONTS_DIR = Path.home() / ".fonts"
HEAD_FONT_CANDIDATES = [
    FONTS_DIR / "Anton-Regular.ttf",
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
]
BODY_FONT_CANDIDATES = [
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
]


def first_existing(paths):
    for p in paths:
        if Path(p).exists():
            return str(p)
    raise FileNotFoundError(f"No font found in {paths}")


def env(name, required=True):
    val = os.environ.get(name, "").strip()
    if required and not val:
        raise SystemExit(f"Missing secret/env: {name}")
    return val


# How many titles trending.py keeps in rotation per run, and the minimum TMDB vote_count
# before a title is considered "real" trending rather than a fluke with few raters.
TRENDING_TAKE = int(os.environ.get("TRENDING_TAKE", "6"))
MIN_VOTE_COUNT = int(os.environ.get("MIN_VOTE_COUNT", "50"))

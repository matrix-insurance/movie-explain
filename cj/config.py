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

# Visual language: "Swiss Motion Graphics" (International Typographic Style in motion) -
# a modular grid, one neo-grotesque typeface, one signal colour, flush-left giant numerals,
# snap cuts instead of fades. Picked from the Lemo-Opuscar style library as the best fit for a
# text-heavy movie/show "hook - stat - verdict" breakdown channel (card/motion-graphics beats),
# combined with the TMDB poster/backdrop still as the grid's "artifact" half of the spread.
INK = "#111111"        # page/background
PAPER = "#1a1a1a"      # slightly lighter panel surface
SIGNAL = "#E30613"     # the ONE accent colour - never add a second
WHITE = "#F4F3EF"      # ink-on-page text
GREY = "#8a8a86"       # technical-note / caption grey
GRID_LINE = "#2a2a2a"  # faint grid rule

# Back-compat aliases (older module code refers to these names)
NAVY = INK
NAVY_2 = PAPER
RED = SIGNAL
GOLD = SIGNAL

GRID_COLS = 12
MARGIN = 96
GUTTER = 24

FONTS_DIR = Path.home() / ".fonts"
HEAD_FONT_CANDIDATES = [
    FONTS_DIR / "ArchivoBlack-Regular.ttf",
    FONTS_DIR / "Anton-Regular.ttf",
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
]
BODY_FONT_CANDIDATES = [
    FONTS_DIR / "Archivo-Bold.ttf",
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
]
MONO_FONT_CANDIDATES = [
    FONTS_DIR / "Archivo-Medium.ttf",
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

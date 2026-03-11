"""
config.py
Loads environment variables and defines all project-wide constants.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# Base paths
# ---------------------------------------------------------------------------

ROOT_DIR       = Path(__file__).resolve().parents[0]   # project root
ASSETS_DIR     = ROOT_DIR / os.getenv("ASSETS_DIR", "assets")
BACKGROUNDS_DIR = ASSETS_DIR / "backgrounds"
MUSIC_DIR      = ASSETS_DIR / "music"
OUTPUT_DIR     = ROOT_DIR / os.getenv("OUTPUT_DIR", "output")

# ---------------------------------------------------------------------------
# Reddit
# ---------------------------------------------------------------------------

REDDIT_CLIENT_ID     = os.getenv("REDDIT_CLIENT_ID", "")
REDDIT_CLIENT_SECRET = os.getenv("REDDIT_CLIENT_SECRET", "")
REDDIT_USER_AGENT    = os.getenv("REDDIT_USER_AGENT", "meme-video-generator/0.1.0")

DEFAULT_SUBREDDITS = ["memes", "dankmemes", "me_irl"]
DEFAULT_POST_LIMIT = 10        # how many top posts to fetch per subreddit
MEME_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}

# ---------------------------------------------------------------------------
# Video
# ---------------------------------------------------------------------------

VIDEO_W      = 1080
VIDEO_H      = 1920
VIDEO_FPS    = 30
VIDEO_RATIO  = VIDEO_W / VIDEO_H   # 9:16

# Meme overlay — fraction of screen width the meme image will occupy
MEME_SCALE   = 0.85   # 85% of video width

# ---------------------------------------------------------------------------
# Text overlay
# ---------------------------------------------------------------------------

# Semi-transparent black bar behind the text
TEXT_OVERLAY_OPACITY   = 0.55       # 0.0 = fully transparent, 1.0 = fully opaque
TEXT_OVERLAY_COLOR     = (0, 0, 0)  # RGB — black

# Text appearance
TEXT_FONT_SIZE         = 52
TEXT_COLOR             = (255, 255, 255)   # white
TEXT_PADDING           = 40               # px padding inside the bar
TEXT_POSITION          = "bottom"         # "top" or "bottom"
TEXT_MARGIN            = 80              # px from top/bottom edge of canvas

# ---------------------------------------------------------------------------
# Audio
# ---------------------------------------------------------------------------

AUDIO_EXTENSIONS    = {".mp3", ".wav", ".aac", ".m4a", ".ogg"}
DEFAULT_AUDIO_FADEIN  = 0.5    # seconds
DEFAULT_AUDIO_FADEOUT = 1.5    # seconds

# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

OUTPUT_FORMAT  = "mp4"
OUTPUT_CODEC   = "libx264"
OUTPUT_AUDIO_CODEC = "aac"

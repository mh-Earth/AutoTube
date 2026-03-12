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

# ---------------------------------------------------------------------------
# Split layout
# ---------------------------------------------------------------------------

GAMEPLAY_DIR           = ASSETS_DIR / "gameplay"  # folder for bottom-panel videos

SPLIT_PAD_OUTER        = 20   # px from canvas edge (all sides)
SPLIT_PAD_INNER        = 20   # px gap between top and bottom panels

# Derived panel dimensions (computed here for easy import)
SPLIT_PANEL_W          = VIDEO_W - 2 * SPLIT_PAD_OUTER          # 1040
SPLIT_PANEL_H          = (VIDEO_H - 2 * SPLIT_PAD_OUTER - SPLIT_PAD_INNER) // 2  # 930
SPLIT_TOP_X            = SPLIT_PAD_OUTER                         # 20
SPLIT_TOP_Y            = SPLIT_PAD_OUTER                         # 20
SPLIT_BOT_X            = SPLIT_PAD_OUTER                         # 20
SPLIT_BOT_Y            = SPLIT_PAD_OUTER + SPLIT_PANEL_H + SPLIT_PAD_INNER  # 970

SLIDE_DURATION         = 5.0   # seconds each meme is shown in slideshow
SLIDE_TRANSITION       = 0.3   # seconds cross-fade between slides (0 = hard cut)
SPLIT_RENDER_FPS       = 24    # lower FPS for split-mode renders (faster export)

# ---------------------------------------------------------------------------
# Text overlay
# ---------------------------------------------------------------------------

# Semi-transparent overlay covering the full canvas
TEXT_OVERLAY_OPACITY   = 0.0           # 0.0 = fully transparent, 1.0 = fully opaque
TEXT_OVERLAY_COLOR     = (0, 0, 0)     # RGB — overlay color (black)
TEXT_DEFAULT           = "igobymemes"  # default text if none provided

# Text appearance
TEXT_FONT_SIZE         = 52
TEXT_COLOR             = (255, 255, 255)      # white
TEXT_POSITION          = "left"           # "top" or "bottom"
TEXT_PADDING           = 00               # px padding around text
TEXT_MARGIN            = 20               # px from canvas edge

# Font path — None = auto-detect system font
# Example: TEXT_FONT_PATH = "C:/Windows/Fonts/arialbd.ttf"
TEXT_FONT_PATH: str | None = None

# Overlay background mode
# "full"  = semi-transparent layer over entire canvas (original behaviour)
# "strip" = only a narrow band behind the text (good for split layout)
TEXT_OVERLAY_MODE      = "full"

# Text shadow
TEXT_SHADOW_ENABLED    = True
TEXT_SHADOW_COLOR      = (255, 0, 0)        # RGB shadow color (red)
TEXT_SHADOW_OFFSET     = (5, 5)           # (x, y) offset in pixels
TEXT_SHADOW_BLUR       = 3              # blur radius for shadow (0 = hard shadow)

# Text blur (blurs the text itself, not the shadow)
TEXT_BLUR_RADIUS       = 1               # 0 = no blur, >0 = blur strength

# Text stroke / outline
TEXT_STROKE_WIDTH      = 0               # px — 0 to disable
TEXT_STROKE_COLOR      = (255, 0, 0)       # RGB stroke color

# ---------------------------------------------------------------------------
# Meme overlay
# ---------------------------------------------------------------------------

MEME_SCALE             = 0.85    # fraction of canvas width

# Brightness: 1.0 = original, <1.0 = darker, >1.0 = brighter
MEME_BRIGHTNESS        = 0.8

# Border around the meme image
MEME_BORDER_WIDTH      = 5              # px — 0 to disable
MEME_BORDER_COLOR      = (255, 255, 255)  # RGB border color
MEME_BORDER_RADIUS     = 0              # px corner rounding (0 = sharp corners)

# ---------------------------------------------------------------------------
# Audio
# ---------------------------------------------------------------------------

AUDIO_EXTENSIONS      = {".mp3", ".wav", ".aac", ".m4a", ".ogg"}
DEFAULT_AUDIO_VOLUME  = 1.0    # 1.0 = original, 0.5 = half, 1.5 = louder
DEFAULT_AUDIO_FADEIN  = 1.0    # seconds — 0 to disable
DEFAULT_AUDIO_FADEOUT = 0.5    # seconds — 0 to disable

# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

OUTPUT_FORMAT      = "mp4"
OUTPUT_CODEC       = "libx264"
OUTPUT_AUDIO_CODEC = "aac"

# x264 encoding preset — controls the speed/quality trade-off.
# ultrafast : fastest render,  larger file,  fine for social media
# fast      : good balance     (recommended for most use cases)
# medium    : ffmpeg default   slow but smaller file
# slow      : high quality,    very slow
OUTPUT_PRESET  = "fast"

# Number of CPU threads for ffmpeg encoding (0 = auto-detect all cores)
OUTPUT_THREADS = 0
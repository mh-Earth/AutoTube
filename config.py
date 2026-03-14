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
TEXT_OVERLAY_OPACITY   = 0.55        # 0.0 = fully transparent, 1.0 = fully opaque
TEXT_OVERLAY_COLOR     = (0, 0, 0)   # RGB — overlay color (black)
TEXT_DEFAULT           = "Follow for more! 😂🔥"

# Text appearance
TEXT_FONT_SIZE         = 52
TEXT_COLOR             = (255, 255, 255)  # white
TEXT_POSITION          = "bottom"         # "top" or "bottom"
TEXT_PADDING           = 40               # px padding around text
TEXT_MARGIN            = 80               # px from canvas edge

# Font path — None = auto-detect system font
# Example: TEXT_FONT_PATH = "C:/Windows/Fonts/arialbd.ttf"
TEXT_FONT_PATH: str | None = None

# Overlay background mode
# "full"  = semi-transparent layer over entire canvas (original behaviour)
# "strip" = only a narrow band behind the text (good for split layout)
TEXT_OVERLAY_MODE      = "full"

# Text shadow
TEXT_SHADOW_ENABLED    = True
TEXT_SHADOW_COLOR      = (0, 0, 0)        # RGB shadow color
TEXT_SHADOW_OFFSET     = (4, 4)           # (x, y) offset in pixels
TEXT_SHADOW_BLUR       = 6               # blur radius for shadow (0 = hard shadow)

# Text blur (blurs the text itself, not the shadow)
TEXT_BLUR_RADIUS       = 0               # 0 = no blur, >0 = blur strength

# Text stroke / outline
TEXT_STROKE_WIDTH      = 2               # px — 0 to disable
TEXT_STROKE_COLOR      = (0, 0, 0)       # RGB stroke color

# ---------------------------------------------------------------------------
# Meme overlay
# ---------------------------------------------------------------------------

MEME_SCALE             = 0.85    # fraction of canvas width

# Brightness: 1.0 = original, <1.0 = darker, >1.0 = brighter
MEME_BRIGHTNESS        = 1.0

# Border around the meme image
MEME_BORDER_WIDTH      = 0              # px — 0 to disable
MEME_BORDER_COLOR      = (255, 255, 255)  # RGB border color
MEME_BORDER_RADIUS     = 0              # px corner rounding (0 = sharp corners)

# ---------------------------------------------------------------------------
# Dual (side-by-side) layout
# ---------------------------------------------------------------------------

DUAL_DIR              = ASSETS_DIR / "dual"              # base folder
DUAL_FOCUS_DIR        = DUAL_DIR / "focus"               # drop focus videos here
DUAL_DISTRACTION_DIR  = DUAL_DIR / "distraction"         # drop distraction videos here
DUAL_BG_DIR           = DUAL_DIR / "backgrounds"         # background images/videos for the canvas

# Padding / spacing
DUAL_PAD_X           = 30    # px from left/right canvas edge
DUAL_GAP             = 20    # px gap between the two panels

# Square panels — width drives height
DUAL_PANEL_W         = (VIDEO_W - 2 * DUAL_PAD_X - DUAL_GAP) // 2   # 500px
DUAL_PANEL_H         = 700                                            # px — adjust freely

# Horizontal positions
DUAL_LEFT_X          = DUAL_PAD_X                                     # 30
DUAL_RIGHT_X         = DUAL_PAD_X + DUAL_PANEL_W + DUAL_GAP           # 550

# Vertical centering
DUAL_PANEL_Y         = (VIDEO_H - DUAL_PANEL_H) // 2                  # 710

# Gradient seam — sits between the two panels
DUAL_GRADIENT_W      = 60                                              # px width of seam overlay
DUAL_GRADIENT_X      = DUAL_LEFT_X + DUAL_PANEL_W + DUAL_GAP // 2 - DUAL_GRADIENT_W // 2  # centred in gap
DUAL_GRADIENT_ALPHA  = 180    # peak opacity (0-255) of seam shadow

DUAL_RENDER_FPS      = 24

# ---------------------------------------------------------------------------
# Audio
# ---------------------------------------------------------------------------

AUDIO_EXTENSIONS      = {".mp3", ".wav", ".aac", ".m4a", ".ogg"}
DEFAULT_AUDIO_VOLUME  = 1.0    # 1.0 = original, 0.5 = half, 1.5 = louder
DEFAULT_AUDIO_FADEIN  = 1.0    # seconds — 0 to disable
DEFAULT_AUDIO_FADEOUT = 2.0    # seconds — 0 to disable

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

# ---------------------------------------------------------------------------
# Story layout  (layout="story")
# ---------------------------------------------------------------------------

STORY_DIR              = ASSETS_DIR / "story"
STORY_BG_DIR           = STORY_DIR / "backgrounds"   # background videos for story mode
                                                       # falls back to assets/backgrounds/

# Kokoro TTS model cache dir
STORY_TTS_CACHE_DIR    = ROOT_DIR / ".kokoro_cache"

# Kokoro default voice — see tts.py:KOKORO_VOICES for full list
STORY_DEFAULT_VOICE    = "af_bella"
STORY_DEFAULT_SPEED    = 1.0

# Subtitle appearance
STORY_SUBTITLE_FONT_SIZE   = 62
STORY_SUBTITLE_TEXT_COLOR  = (255, 255, 255)     # white
STORY_SUBTITLE_BG_COLOR    = (0, 0, 0)           # black strip background
STORY_SUBTITLE_BG_OPACITY  = 0.72               # strip opacity
STORY_SUBTITLE_PADDING     = 32                  # px inside strip
STORY_SUBTITLE_MARGIN      = 70                  # px from canvas bottom edge
STORY_SUBTITLE_STROKE_W    = 2                   # px outline (0 = none)
STORY_SUBTITLE_STROKE_COLOR= (0, 0, 0)
STORY_SUBTITLE_SHADOW      = True
STORY_SUBTITLE_SHADOW_COLOR= (0, 0, 0)
STORY_SUBTITLE_SHADOW_OFF  = (3, 3)
STORY_SUBTITLE_SHADOW_BLUR = 5

STORY_RENDER_FPS       = 24

# ---------------------------------------------------------------------------
# Story sticker defaults  (all overridable via CLI or create_sticker())
# ---------------------------------------------------------------------------
STICKER_DEFAULT_BG_COLOR     = (255, 60, 80)    # vivid red
STICKER_DEFAULT_TEXT_COLOR   = (255, 255, 255)  # white
STICKER_DEFAULT_FONT_SIZE    = 52               # px
STICKER_DEFAULT_ROTATION     = -6               # degrees
STICKER_DEFAULT_OPACITY      = 1.0              # 0.0 = invisible, 1.0 = fully opaque
STICKER_DEFAULT_POSITION     = "top-left"       # "top-left", "top-right", "bottom-left", "bottom-right"
STICKER_DEFAULT_MARGIN       = 50
STICKER_DEFAULT_BORDER_RADIUS= 20
STICKER_DEFAULT_SHADOW       = True

# Subtitle position: "center" (vertically centred) or "bottom"
STORY_SUBTITLE_POSITION     = "center"

# Highlight box colour and opacity for the active word
STORY_SUBTITLE_HIGHLIGHT        = (255, 220, 0)    # bright yellow
STORY_SUBTITLE_BOX_OPACITY      = 0.85             # 0.0 = invisible, 1.0 = solid
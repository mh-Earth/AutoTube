"""
text_overlay.py  —  Pillow + MoviePy v2
Renders a semi-transparent black bar with centered text on top,
positioned at the top or bottom of the canvas.

Layer order in final video:
  [1] background video
  [2] black semi-transparent bar  ← this module
  [3] text                        ← this module (rendered over the bar)
  [4] meme image
"""

import textwrap
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from moviepy import ImageClip

from config import (
    VIDEO_W,
    VIDEO_H,
    TEXT_OVERLAY_OPACITY,
    TEXT_OVERLAY_COLOR,
    TEXT_FONT_SIZE,
    TEXT_COLOR,
    TEXT_PADDING,
    TEXT_POSITION,
    TEXT_MARGIN,
)
from utils import get_logger

log = get_logger(__name__)


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class TextOverlayError(Exception):
    """Base exception for text overlay errors."""

class InvalidTextError(TextOverlayError):
    """Text is empty or not a string."""

class InvalidOpacityError(TextOverlayError):
    """Opacity value is out of the 0.0–1.0 range."""


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _load_font(font_size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """
    Try to load a clean system font. Falls back to Pillow's default
    bitmap font if no TTF is available.
    """
    candidates = [
        # Linux
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        # macOS
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/Arial Bold.ttf",
        # Windows
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/arial.ttf",
    ]
    for path in candidates:
        try:
            return ImageFont.truetype(path, font_size)
        except (IOError, OSError):
            continue

    log.warning("No TTF font found — using Pillow default bitmap font.")
    return ImageFont.load_default()


def _wrap_text(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    """
    Word-wrap *text* so each line fits within *max_width* pixels.
    Returns a list of line strings.
    """
    words = text.split()
    lines: list[str] = []
    current = ""

    # Use a temporary draw to measure text widths
    dummy = ImageDraw.Draw(Image.new("RGBA", (1, 1)))

    for word in words:
        test = (current + " " + word).strip()
        bbox = dummy.textbbox((0, 0), test, font=font)
        if bbox[2] <= max_width:
            current = test
        else:
            if current:
                lines.append(current)
            current = word

    if current:
        lines.append(current)

    return lines or [text]


def _build_overlay_image(
    text: str,
    font_size: int,
    opacity: float,
    overlay_color: tuple,
    text_color: tuple,
    padding: int,
    position: str,
    margin: int,
) -> Image.Image:
    """
    Build a full-canvas RGBA image containing:
      - A semi-transparent black bar
      - Centered, word-wrapped text rendered on top of the bar

    Everything outside the bar is fully transparent.
    """
    font    = _load_font(font_size)
    max_text_w = VIDEO_W - padding * 4

    lines   = _wrap_text(text, font, max_text_w)
    dummy   = ImageDraw.Draw(Image.new("RGBA", (1, 1)))

    # Measure total text block height
    line_bboxes = [dummy.textbbox((0, 0), line, font=font) for line in lines]
    line_heights = [bb[3] - bb[1] for bb in line_bboxes]
    line_gap     = int(font_size * 0.3)
    text_block_h = sum(line_heights) + line_gap * (len(lines) - 1)
    text_block_w = max(bb[2] - bb[0] for bb in line_bboxes)

    bar_h = text_block_h + padding * 2
    bar_w = VIDEO_W   # full width bar

    # --- Build the full-canvas transparent image ---
    canvas = Image.new("RGBA", (VIDEO_W, VIDEO_H), (0, 0, 0, 0))

    # --- Draw the semi-transparent bar ---
    alpha  = int(opacity * 255)
    bar    = Image.new("RGBA", (bar_w, bar_h), (*overlay_color, alpha))

    if position == "top":
        bar_y = margin
    else:
        bar_y = VIDEO_H - margin - bar_h

    canvas.paste(bar, (0, bar_y), bar)

    # --- Draw text centered on the bar ---
    draw  = ImageDraw.Draw(canvas)
    cur_y = bar_y + padding

    for i, line in enumerate(lines):
        bb   = dummy.textbbox((0, 0), line, font=font)
        line_w = bb[2] - bb[0]
        x    = (VIDEO_W - line_w) // 2
        draw.text((x, cur_y), line, font=font, fill=(*text_color, 255))
        cur_y += line_heights[i] + line_gap

    log.info(
        f"Text overlay : \"{text[:50]}\"  |  "
        f"pos={position}  opacity={opacity}  bar_h={bar_h}px"
    )
    return canvas


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def create_text_overlay(
    text: str,
    duration: float,
    position: str          = TEXT_POSITION,
    opacity: float         = TEXT_OVERLAY_OPACITY,
    font_size: int         = TEXT_FONT_SIZE,
    overlay_color: tuple   = TEXT_OVERLAY_COLOR,
    text_color: tuple      = TEXT_COLOR,
    padding: int           = TEXT_PADDING,
    margin: int            = TEXT_MARGIN,
) -> ImageClip:
    """
    Build a full-canvas ImageClip containing a semi-transparent bar and text.

    Parameters
    ----------
    text          : the string to display
    duration      : clip length in seconds (should match video duration)
    position      : "top" or "bottom"
    opacity       : bar transparency — 0.0 (invisible) to 1.0 (solid black)
    font_size     : text size in pixels
    overlay_color : RGB tuple for the bar color (default black)
    text_color    : RGB tuple for the text (default white)
    padding       : vertical padding (px) inside the bar around the text
    margin        : distance (px) from the canvas edge to the bar

    Returns
    -------
    An ImageClip (full 1080×1920 canvas, transparent outside the bar)
    positioned at (0, 0) — ready to composite over the background.
    """
    if not isinstance(text, str) or not text.strip():
        raise InvalidTextError("text must be a non-empty string.")

    if not isinstance(duration, (int, float)) or duration <= 0:
        raise TextOverlayError(
            f"duration must be a positive number, got: {duration!r}"
        )

    if not (0.0 <= opacity <= 1.0):
        raise InvalidOpacityError(
            f"opacity must be between 0.0 and 1.0, got: {opacity!r}"
        )

    if position not in ("top", "bottom"):
        raise TextOverlayError(
            f"position must be 'top' or 'bottom', got: {position!r}"
        )

    try:
        img = _build_overlay_image(
            text=text.strip(),
            font_size=font_size,
            opacity=opacity,
            overlay_color=overlay_color,
            text_color=text_color,
            padding=padding,
            position=position,
            margin=margin,
        )

        # Convert PIL RGBA image → numpy array → MoviePy ImageClip
        arr  = np.array(img)
        clip = (
            ImageClip(arr)
            .with_duration(duration)
            .with_position((0, 0))
        )

    except TextOverlayError:
        raise
    except Exception as exc:
        raise TextOverlayError(
            f"Failed to build text overlay: {exc}"
        ) from exc

    log.info(f"Text overlay ready  ({duration:.1f}s) ✓")
    return clip
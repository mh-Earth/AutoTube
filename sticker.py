"""
sticker.py  —  Pillow + MoviePy v2
Renders a customisable text sticker as a full-canvas transparent ImageClip.

The sticker is a rounded-rectangle badge with text inside, rotated to any
angle, and placed at any position on the canvas.  It is returned as a
full VIDEO_W × VIDEO_H RGBA ImageClip so it can be composited directly
on top of any video layout with no extra positioning logic.

Standalone — no imports from other meme_video_generator modules except
config (VIDEO_W, VIDEO_H) and utils (get_logger).  Drop it on any layout.

Usage
-----
    from sticker import create_sticker

    sticker = create_sticker(
        text       = "Part 1",
        duration   = 30.0,
        position   = "top-right",   # or (x, y) pixel tuple
        bg_color   = (255, 60, 80),
        text_color = (255, 255, 255),
        rotation   = -8,            # degrees, counter-clockwise
        font_size  = 52,
        opacity    = 1.0,
    )
    # Then composite it: CompositeVideoClip([bg, subtitles, sticker])
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from moviepy import ImageClip

from config import VIDEO_W, VIDEO_H
from utils import get_logger

log = get_logger(__name__)

# ---------------------------------------------------------------------------
# Defaults (all overridable via create_sticker() params)
# ---------------------------------------------------------------------------

DEFAULT_BG_COLOR      = (255, 60, 80)     # vivid red
DEFAULT_TEXT_COLOR    = (255, 255, 255)   # white
DEFAULT_FONT_SIZE     = 52
DEFAULT_PADDING_X     = 36               # horizontal padding inside badge
DEFAULT_PADDING_Y     = 20               # vertical padding inside badge
DEFAULT_BORDER_RADIUS = 20               # corner rounding
DEFAULT_ROTATION      = -6              # degrees (negative = tilt left)
DEFAULT_OPACITY       = 1.0
DEFAULT_POSITION      = "top-right"      # see POSITIONS below
DEFAULT_MARGIN        = 50               # px from canvas edge

# Shadow
DEFAULT_SHADOW        = True
DEFAULT_SHADOW_COLOR  = (0, 0, 0)
DEFAULT_SHADOW_OFFSET = (5, 5)
DEFAULT_SHADOW_BLUR   = 8

# Stroke / outline
DEFAULT_STROKE_WIDTH  = 0
DEFAULT_STROKE_COLOR  = (0, 0, 0)

# Named positions — (anchor_x, anchor_y) as fractions of canvas (0.0–1.0)
# The sticker bounding box is placed so its corner nearest to the anchor
# sits at margin px from the canvas edge.
POSITIONS = {
    "top-left":     "top-left",
    "top-right":    "top-right",
    "top-center":   "top-center",
    "bottom-left":  "bottom-left",
    "bottom-right": "bottom-right",
    "bottom-center":"bottom-center",
    "center":       "center",
}


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class StickerError(Exception):
    """Sticker rendering failed."""


# ---------------------------------------------------------------------------
# Font loading
# ---------------------------------------------------------------------------

def _load_font(font_size: int, font_path: str | None = None) -> ImageFont.FreeTypeFont:
    if font_path:
        p = Path(font_path)
        if not p.exists():
            raise StickerError(f"Font not found: {font_path!r}")
        return ImageFont.truetype(str(p), font_size)

    for path in [
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/Library/Fonts/Arial Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    ]:
        try:
            return ImageFont.truetype(path, font_size)
        except (IOError, OSError):
            continue

    log.warning("Sticker: no TTF font found — using Pillow default.")
    return ImageFont.load_default()


# ---------------------------------------------------------------------------
# Rounded rectangle (Pillow < 9.2 compat)
# ---------------------------------------------------------------------------

def _rounded_rect(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int, int, int],
    radius: int,
    fill: tuple,
    outline: tuple | None = None,
    outline_width: int = 0,
) -> None:
    x0, y0, x1, y1 = xy
    r = max(0, min(radius, (x1 - x0) // 2, (y1 - y0) // 2))

    # Fill
    draw.rectangle([x0 + r, y0, x1 - r, y1], fill=fill)
    draw.rectangle([x0, y0 + r, x1, y1 - r], fill=fill)
    for cx, cy in [(x0, y0), (x1 - 2*r, y0), (x0, y1 - 2*r), (x1 - 2*r, y1 - 2*r)]:
        draw.ellipse([cx, cy, cx + 2*r, cy + 2*r], fill=fill)

    # Optional outline
    if outline and outline_width > 0:
        for w in range(outline_width):
            draw.rectangle([x0 + r, y0 + w, x1 - r, y0 + w], fill=outline)
            draw.rectangle([x0 + r, y1 - w, x1 - r, y1 - w], fill=outline)
            draw.rectangle([x0 + w, y0 + r, x0 + w, y1 - r], fill=outline)
            draw.rectangle([x1 - w, y0 + r, x1 - w, y1 - r], fill=outline)


# ---------------------------------------------------------------------------
# Badge renderer  (produces a tight RGBA image of just the badge)
# ---------------------------------------------------------------------------

def _render_badge(
    text: str,
    font: ImageFont.FreeTypeFont,
    bg_color: tuple,
    text_color: tuple,
    opacity: float,
    pad_x: int,
    pad_y: int,
    border_radius: int,
    stroke_width: int,
    stroke_color: tuple,
) -> Image.Image:
    """
    Render the badge at its natural (un-rotated) size.
    Returns a tight RGBA Image.
    """
    dummy = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    bb    = dummy.textbbox((0, 0), text, font=font)
    tw    = bb[2] - bb[0]
    th    = bb[3] - bb[1]
    tx0   = bb[0]   # glyph x bearing
    ty0   = bb[1]   # glyph y bearing

    badge_w = tw + pad_x * 2
    badge_h = th + pad_y * 2

    badge = Image.new("RGBA", (badge_w, badge_h), (0, 0, 0, 0))
    alpha = int(opacity * 255)

    # Background
    draw = ImageDraw.Draw(badge)
    _rounded_rect(draw, (0, 0, badge_w - 1, badge_h - 1),
                  radius=border_radius, fill=(*bg_color, alpha))

    # Text — offset by bearing so glyph sits centred in padding
    text_x = pad_x - tx0
    text_y = pad_y - ty0

    if stroke_width > 0:
        draw.text((text_x, text_y), text, font=font,
                  fill=(*text_color, alpha),
                  stroke_width=stroke_width,
                  stroke_fill=(*stroke_color, alpha))
    draw.text((text_x, text_y), text, font=font, fill=(*text_color, alpha))

    return badge


# ---------------------------------------------------------------------------
# Placement calculator
# ---------------------------------------------------------------------------

def _place_on_canvas(
    badge_img: Image.Image,
    position: str | tuple[int, int],
    margin: int,
) -> tuple[int, int]:
    """
    Return (x, y) top-left pixel on the full canvas where the badge should
    be pasted.  position can be a named string or an explicit (x, y) tuple.
    """
    bw, bh = badge_img.size

    if isinstance(position, tuple):
        return position

    pos = position.lower()

    if pos == "top-left":
        return (margin, margin)
    elif pos == "top-center":
        return ((VIDEO_W - bw) // 2, margin)
    elif pos == "top-right":
        return (VIDEO_W - bw - margin, margin)
    elif pos == "bottom-left":
        return (margin, VIDEO_H - bh - margin)
    elif pos == "bottom-center":
        return ((VIDEO_W - bw) // 2, VIDEO_H - bh - margin)
    elif pos == "bottom-right":
        return (VIDEO_W - bw - margin, VIDEO_H - bh - margin)
    elif pos == "center":
        return ((VIDEO_W - bw) // 2, (VIDEO_H - bh) // 2)
    else:
        raise StickerError(
            f"Unknown position {position!r}. "
            f"Use one of: {', '.join(POSITIONS)} or pass an (x, y) tuple."
        )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def create_sticker(
    text: str,
    duration: float,
    # Appearance
    bg_color: tuple        = DEFAULT_BG_COLOR,
    text_color: tuple      = DEFAULT_TEXT_COLOR,
    font_size: int         = DEFAULT_FONT_SIZE,
    font_path: str | None  = None,
    opacity: float         = DEFAULT_OPACITY,
    border_radius: int     = DEFAULT_BORDER_RADIUS,
    pad_x: int             = DEFAULT_PADDING_X,
    pad_y: int             = DEFAULT_PADDING_Y,
    stroke_width: int      = DEFAULT_STROKE_WIDTH,
    stroke_color: tuple    = DEFAULT_STROKE_COLOR,
    # Shadow
    shadow: bool           = DEFAULT_SHADOW,
    shadow_color: tuple    = DEFAULT_SHADOW_COLOR,
    shadow_offset: tuple   = DEFAULT_SHADOW_OFFSET,
    shadow_blur: int       = DEFAULT_SHADOW_BLUR,
    # Transform
    rotation: float        = DEFAULT_ROTATION,
    # Position
    position: str | tuple  = DEFAULT_POSITION,
    margin: int            = DEFAULT_MARGIN,
) -> ImageClip:
    """
    Create a full-canvas RGBA sticker ImageClip.

    Composite it directly on top of any video:
        CompositeVideoClip([background, subtitles, sticker])

    Parameters
    ----------
    text          : sticker text e.g. "Part 1", "NEW", "🔥 POV"
    duration      : clip length in seconds (should match the video duration)
    bg_color      : badge background colour as (R, G, B)
    text_color    : text colour as (R, G, B)
    font_size     : text size in pixels
    font_path     : path to a .ttf/.otf font (None = auto-detect system font)
    opacity       : badge opacity 0.0–1.0
    border_radius : corner rounding in pixels (0 = sharp corners)
    pad_x         : horizontal padding inside badge in pixels
    pad_y         : vertical padding inside badge in pixels
    stroke_width  : text outline thickness in pixels (0 = none)
    stroke_color  : text outline colour
    shadow        : whether to draw a drop shadow behind the badge
    shadow_color  : shadow colour
    shadow_offset : shadow (x, y) offset in pixels
    shadow_blur   : shadow blur radius in pixels (0 = hard shadow)
    rotation      : badge rotation in degrees — positive = clockwise,
                    negative = counter-clockwise  (e.g. -6 for a fun tilt)
    position      : where to place the badge on the canvas.
                    Named: "top-left", "top-right", "top-center",
                           "bottom-left", "bottom-right", "bottom-center",
                           "center"
                    Or an explicit (x, y) pixel tuple for the top-left
                    corner of the badge bounding box.
    margin        : px from canvas edge for named positions

    Returns
    -------
    A full VIDEO_W × VIDEO_H RGBA ImageClip lasting `duration` seconds.
    """
    if not isinstance(text, str) or not text.strip():
        raise StickerError("text must be a non-empty string.")
    if not isinstance(duration, (int, float)) or duration <= 0:
        raise StickerError(f"duration must be positive, got: {duration!r}")
    if not (0.0 <= opacity <= 1.0):
        raise StickerError(f"opacity must be 0.0–1.0, got: {opacity!r}")

    font  = _load_font(font_size, font_path)
    badge = _render_badge(
        text=text.strip(), font=font,
        bg_color=bg_color, text_color=text_color, opacity=opacity,
        pad_x=pad_x, pad_y=pad_y, border_radius=border_radius,
        stroke_width=stroke_width, stroke_color=stroke_color,
    )

    # ── rotation ──────────────────────────────────────────────────────────
    if abs(rotation) > 0.01:
        # expand=True so the full rotated badge is visible
        badge = badge.rotate(-rotation, expand=True, resample=Image.BICUBIC)
        # After expand the image is larger — re-centre before shadow pass

    # ── shadow ────────────────────────────────────────────────────────────
    if shadow:
        sx, sy = shadow_offset
        # Canvas big enough for badge + shadow offset + blur
        extra  = shadow_blur * 2 + max(abs(sx), abs(sy)) + 10
        cw     = badge.width  + extra * 2
        ch     = badge.height + extra * 2
        comp   = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))

        # Shadow layer
        sh = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        # Extract alpha from badge to use as shadow mask
        mask_rgba = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        # Paste badge at centre to create shadow at offset
        paste_x = extra + sx
        paste_y = extra + sy
        shadow_fill = Image.new("RGBA", badge.size, (*shadow_color, 180))
        sh.paste(shadow_fill, (paste_x, paste_y), badge)
        if shadow_blur > 0:
            sh = sh.filter(ImageFilter.GaussianBlur(radius=shadow_blur))
        comp = Image.alpha_composite(comp, sh)

        # Badge on top
        comp.paste(badge, (extra, extra), badge)
        badge = comp

    # ── place on full canvas ──────────────────────────────────────────────
    # _place_on_canvas uses badge.size, which now includes shadow padding
    px, py = _place_on_canvas(badge, position, margin)

    canvas = Image.new("RGBA", (VIDEO_W, VIDEO_H), (0, 0, 0, 0))

    # Clamp so badge doesn't go off-canvas
    px = max(0, min(px, VIDEO_W - badge.width))
    py = max(0, min(py, VIDEO_H - badge.height))

    canvas.paste(badge, (px, py), badge)

    arr  = np.array(canvas)
    clip = ImageClip(arr, duration=duration).with_position((0, 0))

    log.info(
        f"Sticker: {text!r}  pos={position}  rot={rotation}°  "
        f"size={badge.width}×{badge.height}  duration={duration:.1f}s  ✓"
    )
    return clip


# ---------------------------------------------------------------------------
# Convenience: part-number sticker
# ---------------------------------------------------------------------------

def create_part_sticker(
    part_number: int,
    duration: float,
    label: str = "Part",
    **kwargs,
) -> ImageClip:
    """
    Shortcut for the common "Part N" sticker used in multi-part story videos.

    Parameters
    ----------
    part_number : integer e.g. 1, 2, 3 …
    duration    : clip length in seconds
    label       : text before the number (default: "Part")
    **kwargs    : any create_sticker() keyword argument

    Example
    -------
        sticker = create_part_sticker(1, duration=60.0)
        sticker = create_part_sticker(3, duration=60.0, bg_color=(80,200,120))
    """
    return create_sticker(
        text=f"{label} {part_number}",
        duration=duration,
        **kwargs,
    )
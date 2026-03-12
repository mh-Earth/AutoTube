"""
text_overlay.py  —  Pillow + MoviePy v2
Renders a semi-transparent full-canvas overlay with styled text.

Emoji support: characters are detected via Unicode ranges, rendered with
NotoColorEmoji at native size then scaled to match the regular font, and
composited inline with the regular text. No extra dependencies needed.

Supported text effects:
  - Drop shadow  (offset + optional blur)
  - Text blur    (blurs the text itself)
  - Stroke       (outline around regular text characters)
"""

import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from moviepy import ImageClip

from config import (
    VIDEO_W, VIDEO_H,
    TEXT_OVERLAY_OPACITY, TEXT_OVERLAY_COLOR, TEXT_OVERLAY_MODE,
    TEXT_FONT_SIZE, TEXT_FONT_PATH,
    TEXT_COLOR, TEXT_PADDING, TEXT_POSITION, TEXT_MARGIN,
    TEXT_SHADOW_ENABLED, TEXT_SHADOW_COLOR, TEXT_SHADOW_OFFSET, TEXT_SHADOW_BLUR,
    TEXT_BLUR_RADIUS,
    TEXT_STROKE_WIDTH, TEXT_STROKE_COLOR,
)
from utils import get_logger

log = get_logger(__name__)

# ---------------------------------------------------------------------------
# Emoji font
# ---------------------------------------------------------------------------

# NotoColorEmoji has a fixed internal raster size; all others are scalable
_NOTO_NATIVE_SIZE = 109

# (path, is_fixed_size) — tried in order, first match wins
_EMOJI_FONT_CANDIDATES: list[tuple[str, bool]] = [
    # Linux
    ("/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf",           True),
    ("/usr/local/share/fonts/NotoColorEmoji.ttf",                   True),
    # Windows
    ("C:/Windows/Fonts/seguiemj.ttf",                               False),  # Segoe UI Emoji
    ("C:/Windows/Fonts/NotoColorEmoji.ttf",                         True),
    # macOS
    ("/System/Library/Fonts/Apple Color Emoji.ttc",                 False),
    ("/Library/Fonts/NotoColorEmoji.ttf",                           True),
]

# Regex covering all major emoji Unicode ranges
_EMOJI_RE = re.compile(
    r"[\U0001F300-\U0001F9FF"
    r"\U0001FA00-\U0001FA9F"
    r"\U00002600-\U000027BF"
    r"\U00002702-\U000027B0"
    r"\u2300-\u23FF"
    r"\u2B00-\u2BFF"
    r"]+",
    re.UNICODE,
)


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class TextOverlayError(Exception):
    """Base exception for text overlay errors."""

class InvalidTextError(TextOverlayError):
    """Text is empty or not a string."""

class InvalidOpacityError(TextOverlayError):
    """Opacity out of the 0.0-1.0 range."""

class FontNotFoundError(TextOverlayError):
    """Requested font file does not exist."""


# ---------------------------------------------------------------------------
# Font loading
# ---------------------------------------------------------------------------

def _load_regular_font(font_size: int, font_path: str | None = None) -> ImageFont.FreeTypeFont:
    if font_path:
        p = Path(font_path)
        if not p.exists():
            raise FontNotFoundError(f"Font not found: '{font_path}'")
        return ImageFont.truetype(str(p), font_size)

    for path in [
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/Library/Fonts/Arial Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]:
        try:
            return ImageFont.truetype(path, font_size)
        except (IOError, OSError):
            continue

    log.warning("No TTF font found — using Pillow default bitmap font.")
    return ImageFont.load_default()


def _load_emoji_font(target_size: int) -> tuple[ImageFont.FreeTypeFont, float] | tuple[None, float]:
    """
    Find and load the best available color emoji font.

    Returns (font, emoji_scale) where emoji_scale converts native emoji
    pixels → target_size pixels.  Returns (None, 1.0) if no font found.
    """
    for path, is_fixed_size in _EMOJI_FONT_CANDIDATES:
        try:
            if is_fixed_size:
                # NotoColorEmoji: load at its fixed native size, scale later
                font  = ImageFont.truetype(path, _NOTO_NATIVE_SIZE)
                scale = target_size / _NOTO_NATIVE_SIZE
            else:
                # Segoe UI Emoji / Apple Color Emoji: load directly at target size
                font  = ImageFont.truetype(path, target_size)
                scale = 1.0
            log.info(f"Emoji font : {Path(path).name}  (scale={scale:.3f})")
            return font, scale
        except (IOError, OSError):
            continue

    log.warning(
        "No color emoji font found on this system.\n"
        "  • Linux  : sudo apt install fonts-noto-color-emoji\n"
        "  • Windows: Segoe UI Emoji should already be present in C:/Windows/Fonts/\n"
        "  • macOS  : Apple Color Emoji should already be present\n"
        "Emojis will be invisible in the output."
    )
    return None, 1.0


# ---------------------------------------------------------------------------
# Emoji-aware text segmentation
# ---------------------------------------------------------------------------

def _split_segments(text: str) -> list[tuple[str, str]]:
    """Split text into ('text', ...) and ('emoji', ...) segments."""
    parts, last = [], 0
    for m in _EMOJI_RE.finditer(text):
        if m.start() > last:
            parts.append(("text", text[last:m.start()]))
        parts.append(("emoji", m.group()))
        last = m.end()
    if last < len(text):
        parts.append(("text", text[last:]))
    return parts or [("text", text)]


def _measure_segment(
    seg_type: str,
    seg: str,
    rfont: ImageFont.FreeTypeFont,
    efont: ImageFont.FreeTypeFont | None,
    emoji_scale: float,
    dummy_draw: ImageDraw.ImageDraw,
) -> tuple[int, int]:
    """Return (width, height) of a single segment."""
    if seg_type == "emoji" and efont:
        bb = dummy_draw.textbbox((0, 0), seg, font=efont, embedded_color=True)
        w  = int((bb[2] - bb[0]) * emoji_scale)
        h  = int((bb[3] - bb[1]) * emoji_scale)
        return w, h
    else:
        bb = dummy_draw.textbbox((0, 0), seg, font=rfont)
        return bb[2] - bb[0], bb[3] - bb[1]


def _full_line_height(
    rfont: ImageFont.FreeTypeFont,
    efont,
    emoji_scale: float,
    content_heights: list[int],
) -> int:
    """
    Return the line height that should be reserved for a line of text.

    We take the maximum of:
      - the measured content height from textbbox  (covers actual glyphs)
      - ascent + descent from font.getmetrics()    (covers ALL glyphs in the font,
                                                    including descenders that may not
                                                    appear in the current line)

    This prevents descenders (g, j, p, q, y) being clipped when the measured
    line content happens to have no descenders (e.g. "HELLO WORLD").
    """
    ascent, descent = rfont.getmetrics()
    font_full_h = ascent + descent
    content_max = max(content_heights) if content_heights else font_full_h
    return max(content_max, font_full_h)


# ---------------------------------------------------------------------------
# Word wrapping (emoji-aware)
# ---------------------------------------------------------------------------

def _wrap_text(
    text: str,
    rfont: ImageFont.FreeTypeFont,
    efont: ImageFont.FreeTypeFont | None,
    emoji_scale: float,
    max_width: int,
) -> list[str]:
    """Word-wrap text to fit max_width, treating emojis as wide glyphs."""
    dummy  = ImageDraw.Draw(Image.new("RGBA", (1, 1)))

    def line_width(line: str) -> int:
        total = 0
        for kind, seg in _split_segments(line):
            w, _ = _measure_segment(kind, seg, rfont, efont, emoji_scale, dummy)
            total += w
        return total

    words, lines, current = text.split(), [], ""
    for word in words:
        test = (current + " " + word).strip()
        if line_width(test) <= max_width:
            current = test
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines or [text]


# ---------------------------------------------------------------------------
# Segment rendering helpers
# ---------------------------------------------------------------------------

def _render_emoji_segment(
    seg: str,
    efont: ImageFont.FreeTypeFont,
    emoji_scale: float,
    dummy_draw: ImageDraw.ImageDraw,
) -> Image.Image:
    """Render an emoji string to a transparent RGBA image, scaled to match the text font size."""
    bb    = dummy_draw.textbbox((0, 0), seg, font=efont, embedded_color=True)
    nat_w = max(1, bb[2] - bb[0])
    nat_h = max(1, bb[3] - bb[1])
    e_img = Image.new("RGBA", (nat_w + 4, nat_h + 4), (0, 0, 0, 0))
    ImageDraw.Draw(e_img).text((0, 0), seg, font=efont, embedded_color=True)
    # Only resize for fixed-size fonts like NotoColorEmoji (scale != 1.0)
    if abs(emoji_scale - 1.0) > 0.01:
        scaled_w = max(1, int(nat_w * emoji_scale))
        scaled_h = max(1, int(nat_h * emoji_scale))
        e_img = e_img.resize((scaled_w, scaled_h), Image.LANCZOS)
    return e_img


def _draw_line_onto(
    canvas: Image.Image,
    line: str,
    x_start: int,
    y: int,
    rfont: ImageFont.FreeTypeFont,
    efont: ImageFont.FreeTypeFont | None,
    emoji_scale: float,
    text_color: tuple,
    stroke_width: int,
    stroke_color: tuple,
    alpha: int = 255,
) -> None:
    """Composite one line (mixed text+emoji) onto canvas at (x_start, y)."""
    dummy = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    draw  = ImageDraw.Draw(canvas)
    x     = x_start

    for kind, seg in _split_segments(line):
        if kind == "emoji" and efont:
            e_img = _render_emoji_segment(seg, efont, emoji_scale, dummy)
            # Vertically center emoji relative to text baseline
            e_y = y + max(0, (rfont.size - e_img.height) // 2)
            canvas.paste(e_img, (x, e_y), e_img)
            x += e_img.width
        else:
            fill = (*text_color, alpha)
            if stroke_width > 0:
                draw.text(
                    (x, y), seg, font=rfont, fill=fill,
                    stroke_width=stroke_width,
                    stroke_fill=(*stroke_color, alpha),
                )
            else:
                draw.text((x, y), seg, font=rfont, fill=fill)
            bb = dummy.textbbox((0, 0), seg, font=rfont)
            x += bb[2] - bb[0]


# ---------------------------------------------------------------------------
# Line width measurement (for centering)
# ---------------------------------------------------------------------------

def _line_pixel_width(
    line: str,
    rfont: ImageFont.FreeTypeFont,
    efont: ImageFont.FreeTypeFont | None,
    emoji_scale: float,
) -> int:
    dummy = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    total = 0
    for kind, seg in _split_segments(line):
        w, _ = _measure_segment(kind, seg, rfont, efont, emoji_scale, dummy)
        total += w
    return total


# ---------------------------------------------------------------------------
# Effect layers
# ---------------------------------------------------------------------------

def _draw_shadow_layer(
    lines: list[str],
    line_heights: list[int],
    line_gap: int,
    start_y: int,
    rfont,
    efont,
    emoji_scale: float,
    shadow_color: tuple,
    shadow_offset: tuple,
    shadow_blur: int,
) -> Image.Image:
    layer = Image.new("RGBA", (VIDEO_W, VIDEO_H), (0, 0, 0, 0))
    cur_y = start_y
    for i, line in enumerate(lines):
        lw  = _line_pixel_width(line, rfont, efont, emoji_scale)
        x   = (VIDEO_W - lw) // 2
        _draw_line_onto(
            layer, line,
            x + shadow_offset[0], cur_y + shadow_offset[1],
            rfont, efont, emoji_scale,
            shadow_color, 0, (0, 0, 0), alpha=200,
        )
        cur_y += line_heights[i] + line_gap

    if shadow_blur > 0:
        layer = layer.filter(ImageFilter.GaussianBlur(radius=shadow_blur))
    return layer


def _draw_text_layer(
    lines: list[str],
    line_heights: list[int],
    line_gap: int,
    start_y: int,
    rfont,
    efont,
    emoji_scale: float,
    text_color: tuple,
    stroke_width: int,
    stroke_color: tuple,
) -> Image.Image:
    layer = Image.new("RGBA", (VIDEO_W, VIDEO_H), (0, 0, 0, 0))
    cur_y = start_y
    for i, line in enumerate(lines):
        lw = _line_pixel_width(line, rfont, efont, emoji_scale)
        x  = (VIDEO_W - lw) // 2
        _draw_line_onto(
            layer, line, x, cur_y,
            rfont, efont, emoji_scale,
            text_color, stroke_width, stroke_color,
        )
        cur_y += line_heights[i] + line_gap
    return layer


# ---------------------------------------------------------------------------
# Main builder
# ---------------------------------------------------------------------------

def _build_horizontal_overlay(
    text: str,
    font_size: int,
    font_path: str | None,
    opacity: float,
    overlay_color: tuple,
    overlay_mode: str,          # "full" | "strip"
    text_color: tuple,
    padding: int,
    position: str,              # "top" | "bottom"
    margin: int,
    shadow_enabled: bool,
    shadow_color: tuple,
    shadow_offset: tuple,
    shadow_blur: int,
    text_blur_radius: int,
    stroke_width: int,
    stroke_color: tuple,
) -> Image.Image:
    """Render top/bottom text onto a full-canvas RGBA image."""
    rfont              = _load_regular_font(font_size, font_path)
    efont, emoji_scale = _load_emoji_font(font_size)

    max_text_w   = VIDEO_W - padding * 4
    lines        = _wrap_text(text, rfont, efont, emoji_scale, max_text_w)

    dummy        = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    line_heights = []
    for line in lines:
        segs    = _split_segments(line)
        heights = [_measure_segment(k, s, rfont, efont, emoji_scale, dummy)[1] for k, s in segs]
        line_heights.append(_full_line_height(rfont, efont, emoji_scale, heights))

    line_gap     = int(font_size * 0.3)
    text_block_h = sum(line_heights) + line_gap * (len(lines) - 1)
    strip_h      = text_block_h + padding * 2

    alpha = int(opacity * 255)

    if overlay_mode == "strip":
        # Transparent canvas; only add background behind text
        canvas = Image.new("RGBA", (VIDEO_W, VIDEO_H), (0, 0, 0, 0))
        if position == "top":
            strip_y = margin
        else:
            strip_y = VIDEO_H - margin - strip_h
        strip = Image.new("RGBA", (VIDEO_W, strip_h), (*overlay_color, alpha))
        canvas.paste(strip, (0, strip_y))
        start_y = strip_y + padding
    else:
        # Full-canvas semi-transparent overlay (original behaviour)
        canvas  = Image.new("RGBA", (VIDEO_W, VIDEO_H), (*overlay_color, alpha))
        start_y = (margin + padding) if position == "top" else (
            VIDEO_H - margin - padding - text_block_h
        )

    # Shadow
    if shadow_enabled and (any(shadow_offset) or shadow_blur > 0):
        canvas = Image.alpha_composite(canvas, _draw_shadow_layer(
            lines, line_heights, line_gap, start_y,
            rfont, efont, emoji_scale,
            shadow_color, shadow_offset, shadow_blur,
        ))

    # Text
    text_layer = _draw_text_layer(
        lines, line_heights, line_gap, start_y,
        rfont, efont, emoji_scale,
        text_color, stroke_width, stroke_color,
    )
    if text_blur_radius > 0:
        text_layer = text_layer.filter(ImageFilter.GaussianBlur(radius=text_blur_radius))
    canvas = Image.alpha_composite(canvas, text_layer)
    return canvas


def _build_vertical_overlay(
    text: str,
    font_size: int,
    font_path: str | None,
    opacity: float,
    overlay_color: tuple,
    overlay_mode: str,
    text_color: tuple,
    padding: int,
    position: str,              # "left" | "right"
    margin: int,
    shadow_enabled: bool,
    shadow_color: tuple,
    shadow_offset: tuple,
    shadow_blur: int,
    text_blur_radius: int,
    stroke_width: int,
    stroke_color: tuple,
) -> Image.Image:
    """
    Render text rotated 90° along the left or right edge of the canvas.

    Strategy:
      1. Render text normally on a (VIDEO_H, strip_w) intermediate canvas
         where strip_w = font_size + 2*padding
      2. Rotate 90° CW  → "right"  (text reads top→bottom)
         Rotate 90° CCW → "left"   (text reads bottom→top)
      3. Paste the rotated strip onto the full-canvas RGBA image
    """
    rfont              = _load_regular_font(font_size, font_path)
    efont, emoji_scale = _load_emoji_font(font_size)

    # For vertical text, wrap against the VIDEO_H (the long axis)
    max_text_w   = VIDEO_H - padding * 4
    lines        = _wrap_text(text, rfont, efont, emoji_scale, max_text_w)

    dummy        = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    line_heights = []
    for line in lines:
        segs    = _split_segments(line)
        heights = [_measure_segment(k, s, rfont, efont, emoji_scale, dummy)[1] for k, s in segs]
        line_heights.append(_full_line_height(rfont, efont, emoji_scale, heights))

    line_gap     = int(font_size * 0.3)
    text_block_h = sum(line_heights) + line_gap * (len(lines) - 1)
    strip_w      = text_block_h + padding * 2   # this becomes the depth of the side strip

    alpha = int(opacity * 255)

    # Intermediate canvas: landscape version (VIDEO_H wide, strip_w tall)
    # We'll draw text as if it's a horizontal bottom-positioned overlay on this
    mid = Image.new("RGBA", (VIDEO_H, strip_w), (*overlay_color, alpha))
    start_y_mid = padding  # text sits at top of the strip

    if shadow_enabled and (any(shadow_offset) or shadow_blur > 0):
        # shadow layer sized VIDEO_H × strip_w
        sh_layer = Image.new("RGBA", (VIDEO_H, strip_w), (0, 0, 0, 0))
        sh_draw  = ImageDraw.Draw(sh_layer)
        cur_y    = start_y_mid
        for i, line in enumerate(lines):
            lw  = _line_pixel_width(line, rfont, efont, emoji_scale)
            x   = (VIDEO_H - lw) // 2
            _draw_line_onto(
                sh_layer, line,
                x + shadow_offset[0], cur_y + shadow_offset[1],
                rfont, efont, emoji_scale,
                shadow_color, 0, (0, 0, 0), alpha=200,
            )
            cur_y += line_heights[i] + line_gap
        if shadow_blur > 0:
            sh_layer = sh_layer.filter(ImageFilter.GaussianBlur(radius=shadow_blur))
        mid = Image.alpha_composite(mid, sh_layer)

    txt_layer = Image.new("RGBA", (VIDEO_H, strip_w), (0, 0, 0, 0))
    cur_y     = start_y_mid
    for i, line in enumerate(lines):
        lw = _line_pixel_width(line, rfont, efont, emoji_scale)
        x  = (VIDEO_H - lw) // 2
        _draw_line_onto(
            txt_layer, line, x, cur_y,
            rfont, efont, emoji_scale,
            text_color, stroke_width, stroke_color,
        )
        cur_y += line_heights[i] + line_gap

    if text_blur_radius > 0:
        txt_layer = txt_layer.filter(ImageFilter.GaussianBlur(radius=text_blur_radius))
    mid = Image.alpha_composite(mid, txt_layer)

    # Rotate: left → CCW (270°), right → CW (90°)
    rotated = mid.rotate(270 if position == "right" else 90, expand=True)
    # rotated is now (strip_w, VIDEO_H)

    canvas = Image.new("RGBA", (VIDEO_W, VIDEO_H), (0, 0, 0, 0))
    if position == "left":
        canvas.paste(rotated, (margin, 0), rotated)
    else:  # right
        x = VIDEO_W - margin - rotated.width
        canvas.paste(rotated, (x, 0), rotated)

    return canvas


def _build_overlay_image(
    text: str,
    font_size: int,
    font_path: str | None,
    opacity: float,
    overlay_color: tuple,
    overlay_mode: str,
    text_color: tuple,
    padding: int,
    position: str,
    margin: int,
    shadow_enabled: bool,
    shadow_color: tuple,
    shadow_offset: tuple,
    shadow_blur: int,
    text_blur_radius: int,
    stroke_width: int,
    stroke_color: tuple,
) -> Image.Image:
    """Route to horizontal or vertical builder based on position."""
    kwargs = dict(
        text=text, font_size=font_size, font_path=font_path,
        opacity=opacity, overlay_color=overlay_color, overlay_mode=overlay_mode,
        text_color=text_color, padding=padding, position=position, margin=margin,
        shadow_enabled=shadow_enabled, shadow_color=shadow_color,
        shadow_offset=shadow_offset, shadow_blur=shadow_blur,
        text_blur_radius=text_blur_radius,
        stroke_width=stroke_width, stroke_color=stroke_color,
    )
    if position in ("left", "right"):
        img = _build_vertical_overlay(**kwargs)
    else:
        img = _build_horizontal_overlay(**kwargs)

    log.info(
        f"Text overlay : \"{text[:50]}\""
        f"  pos={position}  mode={overlay_mode}  opacity={opacity}"
        + (f"  shadow(blur={shadow_blur})" if shadow_enabled else "")
        + (f"  stroke={stroke_width}px" if stroke_width > 0 else "")
    )
    return img


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def create_text_overlay(
    text: str,
    duration: float,
    position: str          = TEXT_POSITION,
    opacity: float         = TEXT_OVERLAY_OPACITY,
    overlay_mode: str      = TEXT_OVERLAY_MODE,
    font_size: int         = TEXT_FONT_SIZE,
    font_path: str | None  = TEXT_FONT_PATH,
    overlay_color: tuple   = TEXT_OVERLAY_COLOR,
    text_color: tuple      = TEXT_COLOR,
    padding: int           = TEXT_PADDING,
    margin: int            = TEXT_MARGIN,
    shadow_enabled: bool   = TEXT_SHADOW_ENABLED,
    shadow_color: tuple    = TEXT_SHADOW_COLOR,
    shadow_offset: tuple   = TEXT_SHADOW_OFFSET,
    shadow_blur: int       = TEXT_SHADOW_BLUR,
    text_blur_radius: int  = TEXT_BLUR_RADIUS,
    stroke_width: int      = TEXT_STROKE_WIDTH,
    stroke_color: tuple    = TEXT_STROKE_COLOR,
) -> ImageClip:
    """
    Build a full-canvas ImageClip with styled text overlay.

    Parameters
    ----------
    text          : string to display (emoji supported)
    duration      : clip length in seconds
    position      : "top" | "bottom" | "left" | "right"
    opacity       : background opacity 0.0–1.0
    overlay_mode  : "full" = semi-transparent layer over entire canvas
                    "strip" = only a narrow band behind the text
    font_size     : text size in pixels
    font_path     : path to .ttf/.otf font (None = auto)
    overlay_color : RGB tuple for the background
    text_color    : RGB tuple for the text
    padding       : px padding around text
    margin        : px from canvas edge to text/strip
    shadow_*      : drop shadow controls
    text_blur_radius : blur the text itself (0 = sharp)
    stroke_*      : outline controls
    """
    if not isinstance(text, str) or not text.strip():
        raise InvalidTextError("text must be a non-empty string.")
    if not isinstance(duration, (int, float)) or duration <= 0:
        raise TextOverlayError(f"duration must be a positive number, got: {duration!r}")
    if not (0.0 <= opacity <= 1.0):
        raise InvalidOpacityError(f"opacity must be 0.0-1.0, got: {opacity!r}")
    if position not in ("top", "bottom", "left", "right"):
        raise TextOverlayError(f"position must be top/bottom/left/right, got: {position!r}")
    if overlay_mode not in ("full", "strip"):
        raise TextOverlayError(f"overlay_mode must be 'full' or 'strip', got: {overlay_mode!r}")

    try:
        img = _build_overlay_image(
            text=text.strip(),
            font_size=font_size,
            font_path=font_path,
            opacity=opacity,
            overlay_mode=overlay_mode,
            overlay_color=overlay_color,
            text_color=text_color,
            padding=padding,
            position=position,
            margin=margin,
            shadow_enabled=shadow_enabled,
            shadow_color=shadow_color,
            shadow_offset=shadow_offset,
            shadow_blur=shadow_blur,
            text_blur_radius=text_blur_radius,
            stroke_width=stroke_width,
            stroke_color=stroke_color,
        )
        arr  = np.array(img)
        clip = ImageClip(arr).with_duration(duration).with_position((0, 0))

    except TextOverlayError:
        raise
    except Exception as exc:
        raise TextOverlayError(f"Failed to build text overlay: {exc}") from exc

    log.info(f"Text overlay ready  ({duration:.1f}s) ✓")
    return clip
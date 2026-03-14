"""
subtitles.py  —  Pillow + MoviePy v2
Word-reveal subtitle clip with a highlight box on the active word.

Behaviour per frame
-------------------
- Words BEFORE the active word : visible, plain white
- The ACTIVE word               : visible, white text, coloured rounded-rect
                                  drawn behind it (the "karaoke box")
- Words AFTER  the active word : invisible (not yet revealed)

This gives a clean progressive-reveal + box-highlight effect.
"""

from __future__ import annotations
from typing import TYPE_CHECKING

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from moviepy import ImageClip, concatenate_videoclips

from config import (
    VIDEO_W, VIDEO_H,
    STORY_SUBTITLE_FONT_SIZE,
    STORY_SUBTITLE_TEXT_COLOR,
    STORY_SUBTITLE_BG_COLOR,
    STORY_SUBTITLE_BG_OPACITY,
    STORY_SUBTITLE_PADDING,
    STORY_SUBTITLE_MARGIN,
    STORY_SUBTITLE_STROKE_W,
    STORY_SUBTITLE_STROKE_COLOR,
    STORY_SUBTITLE_SHADOW,
    STORY_SUBTITLE_SHADOW_COLOR,
    STORY_SUBTITLE_SHADOW_OFF,
    STORY_SUBTITLE_SHADOW_BLUR,
    STORY_SUBTITLE_POSITION,
    STORY_SUBTITLE_HIGHLIGHT,
    STORY_SUBTITLE_BOX_OPACITY,
)
from utils import get_logger

if TYPE_CHECKING:
    from tts import SubtitleChunk

log = get_logger(__name__)

# Rounded-rect box padding around the active word (px)
_BOX_PAD_X = 14
_BOX_PAD_Y = 8
_BOX_RADIUS = 10   # corner radius


class SubtitleError(Exception):
    pass


# ---------------------------------------------------------------------------
# Font
# ---------------------------------------------------------------------------

def _load_font(font_size: int, font_path: str | None = None) -> ImageFont.FreeTypeFont:
    if font_path:
        from pathlib import Path
        p = Path(font_path)
        if not p.exists():
            raise SubtitleError(f"Font not found: {font_path!r}")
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
    return ImageFont.load_default()


# ---------------------------------------------------------------------------
# Word timing
# ---------------------------------------------------------------------------

def _estimate_word_timings(
    words: list[str], start: float, end: float
) -> list[tuple[str, float, float]]:
    if not words:
        return []
    total      = end - start
    chars      = [max(1, len(w)) for w in words]
    total_c    = sum(chars)
    result, cursor = [], start
    for w, c in zip(words, chars):
        dur = total * (c / total_c)
        result.append((w, cursor, cursor + dur))
        cursor += dur
    return result


# ---------------------------------------------------------------------------
# Layout helpers
# ---------------------------------------------------------------------------

def _wrap_words(
    words: list[str],
    font: ImageFont.FreeTypeFont,
    max_w: int,
    draw: ImageDraw.ImageDraw,
) -> list[list[str]]:
    lines: list[list[str]] = []
    cur: list[str] = []
    for word in words:
        cand = cur + [word]
        bb = draw.textbbox((0, 0), " ".join(cand), font=font)
        if bb[2] - bb[0] <= max_w:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = [word]
    if cur:
        lines.append(cur)
    return lines or [[]]


def _measure_word(
    word: str, font: ImageFont.FreeTypeFont, draw: ImageDraw.ImageDraw
) -> tuple[int, int]:
    bb = draw.textbbox((0, 0), word, font=font)
    return bb[2] - bb[0], bb[3] - bb[1]


def _space_w(font: ImageFont.FreeTypeFont, draw: ImageDraw.ImageDraw) -> int:
    bb = draw.textbbox((0, 0), " ", font=font)
    return bb[2] - bb[0]


# ---------------------------------------------------------------------------
# Rounded rectangle helper (Pillow < 9.2 compat)
# ---------------------------------------------------------------------------

def _rounded_rect(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int, int, int],
    radius: int,
    fill: tuple,
) -> None:
    x0, y0, x1, y1 = xy
    r = min(radius, (x1 - x0) // 2, (y1 - y0) // 2)
    draw.rectangle([x0 + r, y0, x1 - r, y1], fill=fill)
    draw.rectangle([x0, y0 + r, x1, y1 - r], fill=fill)
    draw.ellipse([x0, y0, x0 + 2*r, y0 + 2*r], fill=fill)
    draw.ellipse([x1 - 2*r, y0, x1, y0 + 2*r], fill=fill)
    draw.ellipse([x0, y1 - 2*r, x0 + 2*r, y1], fill=fill)
    draw.ellipse([x1 - 2*r, y1 - 2*r, x1, y1], fill=fill)


# ---------------------------------------------------------------------------
# Frame renderer
# ---------------------------------------------------------------------------

def _render_word_frame(
    lines: list[list[str]],
    active_word_idx: int,        # global word index (0-based across all lines)
    font: ImageFont.FreeTypeFont,
    text_color: tuple,
    box_color: tuple,
    bg_color: tuple,
    bg_opacity: float,
    padding: int,
    margin: int,
    position: str,
    stroke_width: int,
    stroke_color: tuple,
    shadow_enabled: bool,
    shadow_color: tuple,
    shadow_offset: tuple,
    shadow_blur: int,
    box_opacity: float,
    dummy: ImageDraw.ImageDraw,
) -> np.ndarray:
    """
    Render one subtitle frame.

    words with global index <  active_word_idx : visible, white
    word  with global index == active_word_idx : visible, white + colour box
    words with global index >  active_word_idx : invisible
    """
    ascent, descent = font.getmetrics()
    line_h   = ascent + descent
    line_gap = max(4, int(font.size * 0.25))
    n_lines  = len(lines)

    text_block_h = line_h * n_lines + line_gap * (n_lines - 1)
    strip_h      = text_block_h + padding * 2

    if position == "center":
        strip_y = (VIDEO_H - strip_h) // 2
    else:
        strip_y = VIDEO_H - margin - strip_h
    strip_y = max(0, min(strip_y, VIDEO_H - strip_h))

    # ── canvas + dark strip ───────────────────────────────────────────────
    canvas = Image.new("RGBA", (VIDEO_W, VIDEO_H), (0, 0, 0, 0))
    strip  = Image.new("RGBA", (VIDEO_W, strip_h), (*bg_color, int(bg_opacity * 255)))
    canvas.paste(strip, (0, strip_y), strip)

    sp_w = _space_w(font, dummy)

    # ── pre-compute word positions ────────────────────────────────────────
    # We need positions to draw the box behind the active word BEFORE drawing text
    # Compute ONE fixed reference bbox from "Ag" — covers full ascender + descender range.
    # Using this for ALL box y-bounds means the box height is identical for every word,
    # so it never jumps vertically as different words are highlighted.
    ref_bb  = dummy.textbbox((0, 0), "Ag", font=font)
    ref_y0  = ref_bb[1]   # consistent top bearing
    ref_y1  = ref_bb[3]   # consistent bottom (includes descender space)

    # (draw_x, draw_y, word_bb) — word_bb used for x bounds only.
    word_positions: list[tuple[int, int, tuple]] = []
    word_counter = 0
    cur_y = strip_y + padding

    for line_words in lines:
        line_text = " ".join(line_words)
        line_bb  = dummy.textbbox((0, 0), line_text, font=font)
        cx       = (VIDEO_W - (line_bb[2] - line_bb[0])) // 2 - line_bb[0]
        for wi, word in enumerate(line_words):
            word_bb = dummy.textbbox((0, 0), word, font=font)
            word_positions.append((cx, cur_y, word_bb))
            cx += (word_bb[2] - word_bb[0]) + (sp_w if wi < len(line_words) - 1 else 0)
            word_counter += 1
        cur_y += line_h + line_gap

    # ── draw the highlight box behind active word ─────────────────────────
    if active_word_idx < len(word_positions):
        wx, wy, wbb = word_positions[active_word_idx]
        # x bounds: use per-word bbox (accurate horizontal fit)
        gx0 = wx + wbb[0]
        gx1 = wx + wbb[2]
        # y bounds: use the FIXED reference bbox (consistent height across all words)
        gy0 = wy + ref_y0
        gy1 = wy + ref_y1
        box_layer = Image.new("RGBA", (VIDEO_W, VIDEO_H), (0, 0, 0, 0))
        box_draw  = ImageDraw.Draw(box_layer)
        _rounded_rect(
            box_draw,
            (
                gx0 - _BOX_PAD_X,
                gy0 - _BOX_PAD_Y,
                gx1 + _BOX_PAD_X,
                gy1 + _BOX_PAD_Y,
            ),
            radius=_BOX_RADIUS,
            fill=(*box_color, int(box_opacity * 255)),
        )
        canvas = Image.alpha_composite(canvas, box_layer)

    # ── shadow pass (only for visible words) ─────────────────────────────
    if shadow_enabled:
        sh = Image.new("RGBA", (VIDEO_W, VIDEO_H), (0, 0, 0, 0))
        sh_draw = ImageDraw.Draw(sh)
        for gi, (wx, wy, _wbb) in enumerate(word_positions):
            if gi > active_word_idx:
                continue   # not yet revealed
            sh_draw.text(
                (wx + shadow_offset[0], wy + shadow_offset[1]),
                lines[_global_to_line(gi, lines)][_global_to_word(gi, lines)],
                font=font, fill=(*shadow_color, 160),
            )
        if shadow_blur > 0:
            sh = sh.filter(ImageFilter.GaussianBlur(radius=shadow_blur))
        canvas = Image.alpha_composite(canvas, sh)

    # ── text pass ────────────────────────────────────────────────────────
    txt = Image.new("RGBA", (VIDEO_W, VIDEO_H), (0, 0, 0, 0))
    td  = ImageDraw.Draw(txt)
    gi  = 0
    for li, line_words in enumerate(lines):
        for wi, word in enumerate(line_words):
            if gi > active_word_idx:
                gi += 1
                continue   # not revealed yet — skip entirely
            wx, wy, _wbb = word_positions[gi]
            if stroke_width > 0:
                td.text((wx, wy), word, font=font,
                        fill=(*text_color, 255),
                        stroke_width=stroke_width,
                        stroke_fill=(*stroke_color, 255))
            td.text((wx, wy), word, font=font, fill=(*text_color, 255))
            gi += 1

    canvas = Image.alpha_composite(canvas, txt)
    return np.array(canvas)


def _global_to_line(gi: int, lines: list[list[str]]) -> int:
    c = 0
    for li, line in enumerate(lines):
        if c + len(line) > gi:
            return li
        c += len(line)
    return len(lines) - 1


def _global_to_word(gi: int, lines: list[list[str]]) -> int:
    c = 0
    for line in lines:
        if c + len(line) > gi:
            return gi - c
        c += len(line)
    return 0


# ---------------------------------------------------------------------------
# Blank frame
# ---------------------------------------------------------------------------

_TRANSPARENT: np.ndarray | None = None

def _blank() -> np.ndarray:
    global _TRANSPARENT
    if _TRANSPARENT is None:
        _TRANSPARENT = np.zeros((VIDEO_H, VIDEO_W, 4), dtype=np.uint8)
    return _TRANSPARENT


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def create_subtitle_clip(
    chunks: list[SubtitleChunk],
    total_duration: float,
    font_size: int           = STORY_SUBTITLE_FONT_SIZE,
    font_path: str | None    = None,
    text_color: tuple        = STORY_SUBTITLE_TEXT_COLOR,
    highlight_color: tuple   = STORY_SUBTITLE_HIGHLIGHT,
    box_opacity: float       = STORY_SUBTITLE_BOX_OPACITY,
    bg_color: tuple          = STORY_SUBTITLE_BG_COLOR,
    bg_opacity: float        = STORY_SUBTITLE_BG_OPACITY,
    padding: int             = STORY_SUBTITLE_PADDING,
    margin: int              = STORY_SUBTITLE_MARGIN,
    position: str            = STORY_SUBTITLE_POSITION,
    stroke_width: int        = STORY_SUBTITLE_STROKE_W,
    stroke_color: tuple      = STORY_SUBTITLE_STROKE_COLOR,
    shadow_enabled: bool     = STORY_SUBTITLE_SHADOW,
    shadow_color: tuple      = STORY_SUBTITLE_SHADOW_COLOR,
    shadow_offset: tuple     = STORY_SUBTITLE_SHADOW_OFF,
    shadow_blur: int         = STORY_SUBTITLE_SHADOW_BLUR,
) -> ImageClip:
    """
    Build a word-reveal + box-highlight subtitle VideoClip.

    Each word appears as it is spoken. A coloured rounded rectangle is
    drawn behind the current word. Already-spoken words remain visible.
    The strip is vertically centred (position="center") by default.

    Parameters
    ----------
    chunks          : from tts.generate_tts()
    total_duration  : total story duration in seconds
    highlight_color : box colour (default: yellow)
    position        : "center" (default) or "bottom"
    """
    if not chunks:
        raise SubtitleError("chunks list is empty.")
    if total_duration <= 0:
        raise SubtitleError(f"total_duration must be > 0, got: {total_duration}")
    if position not in ("center", "bottom"):
        raise SubtitleError(f"position must be 'center' or 'bottom', got: {position!r}")

    font  = _load_font(font_size, font_path)
    dummy = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    max_w = VIDEO_W - padding * 4

    render_kw = dict(
        font=font, text_color=text_color, box_color=highlight_color,
        box_opacity=box_opacity,
        bg_color=bg_color, bg_opacity=bg_opacity,
        padding=padding, margin=margin, position=position,
        stroke_width=stroke_width, stroke_color=stroke_color,
        shadow_enabled=shadow_enabled, shadow_color=shadow_color,
        shadow_offset=shadow_offset, shadow_blur=shadow_blur,
        dummy=dummy,
    )

    log.info(f"Building subtitle clip  ({len(chunks)} sentences  {total_duration:.1f}s  pos={position})")

    segments: list[ImageClip]          = []
    frame_cache: dict[tuple, np.ndarray] = {}
    cursor      = 0.0
    total_words = 0

    for chunk in chunks:
        gap = chunk.start - cursor
        if gap > 0.005:
            segments.append(ImageClip(_blank().copy(), duration=gap).with_position((0, 0)))

        words = chunk.text.split()
        if not words:
            cursor = chunk.end
            continue

        lines        = _wrap_words(words, font, max_w, dummy)
        word_timings = _estimate_word_timings(words, chunk.start, chunk.end)

        for gi, (word, w_start, w_end) in enumerate(word_timings):
            w_dur     = max(0.04, w_end - w_start)
            cache_key = (chunk.text, gi)
            if cache_key not in frame_cache:
                frame_cache[cache_key] = _render_word_frame(
                    lines=lines, active_word_idx=gi, **render_kw
                )
            segments.append(
                ImageClip(frame_cache[cache_key], duration=w_dur).with_position((0, 0))
            )

        total_words += len(words)
        cursor = chunk.end

    tail = total_duration - cursor
    if tail > 0.005:
        segments.append(ImageClip(_blank().copy(), duration=tail).with_position((0, 0)))

    result = segments[0] if len(segments) == 1 else concatenate_videoclips(segments)
    result = result.with_duration(total_duration)

    log.info(f"Subtitle clip ready  {total_words} words  {len(frame_cache)} unique frames  ✓")
    return result
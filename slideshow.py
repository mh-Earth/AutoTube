"""
slideshow.py  —  Pillow + MoviePy v2
Builds a meme slideshow VideoClip for the top panel in split-layout mode.

Performance notes
-----------------
MoviePy's VideoClip(make_frame) invokes a Python callback for EVERY frame
during export (~24 calls/sec × duration). Instead we pre-bake all crossfade
blends into discrete numpy arrays and store them as ImageClip objects so
MoviePy only copies pre-computed memory during export — no Python math at
render time.

For a 30 s slideshow the total number of distinct frames is tiny:
  n_slides × (1 still + ~7 transition frames) ≈ tens of arrays,
  not thousands of per-frame callbacks.
"""

import math
from pathlib import Path

import numpy as np
from PIL import Image
from moviepy import ImageClip, concatenate_videoclips

from config import (
    SPLIT_PANEL_W, SPLIT_PANEL_H,
    SPLIT_TOP_X, SPLIT_TOP_Y,
    SLIDE_DURATION, SLIDE_TRANSITION,
    SPLIT_RENDER_FPS,
)
from overlay import _apply_brightness, _apply_border
from utils import get_logger

log = get_logger(__name__)


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class SlideshowError(Exception):
    """Base exception for slideshow errors."""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _render_meme_to_panel(
    image_path: str,
    panel_w: int,
    panel_h: int,
    brightness: float,
    border_width: int,
    border_color: tuple,
    border_radius: int,
) -> np.ndarray:
    """Load meme, apply effects, center on panel-sized black canvas → RGB array."""
    img = Image.open(image_path).convert("RGBA")
    src_w, src_h = img.size

    # Scale to fill panel width; fall back to height if overflow
    scale_w = panel_w / src_w
    new_w, new_h = int(src_w * scale_w), int(src_h * scale_w)
    if new_h > panel_h:
        scale_h = panel_h / src_h
        new_w, new_h = int(src_w * scale_h), int(src_h * scale_h)
    img = img.resize((new_w, new_h), Image.LANCZOS)

    img = _apply_brightness(img, brightness)
    img = _apply_border(img, border_width, border_color, border_radius)

    canvas = Image.new("RGB", (panel_w, panel_h), (0, 0, 0))
    x = (panel_w - img.width)  // 2
    y = (panel_h - img.height) // 2
    canvas.paste(img, (x, y), img if img.mode == "RGBA" else img.convert("RGBA"))
    return np.array(canvas)


def _bake_crossfade(
    frame_a: np.ndarray,
    frame_b: np.ndarray,
    duration: float,
    fps: int,
) -> list[tuple[np.ndarray, float]]:
    """
    Pre-compute blend frames as a list of (array, frame_duration) tuples.
    These become individual ImageClips — no Python callbacks at render time.
    """
    n_frames = max(2, round(duration * fps))
    frame_dur = duration / n_frames
    a = frame_a.astype(np.float32)
    b = frame_b.astype(np.float32)
    result = []
    for i in range(n_frames):
        alpha = i / (n_frames - 1)
        blended = np.clip(a * (1 - alpha) + b * alpha, 0, 255).astype(np.uint8)
        result.append((blended, frame_dur))
    return result


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def create_meme_slideshow(
    image_paths: list[str],
    total_duration: float,
    slide_duration: float      = SLIDE_DURATION,
    transition_duration: float = SLIDE_TRANSITION,
    panel_w: int               = SPLIT_PANEL_W,
    panel_h: int               = SPLIT_PANEL_H,
    panel_x: int               = SPLIT_TOP_X,
    panel_y: int               = SPLIT_TOP_Y,
    fps: int                   = SPLIT_RENDER_FPS,
    brightness: float          = 1.0,
    border_width: int          = 0,
    border_color: tuple        = (255, 255, 255),
    border_radius: int         = 0,
):
    """
    Build a slideshow clip from a list of meme image paths.

    Parameters
    ----------
    image_paths        : ordered list of meme image file paths
    total_duration     : total length the slideshow must fill (seconds)
    slide_duration     : how long each meme is displayed (seconds)
    transition_duration: cross-fade duration between slides (0 = hard cut)
    panel_w / panel_h  : dimensions of the top panel
    panel_x / panel_y  : position of the panel on the full canvas
    fps                : render fps used for baking transition frames
    brightness         : meme brightness multiplier
    border_width       : border around each meme in px (0 = none)
    border_color       : RGB border color
    border_radius      : corner rounding in px

    Returns
    -------
    A concatenated ImageClip-based VideoClip positioned at (panel_x, panel_y).
    """
    if not image_paths:
        raise SlideshowError("image_paths must not be empty.")
    if total_duration <= 0:
        raise SlideshowError(f"total_duration must be positive, got {total_duration!r}")
    if slide_duration <= 0:
        raise SlideshowError(f"slide_duration must be positive, got {slide_duration!r}")

    td = min(transition_duration, slide_duration * 0.4)

    # How many slides do we need? Loop if fewer memes available.
    n_needed = max(1, math.ceil(total_duration / slide_duration))
    looped: list[str] = []
    while len(looped) < n_needed:
        looped.extend(image_paths)
    looped = looped[:n_needed]

    log.info(
        f"Slideshow : {len(image_paths)} meme(s) → {n_needed} slide(s)"
        f"  ×{slide_duration}s  total={total_duration:.1f}s"
        + (f"  fade={td:.2f}s" if td > 0 else "  hard-cut")
    )

    # --- Pre-render all meme frames (PIL → numpy, once) ---
    frames: list[np.ndarray] = []
    for i, path in enumerate(looped):
        try:
            f = _render_meme_to_panel(
                path, panel_w, panel_h,
                brightness, border_width, border_color, border_radius,
            )
            frames.append(f)
            log.info(f"  Slide {i+1}/{n_needed} : {Path(path).name}")
        except Exception as exc:
            raise SlideshowError(f"Slide {i+1} failed ('{path}'): {exc}") from exc

    # --- Build clip list from pre-baked arrays only (no VideoClip callbacks) ---
    visible_dur = max(0.05, slide_duration - td)
    clips = []

    for i, frame in enumerate(frames):
        clips.append(ImageClip(frame).with_duration(visible_dur))

        if td > 0 and i < len(frames) - 1:
            for arr, fdur in _bake_crossfade(frame, frames[i + 1], td, fps):
                clips.append(ImageClip(arr).with_duration(fdur))

    slideshow = concatenate_videoclips(clips)

    # Trim or pad to exact total_duration
    if slideshow.duration > total_duration:
        slideshow = slideshow.subclipped(0, total_duration)
    elif slideshow.duration < total_duration:
        pad_dur = total_duration - slideshow.duration
        clips.append(ImageClip(frames[-1]).with_duration(pad_dur))
        slideshow = concatenate_videoclips(clips)

    slideshow = slideshow.with_position((panel_x, panel_y))
    log.info(f"Slideshow ready  ({slideshow.duration:.1f}s  {panel_w}×{panel_h}) ✓")
    return slideshow
"""
overlay.py  —  MoviePy v2 + Pillow
Loads a meme image, resizes it to fit the canvas,
and returns an ImageClip positioned in the center of the frame.
"""

from pathlib import Path

from moviepy import ImageClip
from PIL import Image, UnidentifiedImageError

from config import VIDEO_W, VIDEO_H, MEME_SCALE, MEME_IMAGE_EXTENSIONS
from utils import get_logger, validate_file

log = get_logger(__name__)


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class OverlayError(Exception):
    """Base exception for meme overlay errors."""

class MemeImageNotFoundError(OverlayError):
    """Image file does not exist."""

class MemeImageLoadError(OverlayError):
    """Image file exists but cannot be opened."""

class InvalidDurationError(OverlayError):
    """Duration value is invalid."""


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _validate_image(image_path: str) -> Path:
    try:
        return validate_file(image_path, MEME_IMAGE_EXTENSIONS)
    except FileNotFoundError as exc:
        raise MemeImageNotFoundError(str(exc)) from exc
    except ValueError as exc:
        raise MemeImageLoadError(str(exc)) from exc


def _open_and_resize(image_path: Path, scale: float) -> Image.Image:
    """
    Open the image and resize it so it fills as much of the canvas as possible:
    - Width is always scaled to VIDEO_W * scale
    - Height is capped at VIDEO_H * scale to avoid overflowing vertically
    - Aspect ratio is always preserved
    This means wide memes fill the width, square/tall memes also fill the width
    (unless doing so would make them taller than the canvas).
    """
    try:
        img = Image.open(image_path).convert("RGBA")
    except UnidentifiedImageError as exc:
        raise MemeImageLoadError(
            f"Cannot read image '{image_path.name}'. "
            f"File may be corrupt or in an unsupported format."
        ) from exc
    except OSError as exc:
        raise MemeImageLoadError(
            f"Could not open '{image_path.name}': {exc}"
        ) from exc

    src_w, src_h = img.size
    max_w = int(VIDEO_W * scale)
    max_h = int(VIDEO_H * scale)

    # Scale so width fills max_w, then check if height overflows
    scale_by_w = max_w / src_w
    new_w = max_w
    new_h = int(src_h * scale_by_w)

    # If height overflows, scale down to fit height instead
    if new_h > max_h:
        scale_by_h = max_h / src_h
        new_w = int(src_w * scale_by_h)
        new_h = max_h

    img = img.resize((new_w, new_h), Image.LANCZOS)
    log.info(f"Meme image : {image_path.name}  ({src_w}×{src_h})  →  {new_w}×{new_h}px")
    return img


def _center_position(img_w: int, img_h: int) -> tuple[int, int]:
    """Return (x, y) so the image is centered on the VIDEO canvas."""
    x = (VIDEO_W - img_w) // 2
    y = (VIDEO_H - img_h) // 2
    return x, y


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def create_meme_overlay(
    image_path: str,
    duration: float,
    scale: float = MEME_SCALE,
) -> ImageClip:
    """
    Build a centered meme ImageClip ready to composite over the background.

    Parameters
    ----------
    image_path : path to the meme image (jpg, png, gif, webp)
    duration   : how long the overlay should be visible (seconds)
    scale      : fraction of video width the meme may occupy (default 0.85)

    Returns
    -------
    An ImageClip with position set to center of the 1080×1920 canvas.
    """
    if not isinstance(duration, (int, float)) or duration <= 0:
        raise InvalidDurationError(
            f"duration must be a positive number, got: {duration!r}"
        )

    if not (0 < scale <= 1.0):
        raise OverlayError(f"scale must be between 0 and 1, got: {scale!r}")

    path = _validate_image(image_path)
    img  = _open_and_resize(path, scale)

    x, y = _center_position(img.width, img.height)
    log.info(f"Meme position : ({x}, {y})  on {VIDEO_W}×{VIDEO_H} canvas")

    try:
        clip = (
            ImageClip(image_path)          # MoviePy v2 accepts a file path
            .resized((img.width, img.height))
            .with_duration(duration)
            .with_position((x, y))
        )
    except Exception as exc:
        raise OverlayError(
            f"Failed to create ImageClip from '{path.name}': {exc}"
        ) from exc

    log.info(f"Meme overlay ready  ({duration:.1f}s) ✓")
    return clip
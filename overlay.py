"""
overlay.py  —  MoviePy v2 + Pillow
Loads a meme image, applies visual effects (brightness, border),
resizes it to fit the canvas, and returns a centered ImageClip.

Supported meme effects:
  - Brightness adjustment
  - Border (solid color, adjustable width + corner radius)
"""

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, UnidentifiedImageError
from moviepy import ImageClip

from config import (
    VIDEO_W, VIDEO_H,
    MEME_SCALE, MEME_IMAGE_EXTENSIONS,
    MEME_BRIGHTNESS,
    MEME_BORDER_WIDTH, MEME_BORDER_COLOR, MEME_BORDER_RADIUS,
)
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
    """Open and resize meme to fill as much canvas width as possible."""
    try:
        img = Image.open(image_path).convert("RGBA")
    except UnidentifiedImageError as exc:
        raise MemeImageLoadError(
            f"Cannot read '{image_path.name}' — corrupt or unsupported format."
        ) from exc
    except OSError as exc:
        raise MemeImageLoadError(f"Could not open '{image_path.name}': {exc}") from exc

    src_w, src_h = img.size
    max_w = int(VIDEO_W * scale)
    max_h = int(VIDEO_H * scale)

    scale_by_w = max_w / src_w
    new_w, new_h = max_w, int(src_h * scale_by_w)

    if new_h > max_h:
        scale_by_h = max_h / src_h
        new_w = int(src_w * scale_by_h)
        new_h = max_h

    img = img.resize((new_w, new_h), Image.LANCZOS)
    log.info(f"Meme resized : ({src_w}x{src_h}) -> ({new_w}x{new_h})")
    return img


def _apply_brightness(img: Image.Image, brightness: float) -> Image.Image:
    """Adjust image brightness. 1.0 = original, 0.5 = half, 1.5 = brighter."""
    if brightness == 1.0:
        return img
    # Enhance only RGB channels, preserve alpha
    rgb  = img.convert("RGB")
    rgb  = ImageEnhance.Brightness(rgb).enhance(brightness)
    result = rgb.convert("RGBA")
    result.putalpha(img.getchannel("A"))
    log.info(f"Meme brightness : {brightness}")
    return result


def _apply_border(
    img: Image.Image,
    border_width: int,
    border_color: tuple,
    border_radius: int,
) -> Image.Image:
    """
    Add a solid-color border around the meme image.
    Supports rounded corners via border_radius.
    Returns a new image with the border included (larger than input).
    """
    if border_width <= 0:
        return img

    w, h   = img.size
    new_w  = w + border_width * 2
    new_h  = h + border_width * 2

    # Canvas for the bordered image (fully transparent)
    bordered = Image.new("RGBA", (new_w, new_h), (0, 0, 0, 0))

    if border_radius > 0:
        # Draw rounded rectangle as the border fill
        border_layer = Image.new("RGBA", (new_w, new_h), (0, 0, 0, 0))
        bdraw = ImageDraw.Draw(border_layer)
        bdraw.rounded_rectangle(
            [0, 0, new_w - 1, new_h - 1],
            radius=border_radius + border_width,
            fill=(*border_color, 255),
        )
        # Cut out inner area (where the meme sits)
        inner_layer = Image.new("RGBA", (new_w, new_h), (0, 0, 0, 0))
        idraw = ImageDraw.Draw(inner_layer)
        idraw.rounded_rectangle(
            [border_width, border_width, new_w - border_width - 1, new_h - border_width - 1],
            radius=border_radius,
            fill=(0, 0, 0, 255),
        )
        # Subtract inner from border using alpha
        border_layer = Image.composite(
            Image.new("RGBA", (new_w, new_h), (0, 0, 0, 0)),
            border_layer,
            inner_layer.getchannel("A"),
        )
        bordered = Image.alpha_composite(bordered, border_layer)

        # Paste meme clipped to rounded rect
        meme_layer = Image.new("RGBA", (new_w, new_h), (0, 0, 0, 0))
        mask = Image.new("L", (w, h), 0)
        mdraw = ImageDraw.Draw(mask)
        mdraw.rounded_rectangle([0, 0, w - 1, h - 1], radius=border_radius, fill=255)
        meme_layer.paste(img, (border_width, border_width), mask)
        bordered = Image.alpha_composite(bordered, meme_layer)
    else:
        # Sharp corners — simple paste
        bdraw = ImageDraw.Draw(bordered)
        bdraw.rectangle([0, 0, new_w - 1, new_h - 1], fill=(*border_color, 255))
        bordered.paste(img, (border_width, border_width), img)

    log.info(f"Meme border : {border_width}px  color={border_color}  radius={border_radius}px")
    return bordered


def _center_position(img_w: int, img_h: int) -> tuple[int, int]:
    return (VIDEO_W - img_w) // 2, (VIDEO_H - img_h) // 2


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def create_meme_overlay(
    image_path: str,
    duration: float,
    scale: float        = MEME_SCALE,
    brightness: float   = MEME_BRIGHTNESS,
    border_width: int   = MEME_BORDER_WIDTH,
    border_color: tuple = MEME_BORDER_COLOR,
    border_radius: int  = MEME_BORDER_RADIUS,
) -> ImageClip:
    """
    Build a centered meme ImageClip with optional visual effects.

    Parameters
    ----------
    image_path    : path to the meme image (jpg, png, webp, gif)
    duration      : clip length in seconds
    scale         : fraction of canvas width the meme may occupy
    brightness    : 1.0 = original, <1.0 = darker, >1.0 = brighter
    border_width  : border thickness in pixels (0 = no border)
    border_color  : RGB tuple for border color
    border_radius : corner rounding in pixels (0 = sharp corners)

    Returns
    -------
    An ImageClip centered on the 1080x1920 canvas.
    """
    if not isinstance(duration, (int, float)) or duration <= 0:
        raise InvalidDurationError(f"duration must be positive, got: {duration!r}")
    if not (0 < scale <= 1.0):
        raise OverlayError(f"scale must be 0-1, got: {scale!r}")

    path = _validate_image(image_path)
    img  = _open_and_resize(path, scale)
    img  = _apply_brightness(img, brightness)
    img  = _apply_border(img, border_width, border_color, border_radius)

    x, y = _center_position(img.width, img.height)
    log.info(f"Meme position : ({x}, {y})  on {VIDEO_W}x{VIDEO_H} canvas")

    try:
        arr  = np.array(img)
        clip = (
            ImageClip(arr)
            .with_duration(duration)
            .with_position((x, y))
        )
    except Exception as exc:
        raise OverlayError(f"Failed to create ImageClip: {exc}") from exc

    log.info(f"Meme overlay ready  ({duration:.1f}s) ✓")
    return clip

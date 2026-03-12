"""
test_text_overlay.py — rendering tests for text_overlay.py

Checks:
  - Output canvas is always VIDEO_W × VIDEO_H
  - Strip mode only darkens a band, not the whole frame
  - Descenders (g j p q y) are never clipped
  - top/bottom positions land in the correct half of the canvas
  - left/right positions put content on the correct edge only
  - Text effects (shadow, stroke, blur, opacity) all produce different pixels
  - Emoji doesn't crash and produces visible output
  - Invalid inputs raise the correct exceptions
"""

import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from config import VIDEO_W, VIDEO_H
from text_overlay import (
    _build_overlay_image,
    create_text_overlay,
    TextOverlayError,
    InvalidTextError,
    InvalidOpacityError,
)

# ── helpers ────────────────────────────────────────────────────────────────

_DEFAULTS = dict(
    font_size=52,
    font_path=None,
    opacity=0.7,
    overlay_color=(0, 0, 0),
    overlay_mode="strip",
    text_color=(255, 255, 255),
    padding=40,
    margin=80,
    shadow_enabled=False,
    shadow_color=(0, 0, 0),
    shadow_offset=(0, 0),
    shadow_blur=0,
    text_blur_radius=0,
    stroke_width=0,
    stroke_color=(0, 0, 0),
)


def build(text="Test text", position="bottom", **overrides) -> Image.Image:
    return _build_overlay_image(text=text, position=position, **{**_DEFAULTS, **overrides})


def visible_rows(img: Image.Image) -> np.ndarray:
    """Row indices (y) that have any non-transparent pixel."""
    alpha = np.array(img)[:, :, 3]
    return np.where(alpha.max(axis=1) > 10)[0]


def visible_cols(img: Image.Image) -> np.ndarray:
    """Column indices (x) that have any non-transparent pixel."""
    alpha = np.array(img)[:, :, 3]
    return np.where(alpha.max(axis=0) > 10)[0]


# ── canvas dimensions ──────────────────────────────────────────────────────

class TestCanvasSize:
    @pytest.mark.parametrize("pos", ["top", "bottom", "left", "right"])
    def test_strip_mode_size(self, pos):
        assert build(position=pos).size == (VIDEO_W, VIDEO_H)

    @pytest.mark.parametrize("pos", ["top", "bottom"])
    def test_full_mode_size(self, pos):
        assert build(position=pos, overlay_mode="full").size == (VIDEO_W, VIDEO_H)


# ── strip vs full mode ─────────────────────────────────────────────────────

class TestOverlayMode:
    def test_strip_is_narrow(self):
        img = build(position="bottom", overlay_mode="strip")
        assert len(visible_rows(img)) < VIDEO_H // 2

    def test_full_covers_entire_canvas(self):
        img = build(position="bottom", overlay_mode="full")
        # Every pixel has non-zero alpha (full semi-transparent overlay)
        assert np.array(img)[:, :, 3].min() > 0

    def test_strip_top_lands_in_upper_half(self):
        img = build(position="top", overlay_mode="strip")
        first_row = int(visible_rows(img)[0])
        assert first_row < VIDEO_H // 2, \
            f"Top strip starts at row {first_row}, expected < {VIDEO_H // 2}"

    def test_strip_bottom_lands_in_lower_half(self):
        img = build(position="bottom", overlay_mode="strip")
        last_row = int(visible_rows(img)[-1])
        assert last_row > VIDEO_H // 2, \
            f"Bottom strip ends at row {last_row}, expected > {VIDEO_H // 2}"


# ── descender clipping ─────────────────────────────────────────────────────

class TestDescenderClipping:
    DESCENDER_TEXTS = [
        "gaming grind jpg",
        "gypsy jungle frog",
        "happy puppy jumping",
        "playing games daily",
    ]

    @pytest.mark.parametrize("text", DESCENDER_TEXTS)
    def test_bottom_content_does_not_reach_canvas_edge(self, text):
        img = build(text=text, position="bottom", overlay_mode="strip")
        rows = visible_rows(img)
        assert len(rows) > 0, "No visible content at all"
        # The strip must end before the absolute canvas bottom edge
        assert rows[-1] < VIDEO_H - 1, \
            f"Descender clipped — strip reaches canvas edge for '{text}'"

    def test_strip_height_same_with_and_without_descenders(self):
        """
        A line of all descenders (ggggg) and all ascenders (AAAAA) should
        produce strips of the same height — confirming getmetrics() is used
        rather than the per-character bbox.
        """
        rows_g = visible_rows(build("ggggg", position="bottom", overlay_mode="strip"))
        rows_A = visible_rows(build("AAAAA", position="bottom", overlay_mode="strip"))
        h_g = int(rows_g[-1]) - int(rows_g[0])
        h_A = int(rows_A[-1]) - int(rows_A[0])
        assert abs(h_g - h_A) <= 6, \
            f"Strip height mismatch: 'ggggg'={h_g}px vs 'AAAAA'={h_A}px"


# ── vertical positions (left / right) ─────────────────────────────────────

class TestVerticalPositions:
    def test_left_content_only_on_left_half(self):
        img = build("Subscribe", position="left")
        alpha = np.array(img)[:, :, 3]
        assert alpha[:, : VIDEO_W // 2].max() > 10, "No content on left side"
        assert alpha[:, VIDEO_W // 2 :].max() < 10, "Content leaked to right side"

    def test_right_content_only_on_right_half(self):
        img = build("Subscribe", position="right")
        alpha = np.array(img)[:, :, 3]
        assert alpha[:, VIDEO_W // 2 :].max() > 10, "No content on right side"
        assert alpha[:, : VIDEO_W // 2].max() < 10, "Content leaked to left side"

    def test_left_not_empty(self):
        img = build("Follow 🔔", position="left")
        assert np.array(img)[:, :, 3].max() > 0

    def test_right_not_empty(self):
        img = build("Follow 🔔", position="right")
        assert np.array(img)[:, :, 3].max() > 0


# ── text effects ───────────────────────────────────────────────────────────

class TestTextEffects:
    def test_shadow_changes_pixels(self):
        a = np.array(build("Shadow test", shadow_enabled=False))
        b = np.array(build("Shadow test", shadow_enabled=True,
                           shadow_offset=(6, 6), shadow_blur=0))
        assert not np.array_equal(a, b)

    def test_stroke_changes_pixels(self):
        a = np.array(build("Stroke test", stroke_width=0))
        b = np.array(build("Stroke test", stroke_width=4))
        assert not np.array_equal(a, b)

    def test_blur_changes_pixels(self):
        a = np.array(build("Blur test", text_blur_radius=0))
        b = np.array(build("Blur test", text_blur_radius=6))
        assert not np.array_equal(a, b)

    def test_opacity_affects_alpha_in_full_mode(self):
        lo = np.array(build(opacity=0.1, overlay_mode="full"))[:, :, 3].mean()
        hi = np.array(build(opacity=0.9, overlay_mode="full"))[:, :, 3].mean()
        assert hi > lo

    def test_text_color_affects_output(self):
        white = np.array(build(text_color=(255, 255, 255)))
        red   = np.array(build(text_color=(255, 0, 0)))
        assert not np.array_equal(white, red)


# ── emoji rendering ────────────────────────────────────────────────────────

class TestEmojiRendering:
    def test_emoji_only_does_not_crash(self):
        img = build("😂🔥💀")
        assert img.size == (VIDEO_W, VIDEO_H)

    def test_mixed_emoji_text_has_visible_pixels(self):
        img = build("Follow for more! 😂🔥")
        assert np.array(img)[:, :, 3].max() > 0

    def test_emoji_different_from_plain_text(self):
        plain = np.array(build("Follow for more!"))
        emoji = np.array(build("Follow for more! 😂🔥"))
        assert not np.array_equal(plain, emoji)


# ── invalid inputs ─────────────────────────────────────────────────────────

class TestInvalidInputs:
    def test_empty_text_raises(self):
        with pytest.raises(InvalidTextError):
            create_text_overlay("", duration=5.0)

    def test_whitespace_only_raises(self):
        with pytest.raises(InvalidTextError):
            create_text_overlay("   ", duration=5.0)

    def test_zero_duration_raises(self):
        with pytest.raises(TextOverlayError):
            create_text_overlay("hello", duration=0)

    def test_negative_duration_raises(self):
        with pytest.raises(TextOverlayError):
            create_text_overlay("hello", duration=-5)

    def test_opacity_above_1_raises(self):
        with pytest.raises(InvalidOpacityError):
            create_text_overlay("hello", duration=5, opacity=1.5)

    def test_opacity_below_0_raises(self):
        with pytest.raises(InvalidOpacityError):
            create_text_overlay("hello", duration=5, opacity=-0.1)

    def test_invalid_position_raises(self):
        with pytest.raises(TextOverlayError):
            create_text_overlay("hello", duration=5, position="diagonal")

    def test_invalid_overlay_mode_raises(self):
        with pytest.raises(TextOverlayError):
            create_text_overlay("hello", duration=5, overlay_mode="blurry")

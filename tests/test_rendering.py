"""
test_rendering.py — Pillow-level rendering tests.

Covers (no video export, no MoviePy needed):
  overlay  : _open_and_resize, _apply_brightness, _apply_border
  slideshow: _render_meme_to_panel, _bake_crossfade
  gameplay : _crop_to_fill geometry (via FakeClip)
"""

import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from config import (
    VIDEO_W, VIDEO_H,
    SPLIT_PANEL_W, SPLIT_PANEL_H,
)
from overlay import (
    _open_and_resize,
    _apply_brightness,
    _apply_border,
)
from slideshow import (
    _render_meme_to_panel,
    _bake_crossfade,
)


# ── _open_and_resize ───────────────────────────────────────────────────────

class TestOpenAndResize:
    def test_square_fits_canvas(self, png_square):
        img = _open_and_resize(str(png_square), scale=0.85)
        assert img.width <= VIDEO_W and img.height <= VIDEO_H

    def test_wide_fits_canvas(self, png_wide):
        img = _open_and_resize(str(png_wide), scale=0.85)
        assert img.width <= VIDEO_W and img.height <= VIDEO_H

    def test_tall_fits_canvas(self, png_tall):
        img = _open_and_resize(str(png_tall), scale=0.85)
        assert img.width <= VIDEO_W and img.height <= VIDEO_H

    def test_larger_scale_gives_larger_image(self, png_square):
        small = _open_and_resize(str(png_square), scale=0.4)
        large = _open_and_resize(str(png_square), scale=0.9)
        assert large.width > small.width

    def test_output_is_rgba(self, png_square):
        img = _open_and_resize(str(png_square), scale=0.85)
        assert img.mode == "RGBA"

    def test_rgba_source_preserved(self, png_rgba):
        img = _open_and_resize(str(png_rgba), scale=0.85)
        assert img.mode == "RGBA"


# ── _apply_brightness ──────────────────────────────────────────────────────

class TestApplyBrightness:
    def _mean_rgb(self, img: Image.Image) -> float:
        return float(np.array(img.convert("RGB")).mean())

    def test_brightness_1_unchanged(self, png_square):
        orig = Image.open(png_square).convert("RGBA")
        result = _apply_brightness(orig.copy(), 1.0)
        np.testing.assert_array_equal(np.array(orig), np.array(result))

    def test_brightness_above_1_is_brighter(self, png_square):
        orig = Image.open(png_square).convert("RGBA")
        assert self._mean_rgb(_apply_brightness(orig.copy(), 1.5)) > self._mean_rgb(orig)

    def test_brightness_below_1_is_darker(self, png_square):
        orig = Image.open(png_square).convert("RGBA")
        assert self._mean_rgb(_apply_brightness(orig.copy(), 0.4)) < self._mean_rgb(orig)

    def test_alpha_channel_untouched(self, png_rgba):
        orig = Image.open(png_rgba).convert("RGBA")
        result = _apply_brightness(orig.copy(), 1.8)
        np.testing.assert_array_equal(
            np.array(orig)[:, :, 3],
            np.array(result)[:, :, 3],
        )

    def test_output_stays_uint8(self, png_square):
        orig = Image.open(png_square).convert("RGBA")
        result = _apply_brightness(orig.copy(), 2.0)
        assert np.array(result).dtype == np.uint8
        assert np.array(result).max() <= 255


# ── _apply_border ──────────────────────────────────────────────────────────

class TestApplyBorder:
    def test_zero_border_same_size(self, png_square):
        orig = Image.open(png_square).convert("RGBA")
        result = _apply_border(orig.copy(), border_width=0,
                               border_color=(255, 255, 255), border_radius=0)
        assert result.size == orig.size

    def test_border_expands_dimensions(self, png_square):
        orig = Image.open(png_square).convert("RGBA")
        bw = 12
        result = _apply_border(orig.copy(), border_width=bw,
                               border_color=(255, 255, 255), border_radius=0)
        assert result.width  == orig.width  + bw * 2
        assert result.height == orig.height + bw * 2

    def test_border_color_visible_on_edge(self, png_square):
        orig = Image.open(png_square).convert("RGBA")
        color = (255, 0, 128)
        result = _apply_border(orig.copy(), border_width=10,
                               border_color=color, border_radius=0)
        arr = np.array(result)
        # Top-left corner pixel should be the border color
        assert tuple(arr[2, 2, :3]) == color

    def test_rounded_border_no_crash(self, png_square):
        orig = Image.open(png_square).convert("RGBA")
        result = _apply_border(orig.copy(), border_width=8,
                               border_color=(255, 255, 255), border_radius=20)
        assert result.width == orig.width + 16

    def test_output_is_rgba(self, png_square):
        orig = Image.open(png_square).convert("RGBA")
        result = _apply_border(orig.copy(), border_width=5,
                               border_color=(0, 0, 0), border_radius=0)
        assert result.mode == "RGBA"


# ── _render_meme_to_panel ──────────────────────────────────────────────────

class TestRenderMemeToPanel:
    def _render(self, path, brightness=1.0, border_width=0):
        return _render_meme_to_panel(
            str(path), SPLIT_PANEL_W, SPLIT_PANEL_H,
            brightness=brightness,
            border_width=border_width,
            border_color=(255, 255, 255),
            border_radius=0,
        )

    def test_output_shape(self, png_square):
        arr = self._render(png_square)
        assert arr.shape == (SPLIT_PANEL_H, SPLIT_PANEL_W, 3)

    def test_output_is_uint8(self, png_square):
        arr = self._render(png_square)
        assert arr.dtype == np.uint8

    def test_no_values_exceed_255(self, png_square):
        arr = self._render(png_square)
        assert arr.max() <= 255

    def test_wide_image_fits_panel(self, png_wide):
        arr = self._render(png_wide)
        assert arr.shape == (SPLIT_PANEL_H, SPLIT_PANEL_W, 3)

    def test_tall_image_fits_panel(self, png_tall):
        arr = self._render(png_tall)
        assert arr.shape == (SPLIT_PANEL_H, SPLIT_PANEL_W, 3)

    def test_canvas_has_black_padding(self, png_square):
        arr = self._render(png_square)
        # Top-left corner is almost certainly black canvas padding
        assert tuple(arr[0, 0]) == (0, 0, 0)

    def test_darker_brightness_gives_lower_mean(self, png_square):
        normal = self._render(png_square, brightness=1.0)
        dark   = self._render(png_square, brightness=0.4)
        assert dark.mean() < normal.mean()

    def test_border_does_not_crash(self, png_square):
        arr = self._render(png_square, border_width=8)
        assert arr.shape == (SPLIT_PANEL_H, SPLIT_PANEL_W, 3)


# ── _bake_crossfade ────────────────────────────────────────────────────────

class TestBakeCrossfade:
    def _black(self):
        return np.zeros((60, 60, 3), dtype=np.uint8)

    def _white(self):
        return np.full((60, 60, 3), 255, dtype=np.uint8)

    def test_frame_count(self):
        frames = _bake_crossfade(self._black(), self._white(), duration=0.5, fps=10)
        assert len(frames) == 5

    def test_first_frame_near_a(self):
        frames = _bake_crossfade(self._black(), self._white(), duration=1.0, fps=10)
        assert frames[0][0].mean() < 15

    def test_last_frame_near_b(self):
        frames = _bake_crossfade(self._black(), self._white(), duration=1.0, fps=10)
        assert frames[-1][0].mean() > 240

    def test_duration_sums_correctly(self):
        duration = 0.7
        frames = _bake_crossfade(self._black(), self._white(), duration=duration, fps=10)
        total = sum(d for _, d in frames)
        assert abs(total - duration) < 1e-9

    def test_brightness_monotonically_increases(self):
        frames = _bake_crossfade(self._black(), self._white(), duration=1.0, fps=20)
        means = [f.mean() for f, _ in frames]
        for i in range(1, len(means)):
            assert means[i] >= means[i - 1] - 1   # allow 1-unit float rounding

    def test_output_is_uint8(self):
        frames = _bake_crossfade(self._black(), self._white(), duration=0.3, fps=10)
        for arr, _ in frames:
            assert arr.dtype == np.uint8

    def test_no_pixel_overflow(self):
        frames = _bake_crossfade(self._white(), self._white(), duration=0.5, fps=10)
        for arr, _ in frames:
            assert arr.max() <= 255

    def test_same_frames_produce_constant_output(self):
        grey = np.full((40, 40, 3), 128, dtype=np.uint8)
        frames = _bake_crossfade(grey.copy(), grey.copy(), duration=0.5, fps=10)
        for arr, _ in frames:
            assert abs(arr.mean() - 128.0) < 2


# ── _crop_to_fill geometry ─────────────────────────────────────────────────

class TestCropToFill:
    """
    Tests _crop_to_fill using a FakeClip that records the operations applied
    without calling MoviePy — pure geometry validation.
    """

    class FakeClip:
        def __init__(self, w: int, h: int):
            self.size = (w, h)
            self.w = w
            self.h = h
            self.ops: list = []

        def cropped(self, x1, y1, x2, y2):
            c = TestCropToFill.FakeClip(int(x2 - x1), int(y2 - y1))
            c.ops = self.ops + [("crop", x1, y1, x2, y2)]
            return c

        def resized(self, size):
            c = TestCropToFill.FakeClip(size[0], size[1])
            c.ops = self.ops + [("resize", size)]
            return c

    def _crop(self, src_w, src_h, tgt_w, tgt_h):
        from gameplay_video import _crop_to_fill
        return _crop_to_fill(self.FakeClip(src_w, src_h), tgt_w, tgt_h)

    def test_landscape_to_portrait_panel(self):
        result = self._crop(1920, 1080, 1040, 930)
        assert result.size == (1040, 930)

    def test_portrait_to_portrait_panel(self):
        result = self._crop(1080, 1920, 1040, 930)
        assert result.size == (1040, 930)

    def test_square_to_panel(self):
        result = self._crop(500, 500, 1040, 930)
        assert result.size == (1040, 930)

    def test_exact_ratio_no_crop(self):
        # Source already matches target ratio — no crop should be needed
        result = self._crop(1040, 930, 1040, 930)
        assert result.size == (1040, 930)
        crop_ops = [op for op in result.ops if op[0] == "crop"]
        assert len(crop_ops) == 0

    def test_wide_source_crops_horizontally(self):
        # 16:9 to 9:16 — should crop width, not height
        result = self._crop(1920, 1080, 540, 960)
        assert result.size == (540, 960)
        if result.ops and result.ops[0][0] == "crop":
            _, x1, y1, x2, y2 = result.ops[0]
            assert y1 == 0 and y2 == 1080   # no vertical crop

    def test_output_always_exact_target(self):
        targets = [(540, 960), (1040, 930), (720, 1280), (1080, 1920)]
        sources = [(1920, 1080), (1080, 1920), (640, 640), (300, 800)]
        for (tw, th), (sw, sh) in zip(targets, sources):
            result = self._crop(sw, sh, tw, th)
            assert result.size == (tw, th), \
                f"src={sw}x{sh} → expected {tw}x{th}, got {result.size}"

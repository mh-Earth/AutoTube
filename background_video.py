"""
background_video.py  —  MoviePy v2
Loads a background video, crops to 9:16 (YouTube Shorts),
and trims from a random start point to the requested duration.
"""

import os
import random

from moviepy import VideoFileClip, ColorClip

from config import VIDEO_W, VIDEO_H, VIDEO_RATIO
from utils import get_logger, validate_file

log = get_logger(__name__)

VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm"}


# ---------------------------------------------------------------------------
# Custom exceptions
# ---------------------------------------------------------------------------

class BackgroundVideoError(Exception):
    """Base exception for background-video processing errors."""

class VideoNotFoundError(BackgroundVideoError):
    """Video file path does not exist."""

class VideoTooShortError(BackgroundVideoError):
    """Source video is shorter than the requested output duration."""

class VideoLoadError(BackgroundVideoError):
    """File exists but cannot be opened / decoded."""

class InvalidDurationError(BackgroundVideoError):
    """Duration value is missing, zero, or negative."""


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _validate_inputs(video_path: str, duration: float) -> None:
    if not isinstance(duration, (int, float)) or duration <= 0:
        raise InvalidDurationError(
            f"duration must be a positive number, got: {duration!r}"
        )
    try:
        validate_file(video_path, VIDEO_EXTENSIONS)
    except FileNotFoundError as e:
        raise VideoNotFoundError(str(e)) from e
    except ValueError as e:
        raise VideoLoadError(str(e)) from e


def _load_clip(video_path: str) -> VideoFileClip:
    try:
        clip = VideoFileClip(video_path)
    except Exception as exc:
        raise VideoLoadError(
            f"Could not open '{video_path}'. "
            f"Ensure it's a valid video file (mp4, mov, avi, mkv …).\n"
            f"Original error: {exc}"
        ) from exc

    if not clip.duration or clip.duration <= 0:
        clip.close()
        raise VideoLoadError(f"'{video_path}' reports zero or missing duration.")

    if not clip.size or len(clip.size) != 2:
        clip.close()
        raise VideoLoadError(f"'{video_path}' has no valid resolution.")

    w, h = clip.size
    if w <= 0 or h <= 0:
        clip.close()
        raise VideoLoadError(f"'{video_path}' has invalid dimensions: {w}×{h}.")

    return clip


def _random_start(clip_duration: float, output_duration: float) -> float:
    if clip_duration < output_duration:
        raise VideoTooShortError(
            f"Source video is {clip_duration:.2f}s but {output_duration:.2f}s was "
            f"requested. Use a longer video or reduce the output duration."
        )
    max_start = clip_duration - output_duration
    return round(random.uniform(0, max_start), 6)


def _crop_to_portrait(clip: VideoFileClip) -> VideoFileClip:
    src_w, src_h = clip.size
    src_ratio = src_w / src_h

    if abs(src_ratio - VIDEO_RATIO) < 0.005:
        return clip   # already 9:16

    if src_ratio > VIDEO_RATIO:
        # Too wide → trim left & right
        new_w = int(src_h * VIDEO_RATIO)
        return clip.cropped(
            x_center=src_w / 2, y_center=src_h / 2,
            width=new_w, height=src_h,
        )
    else:
        # Too tall → trim top & bottom
        new_h = int(src_w / VIDEO_RATIO)
        return clip.cropped(
            x_center=src_w / 2, y_center=src_h / 2,
            width=src_w, height=new_h,
        )


def _resize_to_target(clip: VideoFileClip) -> VideoFileClip:
    try:
        return clip.resized((VIDEO_W, VIDEO_H))
    except Exception as exc:
        raise BackgroundVideoError(
            f"Resize to {VIDEO_W}×{VIDEO_H} failed: {exc}"
        ) from exc


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def prepare_background(video_path: str, duration: float, start: float | None = None) -> VideoFileClip:
    """
    Full pipeline: validate → load → trim → 9:16 crop → 1080×1920 resize.

    Parameters
    ----------
    video_path : path to any background video file
    duration   : desired output length in seconds
    start      : start time in seconds (None = random)

    Returns
    -------
    A 1080×1920 VideoFileClip trimmed to *duration* seconds.
    """
    _validate_inputs(video_path, duration)
    clip = _load_clip(video_path)

    try:
        if start is not None:
            # Validate the provided start time
            if start < 0:
                raise InvalidDurationError(f"video_start must be >= 0, got: {start}")
            if start + duration > clip.duration:
                raise VideoTooShortError(
                    f"video_start={start}s + duration={duration}s exceeds "
                    f"video length of {clip.duration:.2f}s."
                )
        else:
            start = _random_start(clip.duration, duration)

        end = round(start + duration, 6)

        log.info(f"Source  : {os.path.basename(video_path)}"
                 f"  ({clip.duration:.1f}s  {clip.size[0]}x{clip.size[1]})")
        log.info(f"Trim    : {start:.3f}s -> {end:.3f}s  ({duration:.1f}s)"
                 + ("  [fixed]" if start is not None else "  [random]"))

        trimmed = clip.subclipped(start, end)
        cropped = _crop_to_portrait(trimmed)

        log.info(f"Cropped : {cropped.size[0]}x{cropped.size[1]}")

        resized = _resize_to_target(cropped)

        log.info(f"Ready   : {resized.size[0]}x{resized.size[1]} ✓")
        return resized

    except BackgroundVideoError:
        clip.close()
        raise
    except Exception as exc:
        clip.close()
        raise BackgroundVideoError(
            f"Unexpected error processing '{video_path}': {exc}"
        ) from exc


def create_placeholder_background(
    duration: float = 10.0,
    color: tuple = (20, 20, 20),
) -> ColorClip:
    """Solid-colour 1080×1920 clip — useful for testing without a real video."""
    if not isinstance(duration, (int, float)) or duration <= 0:
        raise InvalidDurationError(
            f"duration must be a positive number, got: {duration!r}"
        )
    return ColorClip(size=(VIDEO_W, VIDEO_H), color=color, duration=duration)

"""
gameplay_video.py  —  MoviePy v2
Loads one or more gameplay videos, applies speed adjustment, center-crops
them to the panel size, and stitches them together until the required
duration is filled.

Stitching behaviour
-------------------
- A single path is given  → stitch copies of that one video (same as old loop)
- Multiple paths given    → stitch videos in order, looping back to the start
                            if the combined duration is still not long enough
- Random from folder      → pick a random video per segment so each stitch
                            comes from a different file

Speed
-----
speed > 1.0  → faster playback (shorter effective duration per clip)
speed < 1.0  → slower playback (longer effective duration per clip)
speed = 1.0  → original speed (default)

MoviePy v2 uses  clip.with_multiply_speed(factor)  for speed changes.
"""

import random
from pathlib import Path

from moviepy import VideoFileClip, concatenate_videoclips

from config import (
    GAMEPLAY_DIR,
    SPLIT_PANEL_W, SPLIT_PANEL_H,
    SPLIT_BOT_X, SPLIT_BOT_Y,
)
from background_video import VIDEO_EXTENSIONS
from utils import get_logger, validate_file, pick_random_asset

log = get_logger(__name__)

# Default speed (1.0 = normal)
DEFAULT_GAMEPLAY_SPEED = 1.0


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class GameplayVideoError(Exception):
    """Base exception for gameplay video errors."""

class GameplayNotFoundError(GameplayVideoError):
    """Gameplay video file does not exist."""

class GameplayLoadError(GameplayVideoError):
    """File exists but cannot be opened."""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _validate(video_path: str) -> Path:
    try:
        return validate_file(video_path, VIDEO_EXTENSIONS)
    except FileNotFoundError as exc:
        raise GameplayNotFoundError(str(exc)) from exc
    except ValueError as exc:
        raise GameplayLoadError(str(exc)) from exc


def _load(path: str | Path) -> VideoFileClip:
    try:
        clip = VideoFileClip(str(path))
    except Exception as exc:
        raise GameplayLoadError(f"Cannot open '{path}': {exc}") from exc
    if not clip.duration or clip.duration <= 0:
        clip.close()
        raise GameplayLoadError(f"'{path}' has zero or missing duration.")
    return clip


def _crop_to_fill(clip: VideoFileClip, target_w: int, target_h: int) -> VideoFileClip:
    """Center-crop + resize to fill target_w × target_h (cover mode)."""
    src_w, src_h = clip.size
    target_ratio = target_w / target_h
    src_ratio    = src_w   / src_h

    if src_ratio > target_ratio:
        new_w = int(src_h * target_ratio)
        x1    = (src_w - new_w) // 2
        clip  = clip.cropped(x1=x1, y1=0, x2=x1 + new_w, y2=src_h)
    elif src_ratio < target_ratio:
        new_h = int(src_w / target_ratio)
        y1    = (src_h - new_h) // 2
        clip  = clip.cropped(x1=0, y1=y1, x2=src_w, y2=y1 + new_h)

    return clip.resized((target_w, target_h))


def _apply_speed(clip: VideoFileClip, speed: float) -> VideoFileClip:
    """Apply speed multiplier. 1.0 = no change."""
    if abs(speed - 1.0) < 0.001:
        return clip
    return clip.with_speed_scaled(speed)


def _pick_next(paths: list[Path], used_index: int) -> tuple[Path, int]:
    """Round-robin through the path list."""
    idx = used_index % len(paths)
    return paths[idx], idx + 1


def _stitch_to_duration(
    source_paths: list[Path],
    required_duration: float,
    speed: float,
    panel_w: int,
    panel_h: int,
    start: float | None,
) -> VideoFileClip:
    """
    Build a concatenated clip that covers required_duration exactly.

    Each segment is:
      1. Loaded fresh
      2. Speed-adjusted  (affects its effective duration)
      3. Cropped to panel aspect ratio

    Segments are taken from source_paths in round-robin order and looped
    if necessary.
    """
    segments: list[VideoFileClip] = []
    accumulated = 0.0
    path_idx    = 0
    seg_num     = 0

    while accumulated < required_duration:
        path, path_idx = _pick_next(source_paths, path_idx)
        raw = _load(path)

        # Apply speed before any trimming so duration math is consistent
        seg = _apply_speed(raw, speed)

        effective_dur = seg.duration   # duration after speed change

        # On the very first segment, respect the `start` offset
        if seg_num == 0 and start is not None:
            if start >= effective_dur:
                log.warning(
                    f"gameplay_start={start}s >= clip duration={effective_dur:.1f}s "
                    f"— ignoring start offset."
                )
            else:
                seg = seg.subclipped(start, effective_dur)
                effective_dur = seg.duration

        remaining = required_duration - accumulated

        if effective_dur > remaining:
            # Last segment: trim to exactly what's left
            seg = seg.subclipped(0, remaining)
            effective_dur = remaining

        seg = _crop_to_fill(seg, panel_w, panel_h)
        segments.append(seg)
        accumulated += effective_dur
        seg_num     += 1

        log.info(
            f"  Segment {seg_num} : {path.name}"
            + (f"  ×{speed:.2f}" if abs(speed - 1.0) >= 0.001 else "")
            + f"  {effective_dur:.2f}s  (total so far: {accumulated:.2f}s)"
        )

    if len(segments) == 1:
        return segments[0]
    return concatenate_videoclips(segments)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def prepare_gameplay(
    video_path: str | list[str],
    duration: float,
    start: float | None  = None,
    speed: float         = DEFAULT_GAMEPLAY_SPEED,
    panel_w: int         = SPLIT_PANEL_W,
    panel_h: int         = SPLIT_PANEL_H,
    panel_x: int         = SPLIT_BOT_X,
    panel_y: int         = SPLIT_BOT_Y,
) -> VideoFileClip:
    """
    Load, speed-adjust, crop, stitch, and position gameplay video(s).

    Parameters
    ----------
    video_path : single path string OR list of paths to stitch in order.
                 If a single path is given and it is too short to cover
                 `duration`, additional videos are automatically pulled
                 from assets/gameplay/ and stitched in random order.
                 If multiple paths are given they are used as-is (looped
                 round-robin if still too short).
    duration   : required output length in seconds
    start      : start offset within the first video in seconds (None = random)
    speed      : playback speed multiplier
                   1.0 = normal, 2.0 = 2× faster, 0.5 = half speed
    panel_w/h  : dimensions of the bottom panel in pixels
    panel_x/y  : position of the panel on the full canvas

    Returns
    -------
    VideoFileClip positioned at (panel_x, panel_y), lasting `duration` seconds.
    """
    if not isinstance(duration, (int, float)) or duration <= 0:
        raise GameplayVideoError(f"duration must be positive, got: {duration!r}")
    if speed <= 0:
        raise GameplayVideoError(f"speed must be > 0, got: {speed!r}")

    # Normalise to a list of validated Paths
    if isinstance(video_path, str):
        raw_paths = [video_path]
    else:
        raw_paths = list(video_path)

    if not raw_paths:
        raise GameplayVideoError("video_path must not be empty.")

    source_paths = [_validate(p) for p in raw_paths]

    # If only one source was given, check whether it can cover the required
    # duration on its own. If not, pull in additional videos from the gameplay
    # folder so we stitch different clips instead of looping the same file.
    if len(source_paths) == 1:
        raw = _load(source_paths[0])
        effective_dur = raw.duration / speed
        raw.close()

        if effective_dur < duration:
            available = sorted(GAMEPLAY_DIR.glob("*"))
            available = [
                p for p in available
                if p.suffix.lower() in VIDEO_EXTENSIONS and p != source_paths[0]
            ]
            if available:
                random.shuffle(available)
                source_paths = source_paths + available
                log.info(
                    f"Single gameplay clip too short ({effective_dur:.1f}s < {duration:.1f}s) "
                    f"— adding {len(available)} more file(s) from assets/gameplay/ for stitching"
                )

    log.info(
        f"Gameplay : {len(source_paths)} source file(s)"
        f"  speed={speed:.2f}×"
        f"  target={duration:.1f}s"
    )
    for p in source_paths:
        log.info(f"  Source : {p.name}")

    # For a single source with random start, pick the offset now
    if len(source_paths) == 1 and start is None:
        raw = _load(source_paths[0])
        sped_dur = raw.duration / speed  # effective duration after speed
        raw.close()
        if sped_dur > duration:
            max_start = sped_dur - duration
            start = round(random.uniform(0, max_start), 6)
            log.info(f"Gameplay start : {start:.3f}s  (random)")
        # else: too short, stitch will handle it — start stays None

    clip = _stitch_to_duration(source_paths, duration, speed, panel_w, panel_h, start)
    clip = clip.with_position((panel_x, panel_y))

    log.info(f"Gameplay ready  ({clip.duration:.1f}s  {panel_w}×{panel_h}  pos=({panel_x},{panel_y})) ✓")
    return clip
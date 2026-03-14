"""
story_video.py  —  MoviePy v2
Prepares the background video for story mode.

Two fill modes
--------------
"loop"   — repeat the same source video until the story duration is covered.
           Good when you only have one clip and want seamless repetition.

"stitch" — when the source clip is too short, pull additional random videos
           from assets/story/backgrounds/ (falling back to assets/backgrounds/)
           and concatenate them in random order.  Each segment is a different
           clip, so the background keeps changing.  This mirrors the behaviour
           of gameplay_video.py for split-mode.

After looping/stitching, the result is:
  1. Hard-trimmed to exactly `duration` seconds
  2. Center-cropped to 9:16 aspect ratio
  3. Resized to VIDEO_W × VIDEO_H (1080 × 1920)

The returned clip has NO audio (background music is not part of story mode).
"""

import random
from pathlib import Path

from moviepy import VideoFileClip, concatenate_videoclips

from config import (
    VIDEO_W, VIDEO_H, VIDEO_RATIO,
    STORY_BG_DIR, BACKGROUNDS_DIR,
)
from background_video import VIDEO_EXTENSIONS
from utils import get_logger, pick_random_asset

log = get_logger(__name__)

FILL_MODES = ("loop", "stitch")


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class StoryVideoError(Exception):
    """Base exception for story background video errors."""

class StoryVideoNotFoundError(StoryVideoError):
    """Video file not found."""

class StoryVideoLoadError(StoryVideoError):
    """Video file cannot be opened."""


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _load(path: str | Path) -> VideoFileClip:
    try:
        clip = VideoFileClip(str(path))
    except Exception as exc:
        raise StoryVideoLoadError(f"Cannot open '{path}': {exc}") from exc
    if not clip.duration or clip.duration <= 0:
        clip.close()
        raise StoryVideoLoadError(f"'{path}' has zero or missing duration.")
    return clip


def _crop_and_resize(clip: VideoFileClip) -> VideoFileClip:
    """Center-crop to 9:16, then resize to VIDEO_W × VIDEO_H."""
    src_w, src_h = clip.size
    src_ratio = src_w / src_h

    if abs(src_ratio - VIDEO_RATIO) > 0.005:
        if src_ratio > VIDEO_RATIO:
            new_w = int(src_h * VIDEO_RATIO)
            clip  = clip.cropped(x_center=src_w / 2, y_center=src_h / 2,
                                  width=new_w, height=src_h)
        else:
            new_h = int(src_w / VIDEO_RATIO)
            clip  = clip.cropped(x_center=src_w / 2, y_center=src_h / 2,
                                  width=src_w, height=new_h)

    return clip.resized((VIDEO_W, VIDEO_H))


def _bg_dir() -> Path:
    """Return the best available background folder."""
    if STORY_BG_DIR.exists():
        videos = [p for p in STORY_BG_DIR.iterdir()
                  if p.suffix.lower() in VIDEO_EXTENSIONS]
        if videos:
            return STORY_BG_DIR
    return BACKGROUNDS_DIR


def _all_videos_in(folder: Path, exclude: Path | None = None) -> list[Path]:
    """All video files in folder, optionally excluding one path."""
    return [
        p for p in sorted(folder.iterdir())
        if p.suffix.lower() in VIDEO_EXTENSIONS and p != exclude
    ]


# ---------------------------------------------------------------------------
# Loop mode
# ---------------------------------------------------------------------------

def _loop_to_duration(
    source: Path,
    duration: float,
    start: float | None,
) -> VideoFileClip:
    """
    Repeat `source` until `duration` is covered, then hard-trim.

    If `start` is given, the very first loop starts at that offset.
    Subsequent loops always start at 0.
    """
    raw       = _load(source)
    clip_dur  = raw.duration
    raw.close()

    segments: list[VideoFileClip] = []
    accumulated = 0.0
    loop_num    = 0

    while accumulated < duration:
        seg = _load(source)

        # First segment: apply start offset
        if loop_num == 0 and start is not None:
            if start >= clip_dur:
                log.warning(f"story_video_start={start}s >= clip duration={clip_dur:.1f}s "
                            "— ignoring start offset.")
            else:
                seg = seg.subclipped(start, clip_dur)

        remaining = duration - accumulated
        if seg.duration > remaining:
            seg = seg.subclipped(0, remaining)

        seg_dur = seg.duration
        segments.append(seg)
        accumulated += seg_dur
        loop_num    += 1
        log.info(f"  Loop {loop_num} : {source.name}  {seg_dur:.2f}s"
                 f"  (total: {accumulated:.2f}s / {duration:.2f}s)")

    result = segments[0] if len(segments) == 1 else concatenate_videoclips(segments)
    return result


# ---------------------------------------------------------------------------
# Stitch mode
# ---------------------------------------------------------------------------

def _stitch_to_duration(
    primary: Path,
    duration: float,
    start: float | None,
    folder: Path,
) -> VideoFileClip:
    """
    Fill `duration` by concatenating clips from `folder`.

    Order: primary clip first, then random clips from the folder until
    the duration is covered.  If the folder has only one video the same
    clip is looped (graceful fallback identical to loop mode).
    """
    all_others = _all_videos_in(folder, exclude=primary)
    random.shuffle(all_others)

    # Source list: primary first, then extras, then loop back round-robin
    source_pool = [primary] + all_others if all_others else [primary]

    segments: list[VideoFileClip] = []
    accumulated = 0.0
    pool_idx    = 0
    seg_num     = 0

    while accumulated < duration:
        path = source_pool[pool_idx % len(source_pool)]
        pool_idx += 1

        seg = _load(path)

        # Start offset only on first segment
        if seg_num == 0 and start is not None:
            if start >= seg.duration:
                log.warning(f"story_video_start={start}s >= clip duration={seg.duration:.1f}s "
                            "— ignoring start offset.")
            else:
                seg = seg.subclipped(start, seg.duration)

        remaining = duration - accumulated
        if seg.duration > remaining:
            seg = seg.subclipped(0, remaining)

        seg_dur = seg.duration
        segments.append(seg)
        accumulated += seg_dur
        seg_num     += 1
        log.info(f"  Segment {seg_num} : {path.name}  {seg_dur:.2f}s"
                 f"  (total: {accumulated:.2f}s / {duration:.2f}s)")

    result = segments[0] if len(segments) == 1 else concatenate_videoclips(segments)
    return result


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def prepare_story_background(
    video_path: str | None,
    duration: float,
    start: float | None  = None,
    fill_mode: str       = "loop",
) -> VideoFileClip:
    """
    Load, loop/stitch, crop, and resize the story background video.

    Parameters
    ----------
    video_path : path to a specific video, or None to pick randomly from
                 assets/story/backgrounds/ (falls back to assets/backgrounds/)
    duration   : required output length in seconds (= TTS audio duration)
    start      : start offset in seconds within the first clip (None = 0)
    fill_mode  : "loop"   — repeat the same clip until duration is filled
                 "stitch" — stitch different clips from the backgrounds folder

    Returns
    -------
    A 1080×1920 VideoFileClip exactly `duration` seconds long, no audio.
    """
    if fill_mode not in FILL_MODES:
        raise StoryVideoError(
            f"fill_mode must be one of {FILL_MODES}, got: {fill_mode!r}"
        )
    if not isinstance(duration, (int, float)) or duration <= 0:
        raise StoryVideoError(f"duration must be positive, got: {duration!r}")

    folder = _bg_dir()

    # ── resolve primary source video ──────────────────────────────────────
    if video_path:
        p = Path(video_path)
        if not p.exists():
            # try relative to the backgrounds folder
            candidate = folder / video_path
            if candidate.exists():
                p = candidate
            else:
                raise StoryVideoNotFoundError(f"Story video not found: {video_path!r}")
        if p.suffix.lower() not in VIDEO_EXTENSIONS:
            raise StoryVideoError(
                f"'{p.name}' is not a supported video format "
                f"({', '.join(sorted(VIDEO_EXTENSIONS))})"
            )
        primary = p
    else:
        try:
            primary = pick_random_asset(folder, VIDEO_EXTENSIONS)
        except Exception as exc:
            raise StoryVideoNotFoundError(
                f"No background videos found in '{folder}'.\n"
                f"  Add .mp4/.mov files to assets/story/backgrounds/ and try again."
            ) from exc

    log.info(f"Story background : {primary.name}  mode={fill_mode}  target={duration:.1f}s")

    raw = _load(primary)
    clip_dur = raw.duration
    raw.close()
    log.info(f"  Source duration: {clip_dur:.1f}s")

    # ── build full-length raw clip (before crop/resize) ───────────────────
    if clip_dur >= duration:
        # Single clip is already long enough — just trim
        effective_start = start if (start is not None and start < clip_dur) else 0.0
        # Make sure start + duration doesn't exceed clip
        if effective_start + duration > clip_dur:
            effective_start = max(0.0, clip_dur - duration)
            log.info(f"  Adjusted start to {effective_start:.2f}s to fit within clip")
        raw_full = _load(primary).subclipped(effective_start, effective_start + duration)
        log.info(f"  Clip long enough — trimmed to {duration:.1f}s from {effective_start:.2f}s")
    elif fill_mode == "loop":
        log.info(f"  Clip too short ({clip_dur:.1f}s < {duration:.1f}s) — looping …")
        raw_full = _loop_to_duration(primary, duration, start)
    else:  # stitch
        log.info(f"  Clip too short ({clip_dur:.1f}s < {duration:.1f}s) — stitching from {folder.name}/ …")
        raw_full = _stitch_to_duration(primary, duration, start, folder)

    # ── crop to 9:16 and resize to 1080×1920 ─────────────────────────────
    result = _crop_and_resize(raw_full)
    result = result.with_duration(duration)   # pin exact duration

    log.info(f"Story background ready  {result.size[0]}×{result.size[1]}  {result.duration:.1f}s  ✓")
    return result
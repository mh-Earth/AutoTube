"""
dual_video.py  —  MoviePy v2
Side-by-side dual layout: focus (left) + distraction (right).

  ┌─────────────────────────────────────┐
  │          (black background)         │
  │  ┌─────────────┐  ┌─────────────┐  │
  │  │  FOCUS      │░░│ DISTRACTION │  │  ← gradient seam in gap
  │  │  (left)     │░░│  (right)    │  │
  │  └─────────────┘  └─────────────┘  │
  │          (black background)         │
  └─────────────────────────────────────┘

Rules
-----
- Duration is always the focus video's length (hard-trimmed, never overflows).
- Audio comes from the focus video's own track.
- Distraction is stitched from assets/dual/distraction/ by default (no looping).
  Pass loop_distraction=True to repeat the same clip instead.
- A sine bell-curve gradient ImageClip softens the seam between panels.
"""

import random
from pathlib import Path

import numpy as np
from moviepy import (
    VideoFileClip,
    AudioFileClip,
    ImageClip,
    concatenate_videoclips,
)

from config import (
    DUAL_FOCUS_DIR, DUAL_DISTRACTION_DIR,
    DUAL_PANEL_W, DUAL_PANEL_H, DUAL_PANEL_Y,
    DUAL_LEFT_X, DUAL_RIGHT_X,
    DUAL_GRADIENT_W, DUAL_GRADIENT_X, DUAL_GRADIENT_ALPHA,
)
from background_video import VIDEO_EXTENSIONS
from utils import get_logger, validate_file, pick_random_asset

log = get_logger(__name__)


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class DualVideoError(Exception):
    """Base exception for dual-layout video errors."""

class FocusVideoNotFoundError(DualVideoError):
    """Focus (left) video file does not exist."""

class FocusVideoLoadError(DualVideoError):
    """Focus video exists but cannot be decoded or has no audio."""

class DistractionVideoError(DualVideoError):
    """Distraction (right) video could not be loaded or stitched."""


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _validate(path: str, exc_cls) -> Path:
    try:
        return validate_file(path, VIDEO_EXTENSIONS)
    except FileNotFoundError as e:
        raise exc_cls(str(e)) from e
    except ValueError as e:
        raise exc_cls(str(e)) from e


def _load(path: str | Path) -> VideoFileClip:
    try:
        clip = VideoFileClip(str(path))
    except Exception as e:
        raise DualVideoError(f"Cannot open '{path}': {e}") from e
    if not clip.duration or clip.duration <= 0:
        clip.close()
        raise DualVideoError(f"'{path}' has zero or missing duration.")
    return clip


def _crop_to_fill(clip: VideoFileClip, target_w: int, target_h: int) -> VideoFileClip:
    """Center-crop + resize to fill target_w × target_h (cover mode)."""
    src_w, src_h = clip.size
    target_ratio = target_w / target_h
    src_ratio    = src_w / src_h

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
    if abs(speed - 1.0) < 0.001:
        return clip
    return clip.with_speed_scaled(speed)


def _collect_distraction_sources(
    source_paths: list[Path],
    speed: float,
    required_duration: float,
    loop: bool,
) -> list[Path]:
    """
    Expand source_paths so we have enough footage to fill required_duration.

    loop=True  → repeat the same file(s) round-robin (old behaviour)
    loop=False → pull additional clips from assets/dual/distraction/ instead
                 of replaying the same file; only loops if no other files exist
    """
    if loop:
        # Caller will round-robin source_paths as-is
        return source_paths

    # Check total available duration
    total_eff = 0.0
    for p in source_paths:
        try:
            c = _load(p)
            total_eff += c.duration / speed
            c.close()
        except Exception:
            pass

    if total_eff >= required_duration:
        return source_paths

    # Need more footage — pull from assets/dual/distraction/
    existing = set(source_paths)
    extras = [
        p for p in sorted(DUAL_DISTRACTION_DIR.glob("*"))
        if p.suffix.lower() in VIDEO_EXTENSIONS and p not in existing
    ]
    if extras:
        random.shuffle(extras)
        expanded = source_paths + extras
        log.info(
            f"Distraction pool too short ({total_eff:.1f}s < {required_duration:.1f}s) "
            f"— adding {len(extras)} more file(s) from assets/dual/distraction/"
        )
        return expanded

    # No extra files available — fall back to looping
    log.warning(
        "No extra distraction clips found in assets/dual/distraction/ — "
        "falling back to looping the same file(s)."
    )
    return source_paths


def _stitch_to_duration(
    source_paths: list[Path],
    required_duration: float,
    speed: float,
    panel_w: int,
    panel_h: int,
    start: float | None,
) -> VideoFileClip:
    """
    Round-robin stitch source clips until required_duration is filled.
    The result is hard-trimmed to exactly required_duration.
    """
    segments: list[VideoFileClip] = []
    accumulated = 0.0
    path_idx    = 0
    seg_num     = 0

    while accumulated < required_duration - 0.001:   # tiny epsilon avoids infinite loop on float drift
        idx  = path_idx % len(source_paths)
        path = source_paths[idx]
        path_idx += 1

        raw = _load(path)
        seg = _apply_speed(raw, speed)
        effective_dur = seg.duration

        if seg_num == 0 and start is not None:
            if start >= effective_dur:
                log.warning(f"distraction_start={start:.2f}s >= clip duration — ignoring.")
            else:
                seg = seg.subclipped(start, effective_dur)
                effective_dur = seg.duration

        remaining = required_duration - accumulated
        if effective_dur > remaining:
            seg           = seg.subclipped(0, remaining)
            effective_dur = remaining

        seg = _crop_to_fill(seg, panel_w, panel_h)
        segments.append(seg)
        accumulated += effective_dur
        seg_num     += 1

        log.info(
            f"  Distraction seg {seg_num}: {path.name}"
            + (f"  ×{speed:.2f}" if abs(speed - 1.0) >= 0.001 else "")
            + f"  {effective_dur:.2f}s  (total: {accumulated:.2f}s)"
        )

    result = segments[0] if len(segments) == 1 else concatenate_videoclips(segments)

    # Hard-trim: guarantee the clip never outlasts the focus video
    if abs(result.duration - required_duration) > 0.01:
        result = result.subclipped(0, required_duration)

    return result


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def prepare_focus_video(
    video_path: str,
    max_duration: float | None = None,
    start: float | None = None,
) -> tuple[VideoFileClip, AudioFileClip, float]:
    """
    Load the focus (left) video and extract its audio track.

    Parameters
    ----------
    video_path   : path to the focus video (or filename — resolved against
                   assets/dual/focus/ automatically)
    max_duration : cap the clip to this many seconds (None = full length)
    start        : start offset in seconds (None = 0)

    Returns
    -------
    (visual_clip, audio_clip, actual_duration_seconds)
    """
    p   = _validate(video_path, FocusVideoNotFoundError)
    raw = _load(p)

    clip_start = start if start is not None else 0.0
    clip_end   = raw.duration
    if max_duration is not None:
        clip_end = min(clip_end, clip_start + max_duration)

    if clip_start > 0 or clip_end < raw.duration:
        raw = raw.subclipped(clip_start, clip_end)

    actual_duration = raw.duration
    log.info(
        f"Focus video : {p.name}  "
        f"duration={actual_duration:.2f}s  size={raw.size[0]}×{raw.size[1]}"
    )

    if raw.audio is None:
        raise FocusVideoLoadError(
            f"Focus video '{p.name}' has no audio track. "
            "The dual layout uses the focus video's own audio."
        )

    audio  = raw.audio
    visual = _crop_to_fill(raw.without_audio(), DUAL_PANEL_W, DUAL_PANEL_H)
    visual = visual.with_position((DUAL_LEFT_X, DUAL_PANEL_Y))

    log.info(
        f"Focus panel  : {DUAL_PANEL_W}×{DUAL_PANEL_H}  "
        f"pos=({DUAL_LEFT_X},{DUAL_PANEL_Y})  duration={actual_duration:.2f}s  ✓"
    )
    return visual, audio, actual_duration


def prepare_distraction_video(
    video_path: str | list[str] | None,
    duration: float,
    start: float | None = None,
    speed: float = 1.0,
    loop: bool = False,
) -> VideoFileClip:
    """
    Load and stitch the distraction (right) video to fill exactly `duration`.

    The resulting clip is HARD-TRIMMED to `duration` so the focus video
    always controls when everything stops.

    Parameters
    ----------
    video_path : single path, list of paths, or None → random from
                 assets/dual/distraction/
    duration   : exact output length (matches focus video duration)
    start      : start offset in the first clip (None = random if clip is
                 longer than duration; 0 otherwise)
    speed      : playback speed multiplier (1.0 = normal)
    loop       : False (default) → stitch other clips from assets/dual/distraction/
                                   when the given clip is too short
                 True            → repeat the same clip(s) round-robin
    """
    if duration <= 0:
        raise DistractionVideoError(f"duration must be positive, got: {duration!r}")
    if speed <= 0:
        raise DistractionVideoError(f"speed must be > 0, got: {speed!r}")

    # ── resolve source paths ───────────────────────────────────────────────
    if video_path is None:
        resolved  = str(pick_random_asset(DUAL_DISTRACTION_DIR, VIDEO_EXTENSIONS))
        log.info(f"Distraction : {Path(resolved).name}  (random from assets/dual/distraction/)")
        raw_paths = [resolved]
    elif isinstance(video_path, str):
        raw_paths = [video_path]
    else:
        raw_paths = list(video_path)

    source_paths = [_validate(p, DistractionVideoError) for p in raw_paths]

    # ── expand pool if needed ──────────────────────────────────────────────
    source_paths = _collect_distraction_sources(source_paths, speed, duration, loop)

    log.info(
        f"Distraction : {len(source_paths)} source file(s)"
        f"  speed={speed:.2f}×  target={duration:.2f}s"
        f"  loop={loop}"
    )

    # ── random start when a single clip is long enough ─────────────────────
    if len(source_paths) == 1 and start is None:
        probe = _load(source_paths[0])
        eff   = probe.duration / speed
        probe.close()
        if eff > duration:
            start = round(random.uniform(0, eff - duration), 6)
            log.info(f"Distraction start : {start:.3f}s  (random)")

    # ── stitch ────────────────────────────────────────────────────────────
    clip = _stitch_to_duration(source_paths, duration, speed, DUAL_PANEL_W, DUAL_PANEL_H, start)

    # ── position ──────────────────────────────────────────────────────────
    clip = clip.with_position((DUAL_RIGHT_X, DUAL_PANEL_Y))

    log.info(
        f"Distraction ready  "
        f"({clip.duration:.2f}s  {DUAL_PANEL_W}×{DUAL_PANEL_H}  "
        f"pos=({DUAL_RIGHT_X},{DUAL_PANEL_Y}))  ✓"
    )
    return clip


def make_seam_gradient(duration: float) -> ImageClip:
    """
    Feathered dark gradient centred in the gap between the two panels.

    Shape    : DUAL_GRADIENT_W × DUAL_PANEL_H
    Position : (DUAL_GRADIENT_X, DUAL_PANEL_Y)
    """
    w   = DUAL_GRADIENT_W
    h   = DUAL_PANEL_H
    arr = np.zeros((h, w, 4), dtype=np.uint8)
    xs     = np.linspace(0.0, 1.0, w)
    alphas = (np.sin(np.pi * xs) * DUAL_GRADIENT_ALPHA).astype(np.uint8)
    arr[:, :, 3] = alphas[np.newaxis, :]

    clip = (
        ImageClip(arr, duration=duration)
        .with_position((DUAL_GRADIENT_X, DUAL_PANEL_Y))
    )
    log.info(
        f"Seam gradient : {w}×{h}  peak_alpha={DUAL_GRADIENT_ALPHA}  "
        f"pos=({DUAL_GRADIENT_X},{DUAL_PANEL_Y})"
    )
    return clip


# ---------------------------------------------------------------------------
# Background image
# ---------------------------------------------------------------------------

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


def prepare_dual_background(
    image_path: str | None,
    duration: float,
) -> ImageClip:
    """
    Load a background image (or pick one randomly from assets/dual/backgrounds/)
    and resize it to fill the full 1080×1920 canvas (cover mode, centre-crop).

    Returns an ImageClip with the given duration, positioned at (0, 0).
    If image_path is None and the backgrounds folder is empty, falls back to
    a plain black canvas.

    Parameters
    ----------
    image_path : path to an image file, or None to auto-pick / use black
    duration   : clip duration in seconds (must match focus video length)
    """
    from config import VIDEO_W, VIDEO_H, DUAL_BG_DIR
    from PIL import Image as PILImage

    # ── resolve path ────────────────────────────────────────────────────────
    resolved: Path | None = None

    if image_path is not None:
        p = Path(image_path)
        if not p.is_absolute():
            candidate = DUAL_BG_DIR / p
            p = candidate if candidate.exists() else p
        if not p.exists():
            raise FileNotFoundError(f"Dual background image not found: {image_path!r}")
        if p.suffix.lower() not in IMAGE_EXTENSIONS:
            raise ValueError(
                f"Unsupported image format '{p.suffix}'. "
                f"Supported: {', '.join(sorted(IMAGE_EXTENSIONS))}"
            )
        resolved = p
    else:
        # Auto-pick from DUAL_BG_DIR
        candidates = [
            p for p in sorted(DUAL_BG_DIR.glob("*"))
            if p.suffix.lower() in IMAGE_EXTENSIONS
        ]
        if candidates:
            resolved = random.choice(candidates)
            log.info(f"Dual background : {resolved.name}  (random from assets/dual/backgrounds/)")

    # ── load + cover-resize ─────────────────────────────────────────────────
    if resolved is None:
        log.info("Dual background : none found — using plain black canvas")
        arr = np.zeros((VIDEO_H, VIDEO_W, 3), dtype=np.uint8)
        return ImageClip(arr, duration=duration)

    img = PILImage.open(resolved).convert("RGB")
    src_w, src_h = img.size
    target_w, target_h = VIDEO_W, VIDEO_H
    target_ratio = target_w / target_h
    src_ratio    = src_w / src_h

    if src_ratio > target_ratio:          # image wider than canvas → crop sides
        new_w = int(src_h * target_ratio)
        left  = (src_w - new_w) // 2
        img   = img.crop((left, 0, left + new_w, src_h))
    elif src_ratio < target_ratio:        # image taller than canvas → crop top/bottom
        new_h = int(src_w / target_ratio)
        top   = (src_h - new_h) // 2
        img   = img.crop((0, top, src_w, top + new_h))

    img = img.resize((target_w, target_h), PILImage.LANCZOS)
    arr = np.array(img)

    clip = ImageClip(arr, duration=duration)
    log.info(
        f"Dual background : {resolved.name}  "
        f"{src_w}×{src_h} → {target_w}×{target_h}  ✓"
    )
    return clip
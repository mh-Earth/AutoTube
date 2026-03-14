"""
composer.py  —  MoviePy v2
Composites all video layers and writes the final MP4 with audio
using MoviePy's native write_videofile.

Rendering pipeline (2 steps):
  1. write_videofile  — composite video + audio in one pass
  2. (done)

Progress is shown via tqdm. MoviePy v2 calls logger.iter_bar(t=<iterator>)
to wrap its frame loop — we return a tqdm instance which is itself iterable.
"""

import sys
import tempfile
import time
from pathlib import Path
from typing import Optional

from tqdm import tqdm
from moviepy import CompositeVideoClip, AudioFileClip, VideoFileClip, ImageClip, VideoClip

import subprocess

from config import VIDEO_FPS, OUTPUT_CODEC, OUTPUT_AUDIO_CODEC, SPLIT_RENDER_FPS, DUAL_RENDER_FPS, STORY_RENDER_FPS, OUTPUT_PRESET, OUTPUT_THREADS
from utils import get_logger, ensure_dir, timestamped_filename, format_duration

log = get_logger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# Exceptions
# ─────────────────────────────────────────────────────────────────────────────

class ComposerError(Exception):
    """Base exception for video composition errors."""

class RenderError(ComposerError):
    """Final render / export failed."""


# ─────────────────────────────────────────────────────────────────────────────
# Progress logger
# ─────────────────────────────────────────────────────────────────────────────

_BAR_FMT = "{desc}: {percentage:3.0f}%  {bar}  {n_fmt}/{total_fmt} {unit} [{elapsed}<{remaining}]"


class _TqdmMoviePyLogger:
    """
    Implements the proglog interface MoviePy v2 expects from a logger.

    MoviePy calls:  for t in logger.iter_bar(t=range(n_frames)):
    We return a tqdm instance which wraps the iterable and advances
    the bar on every iteration — no manual updates needed.
    """

    def __init__(self, desc: str, unit: str = "frames"):
        self._desc = desc
        self._unit = unit
        self._bar: tqdm | None = None

    def iter_bar(self, **kwargs):
        name, iterable = next(iter(kwargs.items()))
        total = None
        try:
            total = len(iterable)
        except TypeError:
            pass
        self._bar = tqdm(
            iterable,
            desc=self._desc,
            total=total,
            unit=self._unit,
            bar_format=_BAR_FMT,
            ncols=90,
            colour="cyan",
            leave=True,
            file=sys.stderr,
        )
        return self._bar

    def bars_callback(self, bar, attr, value, old_value=None):
        pass

    def callback(self, **kwargs):
        pass

    def __call__(self, *args, **kwargs):
        pass

    def close(self):
        if self._bar is not None:
            self._bar.close()
            self._bar = None


# ─────────────────────────────────────────────────────────────────────────────
# GPU encoder detection
# ─────────────────────────────────────────────────────────────────────────────

# Each entry: (codec, extra_ffmpeg_params, label)
# GPU params target roughly the same quality/speed as libx264 "fast".
_GPU_CANDIDATES = [
    # NVIDIA  (NVENC)
    ("h264_nvenc",
     ["-preset", "p4", "-rc:v", "vbr", "-cq", "23"],
     "NVIDIA NVENC"),

    # Intel — VAAPI  (works on Linux with i915 driver, including Iris / Iris Xe)
    # Requires: /dev/dri/renderD128  +  ffmpeg built with --enable-vaapi
    ("h264_vaapi",
     ["-vf", "format=nv12,hwupload", "-qp", "23"],
     "Intel VAAPI (Iris / Iris Xe)"),

    # Intel — Quick Sync  (needs Intel Media SDK / oneVPL, less common)
    ("h264_qsv",
     ["-preset", "fast", "-global_quality", "23"],
     "Intel Quick Sync"),

    # AMD  (AMF on Windows/Linux)
    ("h264_amf",
     ["-quality", "balanced"],
     "AMD AMF"),

    # Apple  (VideoToolbox — macOS / Apple Silicon)
    ("h264_videotoolbox",
     ["-q:v", "65"],
     "Apple VideoToolbox"),
]


def _probe_encoder(codec: str, extra_params: list[str]) -> tuple[bool, str]:
    """
    Try to encode a 1-frame black clip with this codec.
    Returns (success, error_message).
    """
    # VAAPI needs a device and pixel format setup — use a slightly different probe
    if "vaapi" in codec:
        cmd = [
            "ffmpeg", "-hide_banner", "-loglevel", "error",
            "-init_hw_device", "vaapi=va:/dev/dri/renderD128",
            "-f", "lavfi", "-i", "color=black:s=16x16:d=0.1",
            "-vf", "format=nv12,hwupload=extra_hw_frames=1",
            "-vframes", "1", "-c:v", codec,
            "-f", "null", "-",
        ]
    else:
        cmd = [
            "ffmpeg", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "nullsrc=s=16x16:d=0.1",
            "-vframes", "1", "-c:v", codec,
            "-f", "null", "-",
        ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode == 0:
        return True, ""
    # Grab the most useful line from stderr
    err = (result.stderr or "").strip().splitlines()
    short = err[-1] if err else "unknown error"
    return False, short


def _detect_encoder(force_cpu: bool = False) -> tuple[str, list[str], str]:
    """
    Try each GPU encoder in order; return the first that works.
    Falls back to libx264 (CPU) if none succeed or force_cpu=True.
    Returns (codec, extra_ffmpeg_params, label).
    """
    if not force_cpu:
        for codec, params, label in _GPU_CANDIDATES:
            ok, err = _probe_encoder(codec, params)
            if ok:
                log.info(f"✓ GPU encoder available: {label}")
                return codec, params, label
            else:
                log.debug(f"✗ {label}: {err}")

    log.info("Using CPU encoder: libx264")
    return OUTPUT_CODEC, [], "CPU (libx264)"


# Cache so detection only runs once per process
_encoder_cache: tuple[str, list[str], str] | None = None


def get_encoder(force_cpu: bool = False) -> tuple[str, list[str], str]:
    global _encoder_cache
    if _encoder_cache is None or force_cpu:
        _encoder_cache = _detect_encoder(force_cpu)
    return _encoder_cache


def list_encoders() -> None:
    """Print probe results for every candidate encoder — useful for debugging."""
    print("\nEncoder probe results:")
    print("─" * 52)
    for codec, params, label in _GPU_CANDIDATES:
        ok, err = _probe_encoder(codec, params)
        status = "✓ available" if ok else f"✗  {err[:60]}"
        print(f"  {label:<32}  {status}")
    print(f"  {'CPU (libx264)':<32}  ✓ always available")
    print("─" * 52 + "\n")


# ─────────────────────────────────────────────────────────────────────────────
# Header / footer
# ─────────────────────────────────────────────────────────────────────────────

def _print_header(title: str, duration: float, fps: int, encoder_label: str) -> None:
    total = int(duration * fps)
    sep = "─" * 58
    print(f"\n{sep}", file=sys.stderr)
    print(f"  {title}", file=sys.stderr)
    print(f"  Duration : {format_duration(duration)}  ·  {total} frames  ·  {fps} fps", file=sys.stderr)
    print(f"  Encoder  : {encoder_label}", file=sys.stderr)
    print(f"{sep}", file=sys.stderr)


def _print_footer(output_path: Path, elapsed: float) -> None:
    sep = "─" * 58
    print(f"{sep}", file=sys.stderr)
    print(f"  ✓ Finished in {elapsed:.1f}s", file=sys.stderr)
    print(f"  → {output_path}", file=sys.stderr)
    print(f"{sep}\n", file=sys.stderr)


# ─────────────────────────────────────────────────────────────────────────────
# Shared render core
# ─────────────────────────────────────────────────────────────────────────────

def _render(
    composite: CompositeVideoClip,
    audio: AudioFileClip,
    output_path: Path,
    fps: int,
    clips_to_close: list,
    preset: str = OUTPUT_PRESET,
    threads: int = OUTPUT_THREADS,
    force_cpu: bool = False,
) -> None:
    codec, gpu_params, encoder_label = get_encoder(force_cpu)

    if codec == OUTPUT_CODEC:
        # CPU path
        ffmpeg_params = ["-preset", preset]
        if threads > 0:
            ffmpeg_params += ["-threads", str(threads)]
    elif "vaapi" in codec:
        # VAAPI needs the hw device initialised before the output stream
        ffmpeg_params = [
            "-vaapi_device", "/dev/dri/renderD128",
        ] + gpu_params
    else:
        # Other GPU encoders (NVENC, AMF, QSV, VideoToolbox)
        ffmpeg_params = gpu_params

    log.info(f"Encoder : {encoder_label}  params={ffmpeg_params}")

    try:
        final = composite.with_audio(audio)

        logger = _TqdmMoviePyLogger("[🎬] Rendering", unit="frames")
        final.write_videofile(
            str(output_path),
            fps=fps,
            codec=codec,
            audio_codec=OUTPUT_AUDIO_CODEC,
            ffmpeg_params=ffmpeg_params,
            logger=logger,
        )
        logger.close()

    except (ComposerError, RenderError):
        raise
    except Exception as exc:
        # If GPU encoding failed mid-render, retry once on CPU
        if codec != OUTPUT_CODEC:
            log.warning(f"GPU render failed ({exc}) — retrying with CPU encoder …")
            global _encoder_cache
            _encoder_cache = None                 # clear cache
            _render(composite, audio, output_path, fps, [], preset, threads, force_cpu=True)
        else:
            raise RenderError(f"Render failed: {exc}") from exc
    finally:
        for clip in clips_to_close:
            try:
                clip.close()
            except Exception:
                pass


# ─────────────────────────────────────────────────────────────────────────────
# Public API
# ─────────────────────────────────────────────────────────────────────────────

def compose_video(
    background: VideoFileClip,
    meme_overlay: ImageClip,
    audio: AudioFileClip,
    output_dir: Path,
    filename: str | None = None,
    text_overlay: Optional[ImageClip] = None,
    preset: str = OUTPUT_PRESET,
    force_cpu: bool = False,
) -> Path:
    """Full-screen layout: background + optional text + meme."""
    ensure_dir(output_dir)
    filename = filename or timestamped_filename("meme_video", "mp4")
    if not filename.endswith(".mp4"):
        filename += ".mp4"
    output_path = output_dir / filename

    _, _, encoder_label = get_encoder(force_cpu)
    _print_header("Full-screen layout", background.duration, VIDEO_FPS, encoder_label)
    t0 = time.time()

    dur = background.duration
    def _pin(clip): return clip.with_duration(dur)

    layers = [_pin(background)]
    if text_overlay is not None:
        layers.append(_pin(text_overlay))
    layers.append(_pin(meme_overlay))

    composite = CompositeVideoClip(layers, size=background.size)
    composite = composite.with_duration(dur)

    clips = [background, meme_overlay, audio] + ([text_overlay] if text_overlay else [])
    _render(composite, audio, output_path, VIDEO_FPS, clips, preset=preset, force_cpu=force_cpu)

    _print_footer(output_path, time.time() - t0)
    log.info(f"Saved → {output_path}")
    return output_path


def compose_split_video(
    background: VideoFileClip,
    gameplay: VideoFileClip,
    slideshow: VideoClip,
    audio: AudioFileClip,
    output_dir: Path,
    filename: str | None = None,
    text_overlay: Optional[ImageClip] = None,
    preset: str = OUTPUT_PRESET,
    force_cpu: bool = False,
) -> Path:
    """Split layout: background + gameplay (bottom) + slideshow (top) + optional text."""
    ensure_dir(output_dir)
    filename = filename or timestamped_filename("meme_video_split", "mp4")
    if not filename.endswith(".mp4"):
        filename += ".mp4"
    output_path = output_dir / filename

    _, _, encoder_label = get_encoder(force_cpu)
    _print_header("Split layout", background.duration, SPLIT_RENDER_FPS, encoder_label)
    t0 = time.time()

    dur = background.duration
    def _pin(clip): return clip.with_duration(dur)

    layers = [_pin(background), _pin(gameplay), _pin(slideshow)]
    if text_overlay is not None:
        layers.append(_pin(text_overlay))

    composite = CompositeVideoClip(layers, size=background.size)
    composite = composite.with_duration(dur)

    clips = [background, gameplay, slideshow, audio] + ([text_overlay] if text_overlay else [])
    _render(composite, audio, output_path, SPLIT_RENDER_FPS, clips, preset=preset, force_cpu=force_cpu)

    _print_footer(output_path, time.time() - t0)
    log.info(f"Saved → {output_path}")
    return output_path


def compose_dual_video(
    focus: VideoFileClip,
    distraction: VideoFileClip,
    seam: ImageClip,
    audio: AudioFileClip,
    duration: float,
    output_dir: Path,
    filename: str | None = None,
    background: Optional[ImageClip] = None,
    text_overlay: Optional[ImageClip] = None,
    preset: str = OUTPUT_PRESET,
    force_cpu: bool = False,
) -> Path:
    """
    Dual layout: background image + focus (left) + distraction (right) + gradient seam + optional text.

    background : ImageClip covering the full canvas (from prepare_dual_background).
                 Falls back to a plain black ColorClip if None.
    """
    from moviepy import ColorClip
    from config import VIDEO_W, VIDEO_H

    ensure_dir(output_dir)
    filename = filename or timestamped_filename("meme_video_dual", "mp4")
    if not filename.endswith(".mp4"):
        filename += ".mp4"
    output_path = output_dir / filename

    _, _, encoder_label = get_encoder(force_cpu)
    _print_header("Dual layout", duration, DUAL_RENDER_FPS, encoder_label)
    t0 = time.time()

    # Base canvas — use the background image if provided, otherwise black
    if background is not None:
        canvas = background
    else:
        canvas = ColorClip(size=(VIDEO_W, VIDEO_H), color=(0, 0, 0), duration=duration)

    # ── Force every layer to exactly `duration` ────────────────────────────
    # CompositeVideoClip freezes on the frame of whichever layer ends first.
    # Even a 0.03s float drift between clips causes a visible stutter/freeze.
    # Calling with_duration() on each layer forces MoviePy to loop/trim them
    # all to the same length before handing them to the compositor.
    def _pin(clip):
        return clip.with_duration(duration)

    canvas      = _pin(canvas)
    focus       = _pin(focus)
    distraction = _pin(distraction)
    seam        = _pin(seam)

    layers = [canvas, focus, distraction, seam]
    if text_overlay is not None:
        layers.append(_pin(text_overlay))

    composite = CompositeVideoClip(layers, size=(VIDEO_W, VIDEO_H))
    composite = composite.with_duration(duration)

    clips = [canvas, focus, distraction, seam, audio] + ([text_overlay] if text_overlay else [])
    _render(composite, audio, output_path, DUAL_RENDER_FPS, clips, preset=preset, force_cpu=force_cpu)

    _print_footer(output_path, time.time() - t0)
    log.info(f"Saved → {output_path}")
    return output_path


def compose_story_video(
    background: VideoFileClip,
    subtitle_clip: ImageClip,
    audio: AudioFileClip,
    duration: float,
    output_dir: Path,
    filename: str | None = None,
    sticker_clip: ImageClip | None = None,
    preset: str = OUTPUT_PRESET,
    force_cpu: bool = False,
) -> Path:
    """
    Story layout: full-screen background video + animated subtitle clip + TTS audio.

    This function is completely separate from the other layouts — it does not
    touch any meme, Reddit, music, gameplay, or dual-layout code paths.

    Parameters
    ----------
    background    : 1080×1920 background VideoFileClip (looped/trimmed to duration)
    subtitle_clip : full-canvas RGBA ImageClip from subtitles.create_subtitle_clip()
    audio         : AudioFileClip from the Kokoro TTS .wav output
    duration      : story duration in seconds (= TTS audio length)
    output_dir    : directory to write the final .mp4 to
    filename      : output filename without extension (None = timestamped)
    preset        : x264 speed preset (CPU encoding)
    force_cpu     : skip GPU encoder detection, always use libx264
    """
    from config import VIDEO_W, VIDEO_H, STORY_RENDER_FPS

    ensure_dir(output_dir)
    filename = filename or timestamped_filename("story_video", "mp4")
    if not filename.endswith(".mp4"):
        filename += ".mp4"
    output_path = output_dir / filename

    _, _, encoder_label = get_encoder(force_cpu)
    _print_header("Story layout", duration, STORY_RENDER_FPS, encoder_label)
    t0 = time.time()

    def _pin(clip):
        return clip.with_duration(duration)

    bg   = _pin(background)
    subs = _pin(subtitle_clip)

    layers = [bg, subs]
    if sticker_clip is not None:
        layers.append(_pin(sticker_clip))
    composite = CompositeVideoClip(layers, size=(VIDEO_W, VIDEO_H))
    composite = composite.with_duration(duration)

    clips = [bg, subs, audio] + ([sticker_clip] if sticker_clip is not None else [])
    _render(composite, audio, output_path, STORY_RENDER_FPS, clips, preset=preset, force_cpu=force_cpu)

    _print_footer(output_path, time.time() - t0)
    log.info(f"Saved → {output_path}")
    return output_path
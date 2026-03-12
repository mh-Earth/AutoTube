"""
audio.py  —  MoviePy v2
Loads a music track, trims from a given/random start point,
and applies volume scaling and fade-in / fade-out.

Fades are applied manually via numpy to avoid MoviePy fx compatibility issues.
"""

import random
from pathlib import Path

import numpy as np
from moviepy import AudioFileClip
from moviepy.audio.fx import MultiplyVolume

from config import (
    AUDIO_EXTENSIONS,
    DEFAULT_AUDIO_FADEIN,
    DEFAULT_AUDIO_FADEOUT,
)
from utils import get_logger, validate_file

log = get_logger(__name__)


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class AudioError(Exception):
    """Base exception for audio processing errors."""

class AudioNotFoundError(AudioError):
    """Audio file does not exist."""

class AudioTooShortError(AudioError):
    """Audio track is shorter than the required duration."""

class AudioLoadError(AudioError):
    """File exists but cannot be decoded."""

class InvalidDurationError(AudioError):
    """Duration value is invalid."""


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _validate_inputs(audio_path: str, duration: float) -> None:
    if not isinstance(duration, (int, float)) or duration <= 0:
        raise InvalidDurationError(
            f"duration must be a positive number, got: {duration!r}"
        )
    try:
        validate_file(audio_path, AUDIO_EXTENSIONS)
    except FileNotFoundError as exc:
        raise AudioNotFoundError(str(exc)) from exc
    except ValueError as exc:
        raise AudioLoadError(str(exc)) from exc


def _load_audio(audio_path: str) -> AudioFileClip:
    try:
        clip = AudioFileClip(audio_path)
    except Exception as exc:
        raise AudioLoadError(
            f"Could not open '{audio_path}'. "
            f"Ensure it is a valid audio file (mp3, wav, aac ...).\n"
            f"Original error: {exc}"
        ) from exc

    if not clip.duration or clip.duration <= 0:
        clip.close()
        raise AudioLoadError(f"'{audio_path}' reports zero or missing duration.")

    return clip


def _random_start(track_duration: float, output_duration: float) -> float:
    if track_duration < output_duration:
        raise AudioTooShortError(
            f"Audio track is {track_duration:.2f}s but {output_duration:.2f}s "
            f"is required. Use a longer track or reduce the video duration."
        )
    return round(random.uniform(0, track_duration - output_duration), 6)


def _apply_fades_numpy(
    clip: AudioFileClip,
    fade_in: float,
    fade_out: float,
) -> AudioFileClip:
    """
    Apply fade-in and fade-out by manipulating the raw audio array directly.
    This avoids all MoviePy fx class compatibility issues.
    """
    fps      = clip.fps
    duration = clip.duration
    frames   = clip.to_soundarray(fps=fps).copy()   # shape: (n_samples, n_channels)
    n        = len(frames)

    if fade_in > 0:
        fi_samples = min(int(fade_in * fps), n)
        ramp = np.linspace(0.0, 1.0, fi_samples)
        frames[:fi_samples] *= ramp[:, np.newaxis]
        log.info(f"Fade-in  : {fade_in:.2f}s  ({fi_samples} samples)")

    if fade_out > 0:
        fo_samples = min(int(fade_out * fps), n)
        ramp = np.linspace(1.0, 0.0, fo_samples)
        frames[-fo_samples:] *= ramp[:, np.newaxis]
        log.info(f"Fade-out : {fade_out:.2f}s  ({fo_samples} samples)")

    # Rebuild the clip from the modified array
    from moviepy import AudioArrayClip
    faded = AudioArrayClip(frames, fps=fps)
    return faded


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def prepare_audio(
    audio_path: str,
    duration: float,
    volume: float   = 1.0,
    start: float | None = None,
    fade_in: float  = DEFAULT_AUDIO_FADEIN,
    fade_out: float = DEFAULT_AUDIO_FADEOUT,
) -> AudioFileClip:
    """
    Load, trim, volume-scale, and fade an audio file.

    Parameters
    ----------
    audio_path : path to an audio file (mp3, wav, aac, m4a, ogg)
    duration   : desired output length in seconds
    volume     : volume multiplier (1.0 = original, 0.5 = half, 1.5 = louder)
    start      : start time in seconds (None = random)
    fade_in    : fade-in duration in seconds (0 = no fade)
    fade_out   : fade-out duration in seconds (0 = no fade)

    Returns
    -------
    An AudioFileClip ready to attach to a VideoClip.
    """
    _validate_inputs(audio_path, duration)
    clip = _load_audio(audio_path)

    try:
        # --- Resolve start time ---
        if start is not None:
            if start < 0:
                raise InvalidDurationError(f"audio_start must be >= 0, got: {start}")
            if start + duration > clip.duration:
                raise AudioTooShortError(
                    f"audio_start={start}s + duration={duration}s exceeds "
                    f"track length of {clip.duration:.2f}s."
                )
        else:
            start = _random_start(clip.duration, duration)

        end = round(start + duration, 6)
        log.info(f"Audio  : {Path(audio_path).name}  ({clip.duration:.1f}s)")
        log.info(f"Trim   : {start:.3f}s -> {end:.3f}s  ({duration:.1f}s)")

        trimmed = clip.subclipped(start, end)

        # --- Volume ---
        if volume != 1.0:
            try:
                trimmed = trimmed.with_effects([MultiplyVolume(volume)])
                log.info(f"Volume : {volume}x")
            except Exception as e:
                log.warning(f"Volume effect failed, skipping: {e}")

        # --- Fades (numpy-based, always reliable) ---
        total_fade = fade_in + fade_out
        if total_fade > 0:
            # Clamp so fades don't overlap
            if total_fade > duration:
                ratio    = duration / total_fade
                fade_in  = round(fade_in  * ratio * 0.45, 3)
                fade_out = round(fade_out * ratio * 0.45, 3)
                log.warning(
                    f"Fades clamped to fit duration "
                    f"(fade_in={fade_in}s, fade_out={fade_out}s)."
                )
            trimmed = _apply_fades_numpy(trimmed, fade_in, fade_out)

        log.info(f"Audio ready  ({trimmed.duration:.1f}s) ✓")
        return trimmed

    except AudioError:
        clip.close()
        raise
    except Exception as exc:
        clip.close()
        raise AudioError(
            f"Unexpected error processing '{audio_path}': {exc}"
        ) from exc

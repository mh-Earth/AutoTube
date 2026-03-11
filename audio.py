"""
audio.py  —  MoviePy v2
Loads a music track, trims it from a random start point,
and applies fade-in / fade-out to match the video duration.
"""

import random
from pathlib import Path

from moviepy import AudioFileClip
from moviepy.audio import fx as afx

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
            f"Ensure it is a valid audio file (mp3, wav, aac …).\n"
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
    max_start = track_duration - output_duration
    return round(random.uniform(0, max_start), 3)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def prepare_audio(
    audio_path: str,
    duration: float,
    fade_in:  float = DEFAULT_AUDIO_FADEIN,
    fade_out: float = DEFAULT_AUDIO_FADEOUT,
    volume:   float = 1.0,
) -> AudioFileClip:
    """
    Load an audio file, trim a random segment, and apply fades.

    Parameters
    ----------
    audio_path : path to an audio file (mp3, wav, aac, m4a, ogg)
    duration   : desired output length in seconds
    fade_in    : fade-in length in seconds (0 = no fade)
    fade_out   : fade-out length in seconds (0 = no fade)
    volume     : volume multiplier (1.0 = original)

    Returns
    -------
    An AudioFileClip trimmed and faded, ready to attach to a VideoClip.
    """
    _validate_inputs(audio_path, duration)
    clip = _load_audio(audio_path)

    try:
        # Clamp fades so they don't overlap
        total_fade = fade_in + fade_out
        if total_fade > duration:
            ratio   = duration / total_fade
            fade_in  = round(fade_in  * ratio * 0.45, 3)
            fade_out = round(fade_out * ratio * 0.45, 3)
            log.warning(
                f"Fades clamped to fit duration "
                f"(fade_in={fade_in}s, fade_out={fade_out}s)."
            )

        start = _random_start(clip.duration, duration)
        end   = round(start + duration, 3)

        log.info(f"Audio   : {Path(audio_path).name}"
                 f"  ({clip.duration:.1f}s)")
        log.info(f"Trim    : {start:.3f}s → {end:.3f}s  ({duration:.1f}s)")

        # MoviePy v2: fades applied via with_effects()
        trimmed = clip.subclipped(start, end)

        if volume != 1.0:
            trimmed = trimmed.with_volume_scaled(volume)

        effects = []
        if fade_in > 0:
            effects.append(afx.AudioFadeIn(fade_in))
        if fade_out > 0:
            effects.append(afx.AudioFadeOut(fade_out))
        if effects:
            trimmed = trimmed.with_effects(effects)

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

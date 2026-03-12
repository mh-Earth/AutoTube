"""
test_audio.py — unit tests for audio.py

Checks: duration trimming, volume scaling, fade-in/out waveform shape,
        and all invalid-input error paths.
"""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from audio import (
    prepare_audio,
    AudioError,
    AudioNotFoundError,
    AudioTooShortError,
    InvalidDurationError,
)


# ── helpers ────────────────────────────────────────────────────────────────

SR = 44100

def _rms(clip) -> float:
    return float(np.sqrt(np.mean(clip.to_soundarray(fps=SR).flatten() ** 2)))

def _samples(clip) -> np.ndarray:
    return clip.to_soundarray(fps=SR).flatten()


# ── duration ───────────────────────────────────────────────────────────────

class TestDuration:
    def test_trim_to_requested_duration(self, wav_5s):
        clip = prepare_audio(str(wav_5s), duration=3.0, fade_in=0, fade_out=0)
        assert abs(clip.duration - 3.0) < 0.1
        clip.close()

    def test_short_duration(self, wav_5s):
        clip = prepare_audio(str(wav_5s), duration=1.0, fade_in=0, fade_out=0)
        assert abs(clip.duration - 1.0) < 0.1
        clip.close()

    def test_full_length(self, wav_5s):
        clip = prepare_audio(str(wav_5s), duration=5.0, fade_in=0, fade_out=0)
        assert abs(clip.duration - 5.0) < 0.1
        clip.close()


# ── volume ─────────────────────────────────────────────────────────────────

class TestVolume:
    def test_half_volume_is_quieter(self, wav_5s):
        full = prepare_audio(str(wav_5s), duration=3.0, volume=1.0, fade_in=0, fade_out=0)
        half = prepare_audio(str(wav_5s), duration=3.0, volume=0.5, fade_in=0, fade_out=0)
        assert _rms(half) < _rms(full)
        full.close(); half.close()

    def test_louder_volume_is_louder(self, wav_5s):
        normal = prepare_audio(str(wav_5s), duration=3.0, volume=1.0, fade_in=0, fade_out=0)
        loud   = prepare_audio(str(wav_5s), duration=3.0, volume=1.5, fade_in=0, fade_out=0)
        assert _rms(loud) > _rms(normal)
        normal.close(); loud.close()


# ── fades ──────────────────────────────────────────────────────────────────

class TestFades:
    def test_fade_in_start_is_quieter_than_middle(self, wav_5s):
        clip = prepare_audio(str(wav_5s), duration=3.0, fade_in=1.0, fade_out=0)
        s = _samples(clip)
        clip.close()
        start_rms = np.sqrt(np.mean(s[:2000] ** 2))
        mid_rms   = np.sqrt(np.mean(s[len(s)//2 - 1000 : len(s)//2 + 1000] ** 2))
        assert start_rms < mid_rms, "Fade-in: start should be quieter than middle"

    def test_fade_out_end_is_quieter_than_middle(self, wav_5s):
        clip = prepare_audio(str(wav_5s), duration=3.0, fade_in=0, fade_out=1.0)
        s = _samples(clip)
        clip.close()
        end_rms = np.sqrt(np.mean(s[-2000:] ** 2))
        mid_rms = np.sqrt(np.mean(s[len(s)//2 - 1000 : len(s)//2 + 1000] ** 2))
        assert end_rms < mid_rms, "Fade-out: end should be quieter than middle"

    def test_no_fade_has_energy_throughout(self, wav_5s):
        clip = prepare_audio(str(wav_5s), duration=3.0, fade_in=0, fade_out=0)
        s = _samples(clip)
        clip.close()
        start_rms = np.sqrt(np.mean(s[:4000] ** 2))
        end_rms   = np.sqrt(np.mean(s[-4000:] ** 2))
        assert start_rms > 0, "No energy at start without fade-in"
        assert end_rms   > 0, "No energy at end without fade-out"


# ── invalid inputs ─────────────────────────────────────────────────────────

class TestInvalidInputs:
    def test_missing_file_raises(self, tmp_path):
        with pytest.raises(AudioNotFoundError):
            prepare_audio(str(tmp_path / "ghost.wav"), duration=5.0)

    def test_zero_duration_raises(self, wav_5s):
        with pytest.raises(InvalidDurationError):
            prepare_audio(str(wav_5s), duration=0)

    def test_negative_duration_raises(self, wav_5s):
        with pytest.raises(InvalidDurationError):
            prepare_audio(str(wav_5s), duration=-3.0)

    def test_too_short_raises(self, wav_2s):
        with pytest.raises(AudioTooShortError):
            prepare_audio(str(wav_2s), duration=10.0)

    def test_wrong_extension_raises(self, tmp_path):
        f = tmp_path / "audio.xyz"
        f.write_bytes(b"not audio")
        with pytest.raises(AudioError):
            prepare_audio(str(f), duration=3.0)

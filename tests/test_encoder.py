"""
test_encoder.py — tests for GPU encoder auto-detection (composer.py)

These tests only probe ffmpeg; they never render anything.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from composer import (
    get_encoder,
    _detect_encoder,
    _probe_encoder,
    list_encoders,
    _GPU_CANDIDATES,
)


class TestProbeEncoder:
    def test_libx264_always_available(self):
        ok, err = _probe_encoder("libx264", [])
        assert ok is True, f"libx264 probe failed unexpectedly: {err}"

    def test_fake_encoder_fails_cleanly(self):
        ok, err = _probe_encoder("h264_does_not_exist", [])
        assert ok is False
        assert isinstance(err, str)
        assert len(err) > 0   # must give a reason, not empty string

    def test_returns_bool_and_str(self):
        ok, err = _probe_encoder("libx264", [])
        assert isinstance(ok,  bool)
        assert isinstance(err, str)


class TestGetEncoder:
    def test_returns_three_tuple(self):
        codec, params, label = get_encoder()
        assert isinstance(codec,  str)
        assert isinstance(params, list)
        assert isinstance(label,  str)

    def test_force_cpu_returns_libx264(self):
        codec, params, label = get_encoder(force_cpu=True)
        assert codec  == "libx264"
        assert "CPU"  in label

    def test_cpu_detect_returns_empty_params(self):
        _, params, _ = _detect_encoder(force_cpu=True)
        assert params == []

    def test_codec_has_no_spaces(self):
        codec, _, _ = get_encoder()
        assert " " not in codec

    def test_label_is_non_empty(self):
        _, _, label = get_encoder()
        assert len(label) > 0

    def test_detected_codec_is_valid_ffmpeg_name(self):
        codec, _, _ = get_encoder()
        # All known h264 encoder names contain "264" or are libx264
        assert "264" in codec or codec == "libx264"

    def test_force_cpu_overrides_cache(self):
        # Ensure force_cpu=True always returns libx264 regardless of cache
        get_encoder()                            # warm cache
        codec, _, _ = get_encoder(force_cpu=True)
        assert codec == "libx264"


class TestListEncoders:
    def test_runs_without_error(self, capsys):
        list_encoders()
        out = capsys.readouterr().out
        assert len(out) > 0

    def test_output_contains_cpu_entry(self, capsys):
        list_encoders()
        out = capsys.readouterr().out
        assert "CPU" in out

    def test_output_contains_all_candidates(self, capsys):
        list_encoders()
        out = capsys.readouterr().out
        for _, _, label in _GPU_CANDIDATES:
            # Each candidate label should appear somewhere in the output
            assert any(word in out for word in label.split()), \
                f"Candidate '{label}' not found in list_encoders output"

    def test_libx264_marked_available(self, capsys):
        list_encoders()
        out = capsys.readouterr().out
        assert "✓" in out   # at minimum libx264 should be ticked

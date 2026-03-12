"""
test_utils.py — unit tests for utils.py

Covers: ensure_dir, validate_file, resolve_asset_path, pick_random_asset,
        sanitize_filename, timestamped_filename, format_duration,
        make_temp_file, cleanup_temp_files, clamp.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

# ROOT = Path(__file__).resolve().parents[0]
# sys.path.insert(0, str(ROOT))

from utils import (
    ensure_dir,
    validate_file,
    resolve_asset_path,
    pick_random_asset,
    sanitize_filename,
    timestamped_filename,
    format_duration,
    make_temp_file,
    cleanup_temp_files,
    clamp,
)


# ── ensure_dir ─────────────────────────────────────────────────────────────

class TestEnsureDir:
    def test_creates_nested_dirs(self, tmp_path):
        target = tmp_path / "a" / "b" / "c"
        assert not target.exists()
        result = ensure_dir(target)
        assert target.is_dir()
        assert result == target

    def test_idempotent_on_existing(self, tmp_path):
        d = tmp_path / "exists"
        d.mkdir()
        ensure_dir(d)          # must not raise
        assert d.is_dir()

    def test_accepts_string(self, tmp_path):
        target = tmp_path / "str_dir"
        ensure_dir(str(target))
        assert target.is_dir()


# ── validate_file ──────────────────────────────────────────────────────────

class TestValidateFile:
    def test_valid_file_returns_path(self, tmp_path):
        f = tmp_path / "clip.mp4"
        f.write_bytes(b"x")
        result = validate_file(f, {".mp4"})
        assert result == f.resolve()

    def test_missing_file_raises(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            validate_file(tmp_path / "ghost.mp4", {".mp4"})

    def test_wrong_extension_raises(self, tmp_path):
        f = tmp_path / "file.xyz"
        f.write_bytes(b"x")
        with pytest.raises(ValueError, match="Unsupported"):
            validate_file(f, {".mp4", ".mov"})

    def test_no_extension_filter_accepts_any(self, tmp_path):
        f = tmp_path / "anything.abc"
        f.write_bytes(b"x")
        validate_file(f, None)   # should not raise

    def test_directory_raises(self, tmp_path):
        with pytest.raises(ValueError):
            validate_file(tmp_path, {".mp4"})


# ── resolve_asset_path ─────────────────────────────────────────────────────

class TestResolveAssetPath:
    def test_absolute_path_found(self, tmp_path):
        f = tmp_path / "clip.mp4"
        f.write_bytes(b"x")
        result = resolve_asset_path(str(f), tmp_path)
        assert result == f.resolve()

    def test_absolute_path_missing_raises(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            resolve_asset_path(str(tmp_path / "ghost.mp4"), tmp_path)

    def test_filename_found_in_asset_dir(self, tmp_path):
        f = tmp_path / "music.mp3"
        f.write_bytes(b"x")
        result = resolve_asset_path("music.mp3", tmp_path)
        assert result == f.resolve()

    def test_missing_everywhere_raises(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            resolve_asset_path("nonexistent.mp4", tmp_path)


# ── pick_random_asset ──────────────────────────────────────────────────────

class TestPickRandomAsset:
    def test_returns_existing_file(self, tmp_path):
        for name in ("a.mp4", "b.mp4", "c.mp4"):
            (tmp_path / name).write_bytes(b"x")
        result = pick_random_asset(tmp_path, {".mp4"})
        assert result.exists()
        assert result.suffix == ".mp4"

    def test_filters_by_extension(self, tmp_path):
        (tmp_path / "video.mp4").write_bytes(b"x")
        (tmp_path / "audio.mp3").write_bytes(b"x")
        # only ask for mp3; should never return mp4
        for _ in range(10):
            r = pick_random_asset(tmp_path, {".mp3"})
            assert r.suffix == ".mp3"

    def test_empty_dir_raises(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            pick_random_asset(tmp_path, {".mp4"})

    def test_no_matching_extension_raises(self, tmp_path):
        (tmp_path / "audio.mp3").write_bytes(b"x")
        with pytest.raises(FileNotFoundError):
            pick_random_asset(tmp_path, {".mp4"})

    def test_missing_dir_raises(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            pick_random_asset(tmp_path / "no_such_dir", {".mp4"})


# ── sanitize_filename ──────────────────────────────────────────────────────

class TestSanitizeFilename:
    def test_removes_slashes(self):
        result = sanitize_filename("path/to/file")
        assert "/" not in result

    def test_removes_colons(self):
        result = sanitize_filename("file:name")
        assert ":" not in result

    def test_removes_quotes(self):
        result = sanitize_filename('he said "hello"')
        assert '"' not in result

    def test_removes_question_marks(self):
        result = sanitize_filename("what?.mp4")
        assert "?" not in result

    def test_keeps_alphanumeric(self):
        result = sanitize_filename("my_video_2026")
        assert "my_video_2026" in result

    def test_collapses_spaces_to_underscore(self):
        result = sanitize_filename("hello world")
        assert " " not in result
        assert "_" in result

    def test_truncates_to_max_length(self):
        long_name = "a" * 200
        result = sanitize_filename(long_name, max_length=80)
        assert len(result) <= 80

    def test_empty_string_returns_untitled(self):
        assert sanitize_filename("") == "untitled"
        assert sanitize_filename("!!!") == "untitled"


# ── timestamped_filename ───────────────────────────────────────────────────

class TestTimestampedFilename:
    def test_has_correct_extension(self):
        assert timestamped_filename("video", "mp4").endswith(".mp4")

    def test_has_prefix(self):
        assert timestamped_filename("meme_video", "mp4").startswith("meme_video")

    def test_strips_leading_dot_from_ext(self):
        assert timestamped_filename("v", ".mp4").endswith(".mp4")
        assert timestamped_filename("v", ".mp4").count(".") == 1

    def test_contains_datetime_digits(self):
        name = timestamped_filename("v", "mp4")
        digits = sum(c.isdigit() for c in name)
        assert digits >= 8   # at least YYYYMMDD


# ── format_duration ────────────────────────────────────────────────────────

class TestFormatDuration:
    def test_seconds_only(self):
        assert format_duration(30) == "00:30"

    def test_one_minute(self):
        assert format_duration(60) == "01:00"

    def test_one_minute_thirty(self):
        assert format_duration(90) == "01:30"

    def test_zero(self):
        assert format_duration(0) == "00:00"

    def test_large_value(self):
        result = format_duration(3600)
        assert "60:00" in result or "00:00" in result   # depends on impl


# ── make_temp_file / cleanup_temp_files ────────────────────────────────────

class TestTempFiles:
    def test_make_temp_file_exists(self):
        path = make_temp_file(suffix=".tmp")
        assert Path(path).exists()
        cleanup_temp_files()

    def test_cleanup_removes_file(self):
        path = make_temp_file(suffix=".tmp")
        assert Path(path).exists()
        cleanup_temp_files()
        assert not Path(path).exists()

    def test_cleanup_idempotent(self):
        make_temp_file(".tmp")
        cleanup_temp_files()
        cleanup_temp_files()   # second call must not raise

    def test_make_temp_custom_suffix(self):
        path = make_temp_file(suffix=".wav")
        assert path.endswith(".wav")
        cleanup_temp_files()


# ── clamp ──────────────────────────────────────────────────────────────────

class TestClamp:
    def test_within_range(self):
        assert clamp(0.5, 0.0, 1.0) == 0.5

    def test_below_min(self):
        assert clamp(-1.0, 0.0, 1.0) == 0.0

    def test_above_max(self):
        assert clamp(2.0, 0.0, 1.0) == 1.0

    def test_at_min(self):
        assert clamp(0.0, 0.0, 1.0) == 0.0

    def test_at_max(self):
        assert clamp(1.0, 0.0, 1.0) == 1.0

    def test_integer_values(self):
        assert clamp(50, 0, 100) == 50
        assert clamp(-5, 0, 100) == 0
        assert clamp(150, 0, 100) == 100

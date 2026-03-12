"""
utils.py
Shared utility helpers used across all modules:
  - logging setup
  - path resolution & validation
  - filename sanitization
  - random asset picker
  - temp file cleanup
"""

import logging
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Optional


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

def get_logger(name: str, level: int = logging.INFO) -> logging.Logger:
    """
    Return a named logger with a clean console handler.
    Call once per module:  log = get_logger(__name__)
    """
    logger = logging.getLogger(name)

    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter(
                fmt="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
                datefmt="%H:%M:%S",
            )
        )
        logger.addHandler(handler)

    logger.setLevel(level)
    return logger


# ---------------------------------------------------------------------------
# Path helpers
# ---------------------------------------------------------------------------

def ensure_dir(path: Path | str) -> Path:
    """Create *path* (and parents) if it doesn't exist. Returns the Path."""
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def resolve_path(path: Path | str) -> Path:
    """Return an absolute, resolved Path — raises FileNotFoundError if missing."""
    p = Path(path).resolve()
    if not p.exists():
        raise FileNotFoundError(f"Path does not exist: '{p}'")
    return p


def validate_file(path: Path | str, allowed_extensions: Optional[set] = None) -> Path:
    """
    Ensure *path* points to an existing file, optionally checking its extension.

    Parameters
    ----------
    path               : file to validate
    allowed_extensions : set of lowercase extensions with dot, e.g. {'.mp4', '.mov'}

    Raises
    ------
    FileNotFoundError  – file is missing
    ValueError         – extension not in allowed set
    """
    p = Path(path).resolve()

    if not p.exists():
        raise FileNotFoundError(f"File not found: '{p}'")

    if not p.is_file():
        raise ValueError(f"Path is not a file: '{p}'")

    if allowed_extensions and p.suffix.lower() not in allowed_extensions:
        raise ValueError(
            f"Unsupported file type '{p.suffix}'. "
            f"Allowed: {', '.join(sorted(allowed_extensions))}"
        )

    return p


# ---------------------------------------------------------------------------
# Asset picker
# ---------------------------------------------------------------------------

def pick_random_asset(directory: Path | str, allowed_extensions: set) -> Path:
    """
    Return the path to a randomly chosen file from *directory* whose
    extension is in *allowed_extensions*.

    Raises
    ------
    FileNotFoundError – directory doesn't exist or contains no matching files
    """
    import random

    d = Path(directory)
    if not d.is_dir():
        raise FileNotFoundError(
            f"Asset directory not found: '{d}'. "
            f"Add files to this folder before running."
        )

    matches = [
        f for f in d.iterdir()
        if f.is_file() and f.suffix.lower() in allowed_extensions
    ]

    if not matches:
        raise FileNotFoundError(
            f"No matching files found in '{d}'. "
            f"Expected extensions: {', '.join(sorted(allowed_extensions))}"
        )

    chosen = random.choice(matches)
    return chosen


# ---------------------------------------------------------------------------
# Smart asset path resolver
# ---------------------------------------------------------------------------

def resolve_asset_path(given: str, asset_dir: Path) -> Path:
    """
    Resolve a file path intelligently:

    - Absolute path  → use as-is, raise FileNotFoundError if missing
    - Relative path  → search inside *asset_dir* first (by filename),
                       then fall back to path relative to cwd.

    Parameters
    ----------
    given      : the string the user passed (absolute or relative)
    asset_dir  : the assets subfolder to search first (e.g. BACKGROUNDS_DIR)

    Returns
    -------
    Resolved absolute Path to the file.

    Raises
    ------
    FileNotFoundError if the file cannot be found anywhere.
    """
    p = Path(given)

    # --- Absolute path: trust it completely ---
    if p.is_absolute():
        if not p.exists():
            raise FileNotFoundError(
                f"File not found at absolute path: '{p}'"
            )
        return p

    # --- Relative path: try assets folder first ---
    # Match by filename only (ignores any subdirectory the user typed)
    candidate_in_assets = asset_dir / p.name
    if candidate_in_assets.exists():
        return candidate_in_assets.resolve()

    # Also try the full relative path inside assets
    candidate_in_assets_full = asset_dir / p
    if candidate_in_assets_full.exists():
        return candidate_in_assets_full.resolve()

    # --- Fall back to cwd-relative ---
    candidate_cwd = Path.cwd() / p
    if candidate_cwd.exists():
        return candidate_cwd.resolve()

    raise FileNotFoundError(
        f"Could not find '{given}'.\n"
        f"  Searched in assets folder : '{asset_dir}'\n"
        f"  Searched relative to cwd  : '{Path.cwd()}'\n"
        f"  Tip: use an absolute path to point anywhere on your system."
    )


# ---------------------------------------------------------------------------
# Filename helpers
# ---------------------------------------------------------------------------

def sanitize_filename(name: str, max_length: int = 80) -> str:
    """
    Strip characters that are unsafe in filenames, collapse whitespace,
    and truncate to *max_length*.
    """
    # Remove anything that isn't alphanumeric, space, hyphen, or underscore
    cleaned = re.sub(r"[^\w\s\-]", "", name, flags=re.UNICODE)
    # Collapse whitespace → single underscore
    cleaned = re.sub(r"\s+", "_", cleaned.strip())
    return cleaned[:max_length] or "untitled"


def timestamped_filename(prefix: str = "video", ext: str = "mp4") -> str:
    """
    Return a filename like  video_20240915_143022.mp4
    Safe to use as an output filename without collision checks.
    """
    ts = time.strftime("%Y%m%d_%H%M%S")
    ext = ext.lstrip(".")
    return f"{prefix}_{ts}.{ext}"


# ---------------------------------------------------------------------------
# Temp file management
# ---------------------------------------------------------------------------

_temp_files: list[str] = []


def make_temp_file(suffix: str = ".tmp") -> str:
    """
    Create a named temporary file, register it for later cleanup,
    and return its path.
    """
    fd, path = tempfile.mkstemp(suffix=suffix)
    os.close(fd)
    _temp_files.append(path)
    return path


def cleanup_temp_files() -> None:
    """Delete all temp files registered via make_temp_file()."""
    log = get_logger(__name__)
    for path in _temp_files:
        try:
            if os.path.exists(path):
                os.remove(path)
                log.debug(f"Removed temp file: {path}")
        except OSError as e:
            log.warning(f"Could not remove temp file '{path}': {e}")
    _temp_files.clear()


# ---------------------------------------------------------------------------
# Misc
# ---------------------------------------------------------------------------

def clamp(value: float, min_val: float, max_val: float) -> float:
    """Clamp *value* between *min_val* and *max_val*."""
    return max(min_val, min(max_val, value))


def format_duration(seconds: float) -> str:
    """Format seconds as  mm:ss  string for display."""
    seconds = int(seconds)
    return f"{seconds // 60:02d}:{seconds % 60:02d}"

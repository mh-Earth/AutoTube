"""
tts.py  —  Kokoro TTS (via kokoro-onnx)
Converts story text into a WAV audio file and returns per-sentence
subtitle timing chunks.

Model files are auto-downloaded from HuggingFace on first run and cached
in .kokoro_cache/ at the project root (see config.STORY_TTS_CACHE_DIR).

Usage
-----
    from tts import generate_tts, SubtitleChunk

    audio_path, chunks = generate_tts(
        text="Once upon a time ...",
        voice="af_bella",
        speed=1.0,
    )
    # audio_path → Path to .wav file (temp file, cleaned up with cleanup_temp_files())
    # chunks     → list[SubtitleChunk] with .text, .start, .end (seconds)

Available voices (American English)
-------------------------------------
    af_bella   af_heart   af_nicole   af_sarah   af_sky
    am_adam    am_echo    am_eric     am_fenrir  am_liam  am_michael  am_onyx
"""

import math
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from config import (
    STORY_TTS_CACHE_DIR,
    STORY_DEFAULT_VOICE,
    STORY_DEFAULT_SPEED,
)
from utils import get_logger

log = get_logger(__name__)

# ---------------------------------------------------------------------------
# Voice catalogue
# ---------------------------------------------------------------------------

KOKORO_VOICES: dict[str, str] = {
    # American female
    "af_bella":   "American Female — Bella (warm, storytelling)",
    "af_heart":   "American Female — Heart (friendly)",
    "af_nicole":  "American Female — Nicole (clear)",
    "af_sarah":   "American Female — Sarah (calm)",
    "af_sky":     "American Female — Sky (bright)",
    # American male
    "am_adam":    "American Male — Adam (neutral)",
    "am_echo":    "American Male — Echo (deep)",
    "am_eric":    "American Male — Eric (conversational)",
    "am_fenrir":  "American Male — Fenrir (authoritative)",
    "am_liam":    "American Male — Liam (young)",
    "am_michael": "American Male — Michael (professional)",
    "am_onyx":    "American Male — Onyx (rich)",
}

KOKORO_SAMPLE_RATE = 24_000   # Kokoro always outputs 24 kHz mono

# GitHub releases — the only stable source for kokoro-onnx model files
_RELEASE_BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
_ONNX_FILENAME   = "kokoro-v1.0.onnx"
_VOICES_FILENAME = "voices-v1.0.bin"


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class TTSError(Exception):
    """Base exception for TTS errors."""

class TTSModelNotFoundError(TTSError):
    """Model files could not be found or downloaded."""

class TTSSynthesisError(TTSError):
    """Audio synthesis failed."""

class TTSVoiceError(TTSError):
    """Requested voice is not available."""


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class SubtitleChunk:
    """One subtitle segment — text + timing."""
    text:  str
    start: float   # seconds into the audio
    end:   float   # seconds into the audio

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)

    def __repr__(self) -> str:
        return f"<SubtitleChunk [{self.start:.2f}s–{self.end:.2f}s] {self.text[:40]!r}>"


# ---------------------------------------------------------------------------
# Model auto-download
# ---------------------------------------------------------------------------

def _ensure_models() -> tuple[Path, Path]:
    """
    Return (onnx_path, voices_path).
    Downloads from GitHub releases on first use and caches in STORY_TTS_CACHE_DIR.
    No HuggingFace account or token needed.
    """
    import urllib.request

    STORY_TTS_CACHE_DIR.mkdir(parents=True, exist_ok=True)

    onnx_path   = STORY_TTS_CACHE_DIR / _ONNX_FILENAME
    voices_path = STORY_TTS_CACHE_DIR / _VOICES_FILENAME

    if onnx_path.exists() and voices_path.exists():
        log.info(f"Kokoro models found in cache: {STORY_TTS_CACHE_DIR}")
        return onnx_path, voices_path

    log.info("Kokoro models not found — downloading from GitHub releases …")
    log.info(f"  cache : {STORY_TTS_CACHE_DIR}")
    log.info("  This only happens once (~300 MB total, may take a minute).")

    def _download(filename: str, dest: Path) -> None:
        url = f"{_RELEASE_BASE}/{filename}"
        log.info(f"  ↓  {url}")
        try:
            urllib.request.urlretrieve(url, dest)
            log.info(f"  ✓  {dest.name}  ({dest.stat().st_size / 1024 / 1024:.0f} MB)")
        except Exception as exc:
            if dest.exists():
                dest.unlink()
            raise TTSModelNotFoundError(
                f"Failed to download {filename}:\n"
                f"  URL: {url}\n"
                f"  Error: {exc}\n"
                f"  You can also download it manually and place it at: {dest}"
            ) from exc

    if not onnx_path.exists():
        _download(_ONNX_FILENAME, onnx_path)
    if not voices_path.exists():
        _download(_VOICES_FILENAME, voices_path)

    return onnx_path, voices_path


# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------

_SENTENCE_SPLIT_RE = re.compile(
    r'(?<=[.!?])\s+'        # after sentence-ending punctuation
    r'|(?<=\n)\s*\n+',      # or blank-line paragraph break
    re.MULTILINE,
)

# Longest sentence (in words) to send to Kokoro as a single call.
# Sentences longer than this are split at clause boundaries or word-count.
_MAX_TTS_WORDS = 40


def _split_into_tts_chunks(text: str) -> list[str]:
    """
    Split text into TTS-friendly chunks.

    Rules:
    1. Split on sentence endings (.!?) and paragraph breaks.
    2. Any remaining chunk > _MAX_TTS_WORDS words is split on commas/semicolons,
       then on raw word count if still too long.
    3. Empty chunks are discarded.
    """
    # Normalise whitespace / newlines
    text = text.strip()
    text = re.sub(r'\r\n', '\n', text)
    text = re.sub(r'[ \t]+', ' ', text)

    raw_sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(text) if s.strip()]
    if not raw_sentences:
        raw_sentences = [text]

    chunks: list[str] = []
    for sentence in raw_sentences:
        words = sentence.split()
        if len(words) <= _MAX_TTS_WORDS:
            chunks.append(sentence)
            continue

        # Try splitting on commas / semicolons first
        sub_parts = re.split(r'(?<=[,;])\s+', sentence)
        for part in sub_parts:
            part_words = part.split()
            if len(part_words) <= _MAX_TTS_WORDS:
                chunks.append(part)
            else:
                # Hard split every _MAX_TTS_WORDS words
                for i in range(0, len(part_words), _MAX_TTS_WORDS):
                    chunks.append(' '.join(part_words[i:i + _MAX_TTS_WORDS]))

    return [c for c in chunks if c.strip()]


# ---------------------------------------------------------------------------
# Kokoro synthesis
# ---------------------------------------------------------------------------

def _load_kokoro(onnx_path: Path, voices_path: Path):
    """Load the Kokoro model.  Returns a Kokoro instance."""
    try:
        from kokoro_onnx import Kokoro
    except ImportError as exc:
        raise TTSError(
            "kokoro-onnx is required for story mode.\n"
            "  pip install kokoro-onnx\n"
            "  or:  uv add kokoro-onnx"
        ) from exc

    try:
        model = Kokoro(str(onnx_path), str(voices_path))
        log.info("Kokoro model loaded ✓")
        return model
    except Exception as exc:
        raise TTSModelNotFoundError(f"Failed to load Kokoro model: {exc}") from exc


def _synth_chunk(
    kokoro,
    text: str,
    voice: str,
    speed: float,
) -> np.ndarray:
    """Synthesise a single text chunk → float32 numpy array at 24 kHz."""
    try:
        samples, sr = kokoro.create(text, voice=voice, speed=speed, lang="en-us")
        if sr != KOKORO_SAMPLE_RATE:
            log.warning(f"Unexpected sample rate {sr} Hz (expected {KOKORO_SAMPLE_RATE})")
        return samples.astype(np.float32)
    except Exception as exc:
        raise TTSSynthesisError(f"Synthesis failed for chunk {text[:40]!r}: {exc}") from exc


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def list_voices() -> None:
    """Print all available Kokoro voices."""
    print("\nAvailable Kokoro voices:")
    print("─" * 52)
    for voice, desc in KOKORO_VOICES.items():
        print(f"  {voice:<14}  {desc}")
    print()


def generate_tts(
    text: str,
    voice: str = STORY_DEFAULT_VOICE,
    speed: float = STORY_DEFAULT_SPEED,
    output_path: Path | None = None,
) -> tuple[Path, list[SubtitleChunk]]:
    """
    Convert story text to speech using Kokoro TTS.

    Parameters
    ----------
    text        : full story text (plain text, any length)
    voice       : Kokoro voice name (default: af_bella)
    speed       : speech speed multiplier (0.5 = slower, 2.0 = faster)
    output_path : where to save the .wav file (None = auto temp file)

    Returns
    -------
    (wav_path, chunks)
        wav_path : Path to the generated .wav file
        chunks   : list[SubtitleChunk] with per-sentence text + timing
    """
    if not isinstance(text, str) or not text.strip():
        raise TTSError("text must be a non-empty string.")

    voice = voice.strip()
    if voice not in KOKORO_VOICES:
        available = ", ".join(sorted(KOKORO_VOICES))
        raise TTSVoiceError(
            f"Voice {voice!r} not found. Available voices:\n  {available}"
        )

    if not (0.1 <= speed <= 3.0):
        raise TTSError(f"speed must be between 0.1 and 3.0, got: {speed}")

    # ── load model ────────────────────────────────────────────────────────
    onnx_path, voices_path = _ensure_models()
    kokoro = _load_kokoro(onnx_path, voices_path)

    # ── split text → chunks ───────────────────────────────────────────────
    text_chunks = _split_into_tts_chunks(text)
    log.info(f"Story split into {len(text_chunks)} TTS chunk(s)  voice={voice}  speed={speed}x")

    # ── synthesise each chunk ─────────────────────────────────────────────
    all_samples:   list[np.ndarray]   = []
    subtitle_chunks: list[SubtitleChunk] = []
    current_time = 0.0

    for i, chunk_text in enumerate(text_chunks, 1):
        log.info(f"  [{i}/{len(text_chunks)}] Synthesising: {chunk_text[:60]!r} …")
        samples = _synth_chunk(kokoro, chunk_text, voice, speed)

        chunk_duration = len(samples) / KOKORO_SAMPLE_RATE
        subtitle_chunks.append(SubtitleChunk(
            text=chunk_text,
            start=current_time,
            end=current_time + chunk_duration,
        ))
        all_samples.append(samples)
        current_time += chunk_duration
        log.info(f"       → {chunk_duration:.2f}s  (total so far: {current_time:.2f}s)")

    total_duration = current_time
    log.info(f"TTS complete — total audio: {total_duration:.2f}s  ({len(subtitle_chunks)} subtitle chunks)")

    # ── concatenate all samples → save wav ────────────────────────────────
    full_audio = np.concatenate(all_samples, axis=0)

    if output_path is None:
        tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        output_path = Path(tmp.name)
        tmp.close()

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        import soundfile as sf
    except ImportError as exc:
        raise TTSError(
            "soundfile is required to save TTS audio.\n"
            "  pip install soundfile\n"
            "  or:  uv add soundfile"
        ) from exc

    sf.write(str(output_path), full_audio, KOKORO_SAMPLE_RATE)
    log.info(f"TTS audio saved → {output_path}  ({output_path.stat().st_size / 1024:.0f} KB)")

    return output_path, subtitle_chunks
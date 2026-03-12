"""
conftest.py — shared pytest fixtures.
All fixtures build synthetic assets in-memory; no real asset files needed.
"""

import io
import sys
import wave
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# ── asset builders ─────────────────────────────────────────────────────────

def _make_png(w: int = 400, h: int = 300, color=(200, 100, 50)) -> bytes:
    img = Image.new("RGB", (w, h), color)
    draw = ImageDraw.Draw(img)
    draw.text((20, 20), "gaming grind jpg\ngypsy puppy", fill=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def _make_wav(duration: float = 5.0, sr: int = 44100) -> bytes:
    t = np.linspace(0, duration, int(duration * sr), endpoint=False)
    samples = (np.sin(2 * np.pi * 440 * t) * 16000).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(samples.tobytes())
    return buf.getvalue()


# ── fixtures ───────────────────────────────────────────────────────────────

@pytest.fixture()
def png_square(tmp_path) -> Path:
    p = tmp_path / "square.png"
    p.write_bytes(_make_png(400, 400))
    return p


@pytest.fixture()
def png_wide(tmp_path) -> Path:
    p = tmp_path / "wide.png"
    p.write_bytes(_make_png(800, 300))
    return p


@pytest.fixture()
def png_tall(tmp_path) -> Path:
    p = tmp_path / "tall.png"
    p.write_bytes(_make_png(300, 800))
    return p


@pytest.fixture()
def png_rgba(tmp_path) -> Path:
    p = tmp_path / "rgba.png"
    img = Image.new("RGBA", (400, 400), (255, 80, 80, 180))
    img.save(p)
    return p


@pytest.fixture()
def wav_5s(tmp_path) -> Path:
    p = tmp_path / "audio_5s.wav"
    p.write_bytes(_make_wav(5.0))
    return p


@pytest.fixture()
def wav_2s(tmp_path) -> Path:
    p = tmp_path / "audio_2s.wav"
    p.write_bytes(_make_wav(2.0))
    return p

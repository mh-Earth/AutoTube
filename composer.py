"""
composer.py  —  MoviePy v2
Final assembly: composites background video, text overlay, meme image, and audio
into a 1080×1920 portrait MP4 ready for YouTube Shorts / TikTok / Reels.

Layer order (bottom → top):
  [1] background video
  [2] semi-transparent text bar + text
  [3] meme image
"""

from pathlib import Path
from typing import Optional

from moviepy import CompositeVideoClip, AudioFileClip, VideoFileClip, ImageClip

from config import VIDEO_FPS, OUTPUT_CODEC, OUTPUT_AUDIO_CODEC
from utils import get_logger, ensure_dir, timestamped_filename, format_duration

log = get_logger(__name__)


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class ComposerError(Exception):
    """Base exception for video composition errors."""

class RenderError(ComposerError):
    """Final render / export failed."""


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def compose_video(
    background: VideoFileClip,
    meme_overlay: ImageClip,
    audio: AudioFileClip,
    output_dir: Path,
    filename: str | None = None,
    text_overlay: Optional[ImageClip] = None,
) -> Path:
    """
    Composite all layers, attach audio, and export to MP4.

    Layer order (bottom → top):
      1. background video
      2. text_overlay  (semi-transparent bar + text)  ← optional
      3. meme_overlay  (meme image centered)

    Parameters
    ----------
    background   : prepared 1080×1920 background VideoFileClip
    meme_overlay : centered meme ImageClip
    audio        : trimmed & faded AudioFileClip
    output_dir   : directory to write the final video
    filename     : output filename (without extension)
    text_overlay : optional semi-transparent text bar ImageClip

    Returns
    -------
    Path to the exported MP4 file.
    """
    ensure_dir(output_dir)

    filename = filename or timestamped_filename("meme_video", "mp4")
    if not filename.endswith(".mp4"):
        filename += ".mp4"

    output_path = output_dir / filename

    log.info("Compositing video ...")
    log.info(f"  Background   : {background.size[0]}×{background.size[1]}"
             f"  {format_duration(background.duration)}")
    if text_overlay:
        log.info(f"  Text overlay : enabled")
    log.info(f"  Meme overlay : {meme_overlay.size[0]}×{meme_overlay.size[1]}")
    log.info(f"  Audio        : {format_duration(audio.duration)}")

    try:
        # Build layer stack — order matters (last = on top)
        layers = [background]
        if text_overlay is not None:
            layers.append(text_overlay)
        layers.append(meme_overlay)

        composite = CompositeVideoClip(layers, size=background.size)

        # Attach audio explicitly (required in MoviePy v2)
        final = composite.with_audio(audio).with_duration(background.duration)

        log.info(f"Rendering → {output_path.name} ...")

        final.write_videofile(
            str(output_path),
            fps=VIDEO_FPS,
            codec=OUTPUT_CODEC,
            audio_codec=OUTPUT_AUDIO_CODEC,
            audio=True,
            logger=None,
        )

    except Exception as exc:
        raise RenderError(
            f"Failed to render video to '{output_path}': {exc}"
        ) from exc
    finally:
        clips_to_close = [background, meme_overlay, audio]
        if text_overlay:
            clips_to_close.append(text_overlay)
        for clip in clips_to_close:
            try:
                clip.close()
            except Exception:
                pass

    log.info(f"Done! Saved to: {output_path}")
    return output_path


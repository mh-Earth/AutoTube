"""
main.py
Entry point — orchestrates the full meme video generation pipeline:
  1. Pick a random background video from assets/backgrounds/
  2. Fetch & download a meme from Reddit
  3. Pick a random music track from assets/music/
  4. Compose and export the final portrait video
"""

import argparse
import sys
import tempfile
from pathlib import Path

# Allow running this file directly: python main.py
# Adds the src/ directory to the path so the package is discoverable
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from audio import prepare_audio, AudioError
from background_video import prepare_background, BackgroundVideoError
from composer import compose_video, ComposerError
from config import (
    BACKGROUNDS_DIR,
    MUSIC_DIR,
    OUTPUT_DIR,
    DEFAULT_SUBREDDITS,
    AUDIO_EXTENSIONS,
    TEXT_OVERLAY_OPACITY,
    TEXT_POSITION,
)
from overlay import create_meme_overlay, OverlayError
from reddit import fetch_and_download_memes, RedditError
from text_overlay import create_text_overlay, TextOverlayError
from utils import (
    get_logger,
    pick_random_asset,
    ensure_dir,
    cleanup_temp_files,
    format_duration,
)

# video extensions live in background_video to avoid circular imports
from background_video import VIDEO_EXTENSIONS

log = get_logger(__name__)


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------

def generate_video(
    duration: float = 30.0,
    subreddits: list[str] | None = None,
    sort: str = "hot",
    output_name: str | None = None,
    text: str | None = None,
    text_position: str = TEXT_POSITION,
    text_opacity: float = TEXT_OVERLAY_OPACITY,
) -> Path:
    """
    Run the full pipeline and return the path to the generated MP4.

    Parameters
    ----------
    duration      : output video length in seconds
    subreddits    : subreddit(s) to pull memes from
    sort          : Reddit sort order ("hot" | "top" | "new" | "rising")
    output_name   : optional filename (no extension) for the output file
    text          : optional text to display on a semi-transparent bar
    text_position : "top" or "bottom"
    text_opacity  : bar transparency 0.0–1.0
    """
    subreddits = subreddits or DEFAULT_SUBREDDITS

    log.info("=" * 55)
    log.info(" Meme Video Generator")
    log.info(f" Duration  : {format_duration(duration)}")
    log.info(f" Subreddits: {', '.join(subreddits)}")
    log.info(f" Sort      : {sort}")
    if text:
        log.info(f" Text      : \"{text[:50]}\"  [{text_position}, opacity={text_opacity}]")
    log.info("=" * 55)

    # ------------------------------------------------------------------ #
    # 1. Background video
    # ------------------------------------------------------------------ #
    log.info("[1/4] Preparing background video ...")
    bg_path = pick_random_asset(BACKGROUNDS_DIR, VIDEO_EXTENSIONS)
    log.info(f"      Selected: {bg_path.name}")
    background = prepare_background(str(bg_path), duration)

    # ------------------------------------------------------------------ #
    # 2. Reddit meme
    # ------------------------------------------------------------------ #
    log.info("[2/4] Fetching meme from Reddit ...")
    with tempfile.TemporaryDirectory(prefix="meme_dl_") as tmp_dir:
        memes = fetch_and_download_memes(
            download_dir=Path(tmp_dir),
            subreddits=subreddits,
            sort=sort,
            max_downloads=1,
        )
        meme = memes[0]
        log.info(f"      r/{meme.subreddit}: \"{meme.title[:60]}\"")
        log.info(f"      Score: {meme.score:,}  |  {meme.url}")

        # ---------------------------------------------------------------- #
        # 3. Audio
        # ---------------------------------------------------------------- #
        log.info("[3/4] Preparing music ...")
        music_path = pick_random_asset(MUSIC_DIR, AUDIO_EXTENSIONS)
        log.info(f"      Selected: {music_path.name}")
        audio = prepare_audio(str(music_path), duration)

        # ---------------------------------------------------------------- #
        # 4. Overlay + compose
        # ---------------------------------------------------------------- #
        log.info("[4/4] Compositing & rendering ...")
        meme_clip = create_meme_overlay(str(meme.local_path), duration)

        # Build optional text overlay
        text_clip = None
        if text:
            text_clip = create_text_overlay(
                text=text,
                duration=duration,
                position=text_position,
                opacity=text_opacity,
            )

        ensure_dir(OUTPUT_DIR)
        output_path = compose_video(
            background=background,
            meme_overlay=meme_clip,
            audio=audio,
            output_dir=OUTPUT_DIR,
            filename=output_name,
            text_overlay=text_clip,
        )

    cleanup_temp_files()
    log.info(f"\n✓ Video saved to: {output_path}")
    return output_path


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate a viral short-form video from a Reddit meme.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--duration", "-d",
        type=float,
        default=30.0,
        help="Output video length in seconds",
    )
    parser.add_argument(
        "--subreddits", "-s",
        nargs="+",
        default=DEFAULT_SUBREDDITS,
        help="Subreddit(s) to pull memes from",
    )
    parser.add_argument(
        "--sort",
        choices=["hot", "top", "new", "rising"],
        default="hot",
        help="Reddit post sort order",
    )
    parser.add_argument(
        "--output", "-o",
        default=None,
        help="Output filename without extension (default: timestamped)",
    )
    parser.add_argument(
        "--text", "-t",
        default=None,
        help="Text to display on a semi-transparent bar (optional)",
    )
    parser.add_argument(
        "--text-position",
        choices=["top", "bottom"],
        default=TEXT_POSITION,
        help="Position of the text bar",
    )
    parser.add_argument(
        "--text-opacity",
        type=float,
        default=TEXT_OVERLAY_OPACITY,
        help="Opacity of the black bar behind the text (0.0–1.0)",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()

    try:
        generate_video(
            duration=args.duration,
            subreddits=args.subreddits,
            sort=args.sort,
            output_name=args.output,
            text=args.text,
            text_position=args.text_position,
            text_opacity=args.text_opacity,
        )
    except BackgroundVideoError as exc:
        log.error(f"Background video error: {exc}")
        sys.exit(1)
    except RedditError as exc:
        log.error(f"Reddit error: {exc}")
        sys.exit(1)
    except AudioError as exc:
        log.error(f"Audio error: {exc}")
        sys.exit(1)
    except OverlayError as exc:
        log.error(f"Overlay error: {exc}")
        sys.exit(1)
    except TextOverlayError as exc:
        log.error(f"Text overlay error: {exc}")
        sys.exit(1)
    except ComposerError as exc:
        log.error(f"Compose/render error: {exc}")
        sys.exit(1)
    except KeyboardInterrupt:
        log.info("Interrupted by user.")
        sys.exit(0)
    except Exception as exc:
        log.error(f"Unexpected error: {exc}", exc_info=True)
        sys.exit(1)
    finally:
        cleanup_temp_files()


if __name__ == "__main__":
    main()

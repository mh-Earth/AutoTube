"""
main.py
Entry point — orchestrates the full meme video generation pipeline.
"""

import argparse
import sys
import tempfile
from pathlib import Path

# Allow running directly: python main.py
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from audio import prepare_audio, AudioError
from background_video import (
    prepare_background, BackgroundVideoError, VIDEO_EXTENSIONS,
)
from composer import compose_video, compose_split_video, compose_dual_video, ComposerError, list_encoders
from config import (
    BACKGROUNDS_DIR,
    MUSIC_DIR,
    OUTPUT_DIR,
    DEFAULT_SUBREDDITS,
    AUDIO_EXTENSIONS,
    DEFAULT_AUDIO_VOLUME,
    DEFAULT_AUDIO_FADEIN,
    DEFAULT_AUDIO_FADEOUT,
    # Text overlay
    TEXT_OVERLAY_OPACITY, TEXT_OVERLAY_MODE, TEXT_POSITION, TEXT_FONT_SIZE,
    TEXT_FONT_PATH, TEXT_COLOR, TEXT_DEFAULT,
    TEXT_SHADOW_ENABLED, TEXT_SHADOW_COLOR, TEXT_SHADOW_OFFSET, TEXT_SHADOW_BLUR,
    TEXT_BLUR_RADIUS, TEXT_STROKE_WIDTH, TEXT_STROKE_COLOR,
    # Meme overlay
    MEME_SCALE, MEME_BRIGHTNESS,
    MEME_BORDER_WIDTH, MEME_BORDER_COLOR, MEME_BORDER_RADIUS,
    # Split layout
    GAMEPLAY_DIR, SLIDE_DURATION, SLIDE_TRANSITION, SPLIT_RENDER_FPS,
    # Dual layout
    DUAL_FOCUS_DIR, DUAL_DISTRACTION_DIR, DUAL_BG_DIR,
    # Render
    OUTPUT_PRESET,
)
from gameplay_video import prepare_gameplay, GameplayVideoError
from dual_video import (
    prepare_focus_video, prepare_distraction_video, make_seam_gradient,
    prepare_dual_background,
    DualVideoError, FocusVideoNotFoundError, FocusVideoLoadError, DistractionVideoError,
)
from slideshow import create_meme_slideshow, SlideshowError
from overlay import create_meme_overlay, OverlayError
from reddit import fetch_and_download_memes, RedditError
from text_overlay import create_text_overlay, TextOverlayError
from utils import (
    get_logger,
    pick_random_asset,
    resolve_asset_path,
    ensure_dir,
    cleanup_temp_files,
    format_duration,
)

log = get_logger(__name__)


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------

def generate_video(
    duration: float = 30.0,
    subreddits: list[str] | None = None,
    sort: str = "hot",
    output_name: str | None = None,
    # Asset overrides
    video_path: str | None = None,
    audio_path: str | None = None,
    video_start: float | None = None,
    audio_start: float | None = None,
    # Audio settings
    audio_volume: float = DEFAULT_AUDIO_VOLUME,
    audio_fade_in: float = DEFAULT_AUDIO_FADEIN,
    audio_fade_out: float = DEFAULT_AUDIO_FADEOUT,
    # Text overlay
    text: str | None = TEXT_DEFAULT,
    text_position: str = TEXT_POSITION,
    text_opacity: float = TEXT_OVERLAY_OPACITY,
    text_overlay_mode: str = TEXT_OVERLAY_MODE,
    text_font_size: int = TEXT_FONT_SIZE,
    text_font_path: str | None = TEXT_FONT_PATH,
    text_color: tuple = TEXT_COLOR,
    shadow_enabled: bool = TEXT_SHADOW_ENABLED,
    shadow_color: tuple = TEXT_SHADOW_COLOR,
    shadow_offset: tuple = TEXT_SHADOW_OFFSET,
    shadow_blur: int = TEXT_SHADOW_BLUR,
    text_blur_radius: int = TEXT_BLUR_RADIUS,
    stroke_width: int = TEXT_STROKE_WIDTH,
    stroke_color: tuple = TEXT_STROKE_COLOR,
    # Meme effects
    meme_scale: float = MEME_SCALE,
    meme_brightness: float = MEME_BRIGHTNESS,
    meme_border_width: int = MEME_BORDER_WIDTH,
    meme_border_color: tuple = MEME_BORDER_COLOR,
    meme_border_radius: int = MEME_BORDER_RADIUS,
    # Split layout
    layout: str = "full",                       # "full" | "split" | "dual"
    gameplay_path: str | list[str] | None = None,
    gameplay_start: float | None = None,
    gameplay_speed: float = 1.0,
    slide_duration: float = SLIDE_DURATION,
    slide_transition: float = SLIDE_TRANSITION,
    meme_count: int | None = None,
    # Dual layout
    focus_path: str | None = None,              # left/main video (None = random from dual/focus/)
    focus_start: float | None = None,           # start offset in focus video
    focus_max_duration: float | None = None,    # cap duration (None = full length)
    distraction_path: str | list[str] | None = None,  # right video(s)
    distraction_start: float | None = None,
    distraction_speed: float = 1.0,
    loop_distraction: bool = False,   # False = stitch others from dual/distraction/; True = repeat same clip
    dual_bg_path: str | None = None,   # background image path (None = random from dual/backgrounds/; "none" = plain black)
    render_preset: str = OUTPUT_PRESET,
    force_cpu: bool = False,
) -> Path:
    """
    Run the full pipeline and return the path to the generated MP4.

    Parameters
    ----------
    duration      : output video length in seconds
    subreddits    : subreddit(s) to pull memes from
    sort          : Reddit listing sort order
    output_name   : optional output filename (no extension)
    video_path    : use this specific background video instead of random
    audio_path    : use this specific audio file instead of random
    video_start   : start time in seconds for the background video (None = random)
    audio_start   : start time in seconds for the audio (None = random)
    text          : text displayed on the overlay
    text_position : "top" or "bottom"
    text_opacity  : overlay opacity 0.0-1.0
    text_font_size: font size in pixels
    text_font_path: path to .ttf/.otf font (None = auto)
    text_color    : RGB tuple for text color
    """
    subreddits = subreddits or DEFAULT_SUBREDDITS

    if layout not in ("full", "split", "dual"):
        raise ValueError(f"layout must be 'full', 'split', or 'dual', got: {layout!r}")

    import math
    n_memes = meme_count or (
        math.ceil(duration / slide_duration) if layout == "split" else 1
    )
    n_memes = max(1, n_memes)

    # Dual layout: duration comes from the focus video, not from `duration` arg
    # We still need 1 meme fetched for the text overlay context (or none if text disabled)
    if layout == "dual":
        n_memes = 1

    log.info("=" * 55)
    log.info(" Meme Video Generator")
    log.info(f" Layout     : {layout.upper()}")
    log.info(f" Duration   : {format_duration(duration)}")
    log.info(f" Subreddits : {', '.join(subreddits)}")
    log.info(f" Sort       : {sort}")
    if layout == "split":
        log.info(f" Memes      : {n_memes}  ×  {slide_duration}s each")
        log.info(f" Gameplay   : {gameplay_path or '(random from assets/gameplay)'}")
    if layout == "dual":
        if focus_path:
            log.info(f" Focus      : {focus_path}" + (f" @ {focus_start}s" if focus_start else ""))
        else:
            log.info(" Focus      : (random from assets/dual/focus/)")
        log.info(f" Distraction: {distraction_path or '(random from assets/dual/distraction/)'}  loop={loop_distraction}")
    if video_path:
        log.info(f" Video      : {video_path}" + (f" @ {video_start}s" if video_start is not None else " (random start)"))
    if audio_path:
        log.info(f" Audio      : {audio_path}" + (f" @ {audio_start}s" if audio_start is not None else " (random start)"))
    if text:
        log.info(f" Text       : \"{text[:50]}\"  [{text_position}, opacity={text_opacity}]")
    log.info("=" * 55)

    # ------------------------------------------------------------------ #
    # DUAL layout — completely different pipeline
    # ------------------------------------------------------------------ #
    if layout == "dual":
        log.info("[1/3] Preparing focus (left) video ...")
        if focus_path:
            resolved_focus = resolve_asset_path(focus_path, DUAL_FOCUS_DIR)
        else:
            resolved_focus = pick_random_asset(DUAL_FOCUS_DIR, VIDEO_EXTENSIONS)
            log.info(f"      Focus : {resolved_focus.name}  (random from assets/dual/focus/)")
        focus_clip, focus_audio, actual_duration = prepare_focus_video(
            str(resolved_focus),
            max_duration=focus_max_duration,
            start=focus_start,
        )
        log.info(f"      Duration from focus video: {format_duration(actual_duration)}")

        log.info("[2/3] Preparing distraction (right) video ...")
        if distraction_path:
            if isinstance(distraction_path, list):
                resolved_distraction = [
                    str(resolve_asset_path(p, DUAL_DISTRACTION_DIR)) for p in distraction_path
                ]
            else:
                resolved_distraction = str(resolve_asset_path(distraction_path, DUAL_DISTRACTION_DIR))
        else:
            resolved_distraction = None  # auto-pick from assets/dual/distraction/

        distraction_clip = prepare_distraction_video(
            resolved_distraction,
            duration=actual_duration,
            start=distraction_start,
            speed=distraction_speed,
            loop=loop_distraction,
        )

        log.info("[3/3] Compositing & rendering ...")

        # Text overlay — default to strip so it doesn't dim the video panels
        text_clip = None
        if text:
            effective_mode = text_overlay_mode
            if text_overlay_mode == TEXT_OVERLAY_MODE:
                effective_mode = "strip"
            text_clip = create_text_overlay(
                text=text, duration=actual_duration,
                position=text_position, opacity=text_opacity,
                overlay_mode=effective_mode,
                font_size=text_font_size, font_path=text_font_path,
                text_color=text_color, shadow_enabled=shadow_enabled,
                shadow_color=shadow_color, shadow_offset=shadow_offset,
                shadow_blur=shadow_blur, text_blur_radius=text_blur_radius,
                stroke_width=stroke_width, stroke_color=stroke_color,
            )

        seam = make_seam_gradient(duration=actual_duration)

        # Background image — None = auto-pick; "none" sentinel = plain black
        dual_bg = None
        if dual_bg_path != "none":
            resolved_bg = (
                str(resolve_asset_path(dual_bg_path, DUAL_BG_DIR))
                if dual_bg_path
                else None
            )
            dual_bg = prepare_dual_background(resolved_bg, duration=actual_duration)

        ensure_dir(OUTPUT_DIR)

        output_path = compose_dual_video(
            focus=focus_clip,
            distraction=distraction_clip,
            seam=seam,
            audio=focus_audio,
            duration=actual_duration,
            output_dir=OUTPUT_DIR,
            filename=output_name,
            background=dual_bg,
            text_overlay=text_clip,
            preset=render_preset,
            force_cpu=force_cpu,
        )

        cleanup_temp_files()
        log.info(f"\n✓ Video saved to: {output_path}")
        return output_path

    # ------------------------------------------------------------------ #
    # FULL / SPLIT layouts — standard pipeline
    # ------------------------------------------------------------------ #

    # 1. Background video
    log.info("[1/4] Preparing background video ...")
    if video_path:
        resolved_video = resolve_asset_path(video_path, BACKGROUNDS_DIR)
        log.info(f"      Using: {resolved_video}")
        bg = prepare_background(str(resolved_video), duration, start=video_start)
    else:
        bg_path = pick_random_asset(BACKGROUNDS_DIR, VIDEO_EXTENSIONS)
        log.info(f"      Selected: {bg_path.name}")
        bg = prepare_background(str(bg_path), duration, start=video_start)

    # 2. Reddit memes
    log.info(f"[2/4] Fetching {n_memes} meme(s) from Reddit ...")
    with tempfile.TemporaryDirectory(prefix="meme_dl_") as tmp_dir:
        memes = fetch_and_download_memes(
            download_dir=Path(tmp_dir),
            subreddits=subreddits,
            sort=sort,
            max_downloads=n_memes,
        )
        for i, meme in enumerate(memes):
            log.info(f"      [{i+1}] r/{meme.subreddit}: \"{meme.title[:55]}\"")

        # 3. Audio
        log.info("[3/4] Preparing music ...")
        if audio_path:
            resolved_audio = resolve_asset_path(audio_path, MUSIC_DIR)
            log.info(f"      Using: {resolved_audio}")
            audio = prepare_audio(str(resolved_audio), duration,
                                  volume=audio_volume, start=audio_start,
                                  fade_in=audio_fade_in, fade_out=audio_fade_out)
        else:
            music_path = pick_random_asset(MUSIC_DIR, AUDIO_EXTENSIONS)
            log.info(f"      Selected: {music_path.name}")
            audio = prepare_audio(str(music_path), duration,
                                  volume=audio_volume, start=audio_start,
                                  fade_in=audio_fade_in, fade_out=audio_fade_out)

        # 4. Overlay + compose
        log.info("[4/4] Compositing & rendering ...")

        # Text overlay — strip mode auto-applied in split layout
        text_clip = None
        if text:
            effective_mode = text_overlay_mode
            if layout == "split" and text_overlay_mode == TEXT_OVERLAY_MODE:
                effective_mode = "strip"
            text_clip = create_text_overlay(
                text=text, duration=duration,
                position=text_position, opacity=text_opacity,
                overlay_mode=effective_mode,
                font_size=text_font_size, font_path=text_font_path,
                text_color=text_color, shadow_enabled=shadow_enabled,
                shadow_color=shadow_color, shadow_offset=shadow_offset,
                shadow_blur=shadow_blur, text_blur_radius=text_blur_radius,
                stroke_width=stroke_width, stroke_color=stroke_color,
            )

        ensure_dir(OUTPUT_DIR)

        if layout == "split":
            # Slideshow (top panel)
            slideshow = create_meme_slideshow(
                image_paths=[str(m.local_path) for m in memes],
                total_duration=duration,
                slide_duration=slide_duration,
                transition_duration=slide_transition,
                fps=SPLIT_RENDER_FPS,
                brightness=meme_brightness,
                border_width=meme_border_width,
                border_color=meme_border_color,
                border_radius=meme_border_radius,
            )

            # Gameplay video (bottom panel)
            if gameplay_path:
                if isinstance(gameplay_path, list):
                    resolved_gameplay = [str(resolve_asset_path(p, GAMEPLAY_DIR)) for p in gameplay_path]
                    log.info(f"  Gameplay   : {len(resolved_gameplay)} file(s) to stitch")
                else:
                    resolved_gameplay = str(resolve_asset_path(gameplay_path, GAMEPLAY_DIR))
            else:
                resolved_gameplay = str(pick_random_asset(GAMEPLAY_DIR, VIDEO_EXTENSIONS))
                log.info(f"  Gameplay   : {Path(resolved_gameplay).name}  (random)")

            gameplay = prepare_gameplay(
                resolved_gameplay, duration,
                start=gameplay_start,
                speed=gameplay_speed,
            )

            output_path = compose_split_video(
                background=bg,
                gameplay=gameplay,
                slideshow=slideshow,
                audio=audio,
                output_dir=OUTPUT_DIR,
                filename=output_name,
                text_overlay=text_clip,
                preset=render_preset,
                force_cpu=force_cpu,
            )

        else:
            # Full screen — single meme overlay
            meme_clip = create_meme_overlay(
                str(memes[0].local_path), duration,
                scale=meme_scale,
                brightness=meme_brightness,
                border_width=meme_border_width,
                border_color=meme_border_color,
                border_radius=meme_border_radius,
            )
            output_path = compose_video(
                background=bg,
                meme_overlay=meme_clip,
                audio=audio,
                output_dir=OUTPUT_DIR,
                filename=output_name,
                text_overlay=text_clip,
                preset=render_preset,
                force_cpu=force_cpu,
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

    # --- Core ---
    parser.add_argument("--duration", "-d", type=float, default=30.0,
        help="Output video length in seconds")
    parser.add_argument("--subreddits", "-s", nargs="+", default=DEFAULT_SUBREDDITS,
        help="Subreddit(s) to pull memes from")
    parser.add_argument("--sort", choices=["hot", "top", "new", "rising"], default="hot",
        help="Reddit post sort order")
    parser.add_argument("--output", "-o", default=None,
        help="Output filename without extension (default: timestamped)")

    # --- Asset overrides ---
    asset = parser.add_argument_group("asset overrides")
    asset.add_argument("--video", "-v", default=None,
        help="Background video filename or absolute path")
    asset.add_argument("--audio", "-a", default=None,
        help="Audio/music filename or absolute path")
    asset.add_argument("--video-start", type=float, default=None,
        help="Start time in seconds for the background video (default: random)")
    asset.add_argument("--audio-start", type=float, default=None,
        help="Start time in seconds for the audio track (default: random)")
    asset.add_argument("--volume", type=float, default=DEFAULT_AUDIO_VOLUME,
        help="Audio volume multiplier (1.0=original, 0.5=half, 1.5=louder)")
    asset.add_argument("--fade-in", type=float, default=DEFAULT_AUDIO_FADEIN,
        help="Audio fade-in duration in seconds (0 to disable)")
    asset.add_argument("--fade-out", type=float, default=DEFAULT_AUDIO_FADEOUT,
        help="Audio fade-out duration in seconds (0 to disable)")

    # --- Split layout ---
    split = parser.add_argument_group("split layout")
    split.add_argument("--layout", choices=["full", "split", "dual"], default="full",
        help="'full' = single meme fullscreen, 'split' = slideshow+gameplay, 'dual' = side-by-side focus+distraction")
    split.add_argument("--gameplay", nargs="+", default=None,
        help="Gameplay video(s) for the bottom panel (split layout). "
             "Pass one or more filenames; defaults to random from assets/gameplay/")
    split.add_argument("--gameplay-start", type=float, default=None,
        help="Start time in seconds within the first gameplay video (default: random)")
    split.add_argument("--gameplay-speed", type=float, default=1.0,
        help="Gameplay playback speed multiplier (default: 1.0)")
    split.add_argument("--slide-duration", type=float, default=SLIDE_DURATION,
        help=f"Seconds each meme is shown in the slideshow (default: {SLIDE_DURATION})")
    split.add_argument("--slide-transition", type=float, default=SLIDE_TRANSITION,
        help=f"Cross-fade between slides in seconds (0=hard cut, default: {SLIDE_TRANSITION})")
    split.add_argument("--meme-count", type=int, default=None,
        help="Number of memes to fetch (default: auto)")

    # --- Dual layout ---
    dual = parser.add_argument_group("dual layout (side-by-side)")
    dual.add_argument("--focus", default=None,
        help="[dual] Focus video for the LEFT panel (filename or path). "
             "Resolved against assets/dual/focus/. "
             "Omit to pick a random video from that folder.")
    dual.add_argument("--focus-start", type=float, default=None,
        help="[dual] Start offset in the focus video in seconds (default: 0)")
    dual.add_argument("--focus-max-duration", type=float, default=None,
        help="[dual] Cap the focus video to this many seconds (default: full length)")
    dual.add_argument("--distraction", nargs="+", default=None,
        help="[dual] Distraction video(s) for the RIGHT panel (filename(s) or paths). "
             "Resolved against assets/dual/distraction/. "
             "Omit to pick a random video from that folder.")
    dual.add_argument("--distraction-start", type=float, default=None,
        help="[dual] Start offset in the first distraction clip (default: random)")
    dual.add_argument("--distraction-speed", type=float, default=1.0,
        help="[dual] Distraction playback speed multiplier (default: 1.0)")
    dual.add_argument("--loop-distraction", action="store_true", default=False,
        help="[dual] Loop the given distraction clip instead of stitching other "
             "clips from assets/dual/distraction/ when it is too short (default: stitch)")
    dual.add_argument("--dual-bg", default=None,
        help="[dual] Background image for the canvas (filename or path). "
             "Resolved against assets/dual/backgrounds/. "
             "Omit to pick a random image from that folder. "
             "Pass 'none' to use a plain black background.")

    # --- Text overlay ---
    txt = parser.add_argument_group("text overlay")
    txt.add_argument("--text", "-t", default=TEXT_DEFAULT,
        help="Text to display on the overlay")
    txt.add_argument("--text-position",
        choices=["top", "bottom", "left", "right"], default=TEXT_POSITION,
        help="Position of the text: top/bottom (horizontal) or left/right (vertical)")
    txt.add_argument("--text-opacity", type=float, default=TEXT_OVERLAY_OPACITY,
        help="Opacity of the background overlay (0.0-1.0)")
    txt.add_argument("--overlay-mode", choices=["full", "strip"], default=TEXT_OVERLAY_MODE,
        help="'full'=semi-transparent layer over entire canvas, 'strip'=band behind text only "
             "(split mode auto-uses strip)")
    txt.add_argument("--text-size", type=int, default=TEXT_FONT_SIZE,
        help="Font size in pixels")
    txt.add_argument("--text-font", default=TEXT_FONT_PATH,
        help="Path to a .ttf/.otf font file (default: auto)")
    txt.add_argument("--text-color", default=None,
        help="Text color as R,G,B e.g. '255,255,255'")

    # --- Text design ---
    txtd = parser.add_argument_group("text design")
    txtd.add_argument("--no-shadow", action="store_true",
        help="Disable text drop shadow")
    txtd.add_argument("--shadow-color", default=None,
        help="Shadow color as R,G,B (default: '0,0,0')")
    txtd.add_argument("--shadow-offset", default=None,
        help="Shadow offset as X,Y in pixels (default: '4,4')")
    txtd.add_argument("--shadow-blur", type=int, default=TEXT_SHADOW_BLUR,
        help="Shadow blur radius in pixels (0 = hard shadow)")
    txtd.add_argument("--text-blur", type=int, default=TEXT_BLUR_RADIUS,
        help="Blur the text itself (0 = sharp)")
    txtd.add_argument("--stroke-width", type=int, default=TEXT_STROKE_WIDTH,
        help="Text outline thickness in pixels (0 = no outline)")
    txtd.add_argument("--stroke-color", default=None,
        help="Outline color as R,G,B (default: '0,0,0')")

    # --- Meme design ---
    meme = parser.add_argument_group("meme design")
    meme.add_argument("--meme-brightness", type=float, default=MEME_BRIGHTNESS,
        help="Meme brightness (1.0=original, 0.5=darker, 1.5=brighter)")
    meme.add_argument("--meme-border", type=int, default=MEME_BORDER_WIDTH,
        help="Border thickness around meme in pixels (0 = no border)")
    meme.add_argument("--meme-border-color", default=None,
        help="Border color as R,G,B (default: '255,255,255')")
    meme.add_argument("--meme-border-radius", type=int, default=MEME_BORDER_RADIUS,
        help="Border corner rounding in pixels (0 = sharp)")

    # --- Render settings ---
    render = parser.add_argument_group("render settings")
    render.add_argument("--preset", default=OUTPUT_PRESET,
        choices=["ultrafast", "superfast", "veryfast", "faster", "fast", "medium", "slow"],
        help="x264 encoding speed preset. Only applies when using CPU encoding. "
             f"(default: {OUTPUT_PRESET})")
    render.add_argument("--cpu", action="store_true", default=False,
        help="Force CPU encoding (libx264) even if a GPU encoder is available")
    render.add_argument("--list-encoders", action="store_true", default=False,
        help="Probe and print all available encoders then exit")

    return parser.parse_args()


def _parse_color(value: str | None, default: tuple) -> tuple:
    if not value:
        return default
    try:
        parts = [int(v.strip()) for v in value.split(",")]
        if len(parts) != 3 or not all(0 <= p <= 255 for p in parts):
            raise ValueError
        return tuple(parts)
    except ValueError:
        raise ValueError(
            f"Invalid color '{value}'. Use R,G,B format e.g. '255,255,0' for yellow."
        )


def _parse_offset(value: str | None, default: tuple) -> tuple:
    if not value:
        return default
    try:
        parts = [int(v.strip()) for v in value.split(",")]
        if len(parts) != 2:
            raise ValueError
        return tuple(parts)
    except ValueError:
        raise ValueError(f"Invalid offset '{value}'. Use X,Y format e.g. '4,4'.")


def main() -> None:
    args = _parse_args()

    if args.list_encoders:
        list_encoders()
        return

    try:
        text_color    = _parse_color(args.text_color, TEXT_COLOR)
        shadow_color  = _parse_color(args.shadow_color, TEXT_SHADOW_COLOR)
        shadow_offset = _parse_offset(args.shadow_offset, TEXT_SHADOW_OFFSET)
        stroke_color  = _parse_color(args.stroke_color, TEXT_STROKE_COLOR)
        border_color  = _parse_color(args.meme_border_color, MEME_BORDER_COLOR)

        generate_video(
            duration=args.duration,
            subreddits=args.subreddits,
            sort=args.sort,
            output_name=args.output,
            video_path=args.video,
            audio_path=args.audio,
            video_start=args.video_start,
            audio_start=args.audio_start,
            audio_volume=args.volume,
            audio_fade_in=args.fade_in,
            audio_fade_out=args.fade_out,
            text=args.text,
            text_position=args.text_position,
            text_opacity=args.text_opacity,
            text_overlay_mode=args.overlay_mode,
            text_font_size=args.text_size,
            text_font_path=args.text_font,
            text_color=text_color,
            shadow_enabled=not args.no_shadow,
            shadow_color=shadow_color,
            shadow_offset=shadow_offset,
            shadow_blur=args.shadow_blur,
            text_blur_radius=args.text_blur,
            stroke_width=args.stroke_width,
            stroke_color=stroke_color,
            meme_brightness=args.meme_brightness,
            meme_border_width=args.meme_border,
            meme_border_color=border_color,
            meme_border_radius=args.meme_border_radius,
            # Split layout
            layout=args.layout,
            gameplay_path=args.gameplay[0] if args.gameplay and len(args.gameplay) == 1 else args.gameplay,
            gameplay_start=args.gameplay_start,
            gameplay_speed=args.gameplay_speed,
            slide_duration=args.slide_duration,
            slide_transition=args.slide_transition,
            meme_count=args.meme_count,
            # Dual layout
            focus_path=args.focus,
            focus_start=args.focus_start,
            focus_max_duration=args.focus_max_duration,
            distraction_path=args.distraction[0] if args.distraction and len(args.distraction) == 1 else args.distraction,
            distraction_start=args.distraction_start,
            distraction_speed=args.distraction_speed,
            loop_distraction=args.loop_distraction,
            dual_bg_path=None if args.dual_bg and args.dual_bg.lower() == 'none' else args.dual_bg,
            render_preset=args.preset,
            force_cpu=args.cpu,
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
    except GameplayVideoError as exc:
        log.error(f"Gameplay video error: {exc}")
        sys.exit(1)
    except DualVideoError as exc:
        log.error(f"Dual video error: {exc}")
        sys.exit(1)
    except SlideshowError as exc:
        log.error(f"Slideshow error: {exc}")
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
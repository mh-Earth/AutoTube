# 🎬 Meme Video Generator

Automatically generates viral short-form videos (YouTube Shorts / TikTok / Instagram Reels) by pulling memes from Reddit, overlaying them on background video footage, and mixing in background music.

Outputs **9:16 portrait videos** at 1080×1920 in three layout modes:

| Mode | Description |
|---|---|
| `full` | Single meme centered on a background video |
| `split` | Meme slideshow on top, gameplay/reaction video on bottom |
| `dual` | Two videos side-by-side — focus (left) + distraction (right) with a gradient seam |

---

## Table of Contents

- [Requirements](#requirements)
- [Installation](#installation)
- [Project Structure](#project-structure)
- [Reddit API Setup](#reddit-api-setup)
- [Adding Assets](#adding-assets)
- [Usage](#usage)
- [All CLI Options](#all-cli-options)
- [Layout Modes](#layout-modes)
- [Text Overlay](#text-overlay)
- [Gameplay Video Control](#gameplay-video-control)
- [Dual Layout Control](#dual-layout-control)
- [Audio Options](#audio-options)
- [Meme Effects](#meme-effects)
- [Render Settings](#render-settings)
- [Examples](#examples)

---

## Requirements

- Python 3.11+
- [uv](https://github.com/astral-sh/uv) package manager
- `ffmpeg` installed and on your `PATH` (required by MoviePy)
- A Reddit API application (free) — see [Reddit API Setup](#reddit-api-setup)

---

## Installation

```bash
# Clone the repo
git clone <repo-url>
cd meme-video-generator

# Install dependencies with uv
uv sync

# Copy the example env file and fill in your credentials
cp .env.example .env
```

---

## Project Structure

```
meme-video-generator/
├── .env                        # Reddit API credentials (never commit this)
├── .env.example                # Template for .env
├── pyproject.toml
├── README.md
│
├── assets/
│   ├── backgrounds/            # Background videos for full/split mode
│   ├── music/                  # Background music (.mp3, .wav, .aac, .m4a, .ogg)
│   ├── gameplay/               # Bottom-panel videos for split mode
│   └── dual/
│       ├── focus/              # Main/reaction videos for the LEFT panel in dual mode
│       ├── distraction/        # Filler clips for the RIGHT panel in dual mode
│       └── backgrounds/        # Background images shown behind both panels
│
├── output/                     # Generated videos appear here
│
└── src/meme_video_generator/
    ├── main.py                 # Entry point & CLI
    ├── config.py               # All constants and env vars
    ├── utils.py                # Shared helpers
    ├── reddit.py               # Reddit meme downloader (PRAW)
    ├── background_video.py     # Background clip prep
    ├── audio.py                # Music loader, trimmer, fader
    ├── overlay.py              # Meme image overlay
    ├── text_overlay.py         # Text overlay (emoji-aware)
    ├── slideshow.py            # Meme slideshow for split mode
    ├── gameplay_video.py       # Gameplay/bottom-panel video
    ├── dual_video.py           # Dual layout: focus + distraction panels
    └── composer.py             # Final video assembly + render
```

---

## Reddit API Setup

1. Go to [reddit.com/prefs/apps](https://www.reddit.com/prefs/apps)
2. Click **"Create another app…"** at the bottom
3. Select **"script"** as the type
4. Note the **client ID** (under the app name) and **client secret**

Fill in your `.env`:

```env
REDDIT_CLIENT_ID=your_client_id_here
REDDIT_CLIENT_SECRET=your_client_secret_here
REDDIT_USER_AGENT=meme-video-generator/0.1.0
```

---

## Adding Assets

Drop files into these folders — the app picks randomly from them unless you specify a file explicitly.

| Folder | Used by | Contents |
|---|---|---|
| `assets/backgrounds/` | `full`, `split` | Any video to use as a background |
| `assets/music/` | `full`, `split` | Background music tracks |
| `assets/gameplay/` | `split` | Gameplay / reaction clips for the bottom panel |
| `assets/dual/focus/` | `dual` | Main / reaction videos for the LEFT panel |
| `assets/dual/distraction/` | `dual` | Filler clips stitched into the RIGHT panel |
| `assets/dual/backgrounds/` | `dual` | Background images displayed behind both panels |

**Supported formats:**
- Video: `.mp4`, `.mov`, `.avi`, `.mkv`, `.webm`
- Audio: `.mp3`, `.wav`, `.aac`, `.m4a`, `.ogg`

---

## Usage

```bash
# Run directly
uv run python src/meme_video_generator/main.py [options]

# Or if installed as a script
uv run generate [options]
```

**Quickstart — 30-second full-screen video:**
```bash
uv run generate
```

**Split layout with gameplay video:**
```bash
uv run generate --layout split --duration 30
```

**Dual layout — focus video drives the duration:**
```bash
uv run generate --layout dual
```

---

## All CLI Options

### Core

| Flag | Default | Description |
|---|---|---|
| `--duration`, `-d` | `30` | Output length in seconds (ignored in `dual` mode — set by focus video) |
| `--subreddits`, `-s` | `memes dankmemes me_irl` | Subreddits to pull memes from (space-separated) |
| `--sort` | `hot` | Post sort: `hot`, `top`, `new`, `rising` |
| `--output`, `-o` | *(timestamped)* | Output filename without extension |

### Asset Overrides

| Flag | Default | Description |
|---|---|---|
| `--video`, `-v` | *(random)* | Background video filename or path (`full`/`split` only) |
| `--audio`, `-a` | *(random)* | Music filename or path (`full`/`split` only) |
| `--video-start` | *(random)* | Start time in seconds for background video |
| `--audio-start` | *(random)* | Start time in seconds for audio |
| `--volume` | `1.0` | Audio volume multiplier (`0.5` = quieter, `1.5` = louder) |
| `--fade-in` | `1.0` | Audio fade-in duration in seconds (`0` to disable) |
| `--fade-out` | `2.0` | Audio fade-out duration in seconds (`0` to disable) |

### Split Layout

| Flag | Default | Description |
|---|---|---|
| `--layout` | `full` | `full`, `split`, or `dual` |
| `--gameplay` | *(random)* | Gameplay video(s) — one filename, or multiple to stitch |
| `--gameplay-start` | *(random)* | Start offset in seconds within the first gameplay video |
| `--gameplay-speed` | `1.0` | Playback speed multiplier (`2.0` = 2× faster, `0.5` = half) |
| `--slide-duration` | `5.0` | Seconds each meme is shown in the slideshow |
| `--slide-transition` | `0.3` | Cross-fade duration between slides (`0` = hard cut) |
| `--meme-count` | *(auto)* | Number of memes to fetch |

### Dual Layout

| Flag | Default | Description |
|---|---|---|
| `--focus` | *(random from `dual/focus/`)* | Focus video for the LEFT panel — its length sets the output duration and its audio track is used |
| `--focus-start` | `0` | Start offset into the focus video in seconds |
| `--focus-max-duration` | *(full length)* | Cap the focus video to this many seconds |
| `--distraction` | *(random from `dual/distraction/`)* | Distraction video(s) for the RIGHT panel — pass one or multiple filenames |
| `--distraction-start` | *(random)* | Start offset in the first distraction clip |
| `--distraction-speed` | `1.0` | Distraction playback speed multiplier |
| `--loop-distraction` | off | Loop the given clip instead of stitching other clips from `dual/distraction/` when it is too short |
| `--dual-bg` | *(random from `dual/backgrounds/`)* | Background image for the canvas. Pass a filename/path, or `none` for plain black |

### Text Overlay

| Flag | Default | Description |
|---|---|---|
| `--text`, `-t` | `"Follow for more! 😂🔥"` | Text to display |
| `--text-position` | `bottom` | `top`, `bottom`, `left`, or `right` |
| `--text-opacity` | `0.55` | Background band opacity (`0.0`–`1.0`) |
| `--overlay-mode` | `full` | `full` = dark layer over entire canvas; `strip` = only behind text |
| `--text-size` | `52` | Font size in pixels |
| `--text-font` | *(auto)* | Path to a `.ttf` / `.otf` font file |
| `--text-color` | `255,255,255` | Text color as `R,G,B` |

### Text Effects

| Flag | Default | Description |
|---|---|---|
| `--no-shadow` | — | Disable drop shadow |
| `--shadow-color` | `0,0,0` | Shadow color as `R,G,B` |
| `--shadow-offset` | `4,4` | Shadow offset as `X,Y` in pixels |
| `--shadow-blur` | `6` | Shadow blur radius (`0` = hard shadow) |
| `--text-blur` | `0` | Blur the text itself (`0` = sharp) |
| `--stroke-width` | `2` | Outline thickness in pixels (`0` to disable) |
| `--stroke-color` | `0,0,0` | Outline color as `R,G,B` |

### Meme Effects

| Flag | Default | Description |
|---|---|---|
| `--meme-brightness` | `1.0` | Meme brightness (`<1.0` = darker, `>1.0` = brighter) |
| `--meme-border` | `0` | Border thickness in pixels (`0` to disable) |
| `--meme-border-color` | `255,255,255` | Border color as `R,G,B` |
| `--meme-border-radius` | `0` | Corner rounding in pixels |

### Render Settings

| Flag | Default | Description |
|---|---|---|
| `--preset` | `fast` | x264 speed preset: `ultrafast` `superfast` `veryfast` `faster` `fast` `medium` `slow` |
| `--cpu` | — | Force CPU encoding even if a GPU encoder is detected |
| `--list-encoders` | — | Probe and print all available encoders then exit |

---

## Layout Modes

### Full-Screen (`--layout full`)

```
┌─────────────────────────────┐
│                             │
│      background video       │
│                             │
│   ┌─────────────────────┐   │
│   │    meme image       │   │
│   └─────────────────────┘   │
│                             │
│   "Follow for more! 😂🔥"  │
└─────────────────────────────┘
```

One meme image is centered over the full-screen background video. Audio comes from a music file in `assets/music/`.

---

### Split (`--layout split`)

```
┌─────────────────────────────┐  y=0
│  20px padding               │
├─────────────────────────────┤  y=20
│                             │
│    MEME SLIDESHOW  1040×930 │  ← memes cycle every --slide-duration seconds
│                             │
├─────────────────────────────┤  y=950
│  20px gap                   │
├─────────────────────────────┤  y=970
│                             │
│    GAMEPLAY VIDEO  1040×930 │  ← gameplay / reaction footage
│                             │
├─────────────────────────────┤  y=1900
│  20px padding               │
└─────────────────────────────┘  y=1920
```

The top panel cycles through memes with optional cross-fade transitions. The bottom panel plays gameplay footage with speed control and automatic stitching. Audio comes from `assets/music/`.

Text overlay automatically switches to `strip` mode in split layout so neither panel is dimmed.

---

### Dual (`--layout dual`)

```
┌───────────────────────────────────────┐
│           (black background)          │
│  ┌──────────────┐  ┌──────────────┐   │
│  │              │░░│              │   │
│  │  FOCUS       │░░│ DISTRACTION  │  │  ← gradient seam
│  │  500×700     │░░│   500×700    │   │
│  │  (left)      │░░│   (right)    │   │
│  └──────────────┘  └──────────────┘   │
│           (black background)          │
└───────────────────────────────────────┘
  ←30px→    ←500→  ←20→  ←500→  ←30px→
```

Two panels sit side-by-side, vertically centered on a black canvas. A feathered dark gradient softens the seam between them.

**Key rules:**
- **Duration** is set by the focus video's length — `--duration` is ignored in dual mode.
- **Audio** is the focus video's own audio track — no separate music file is used.
- The distraction panel is stitched to exactly match the focus video's length and is hard-trimmed at the end, so it never runs longer than the focus video.
- **Background** is a full-canvas image loaded from `assets/dual/backgrounds/` (picked randomly if `--dual-bg` is omitted). Pass `--dual-bg none` for a plain black canvas.

**Panel sizing** is controlled in `config.py`:
```python
DUAL_PAD_X    = 30    # px from left/right canvas edge
DUAL_GAP      = 20    # px gap between the two panels
DUAL_PANEL_W  = 500   # px — auto-derived from padding + gap
DUAL_PANEL_H  = 700   # px — change this freely to adjust height
```
Panels are vertically centered automatically regardless of `DUAL_PANEL_H`.

---

## Text Overlay

Text is rendered with full **emoji support** using the color emoji font on your system (NotoColorEmoji on Linux, Segoe UI Emoji on Windows, Apple Color Emoji on macOS).

### Positions

| Value | Effect |
|---|---|
| `bottom` | Horizontal text at the bottom of the canvas |
| `top` | Horizontal text at the top |
| `left` | Text rotated 90° along the left edge (reads bottom → top) |
| `right` | Text rotated 90° along the right edge (reads top → bottom) |

### Overlay modes

| Value | Effect |
|---|---|
| `full` | A semi-transparent dark layer covers the entire canvas |
| `strip` | Only a narrow band directly behind the text is darkened |

`strip` is automatically used in `split` and `dual` modes to keep both panels clearly visible. Override with `--overlay-mode full`.

---

## Gameplay Video Control

The `--gameplay` flag accepts one or more filenames from `assets/gameplay/` (or absolute paths).

**Single video — auto-expands when too short:**

If the clip is shorter than `--duration`, the generator pulls additional videos from `assets/gameplay/` and stitches them together automatically.

```bash
uv run generate --layout split --gameplay subway_surfers.mp4
```

**Multiple videos — stitched in order:**

```bash
uv run generate --layout split \
  --gameplay clip1.mp4 clip2.mp4 clip3.mp4
```

**Speed control:**

```bash
# 1.5× faster — more content in the same duration
uv run generate --layout split --gameplay-speed 1.5

# 0.75× slower — stretches content
uv run generate --layout split --gameplay-speed 0.75
```

---

## Dual Layout Control

### Asset folders

| Folder | Purpose |
|---|---|
| `assets/dual/focus/` | Your main / reaction / commentary videos |
| `assets/dual/distraction/` | Your filler clips (Subway Surfers, Minecraft, etc.) |

Both folders are picked from randomly when `--focus` / `--distraction` flags are omitted.

### How the distraction panel fills time

By default, when the distraction clip is shorter than the focus video the generator stitches other clips from `assets/dual/distraction/` in random order until the duration is filled — different footage each segment, no repetition. Pass `--loop-distraction` to repeat the same clip instead.

```bash
# Default — stitches other clips from assets/dual/distraction/ as needed
uv run generate --layout dual --distraction subway_surfers.mp4

# Opt-in — loop the same clip
uv run generate --layout dual --distraction subway_surfers.mp4 --loop-distraction
```

### Controlling the focus video

```bash
# Specific focus, start 10 seconds in, cap at 60 seconds output
uv run generate --layout dual \
  --focus my_reaction.mp4 \
  --focus-start 10 \
  --focus-max-duration 60
```

### Background image

Drop images into `assets/dual/backgrounds/` and one is picked randomly each run.

```bash
# Use a specific background image
uv run generate --layout dual --dual-bg dark_gradient.jpg

# Plain black background (no image)
uv run generate --layout dual --dual-bg none
```

Supported formats: `.jpg`, `.jpeg`, `.png`, `.webp`, `.bmp`. The image is automatically center-cropped and scaled to fill the full 1080×1920 canvas.

---

## Audio Options

In `full` and `split` modes, music is picked randomly from `assets/music/` unless you specify one:

```bash
uv run generate --audio lofi_beat.mp3
```

In `dual` mode, the focus video's own audio track is used — no separate music file.

| What | Flag | Example |
|---|---|---|
| Set volume | `--volume` | `--volume 0.7` |
| Disable fade-in | `--fade-in` | `--fade-in 0` |
| Longer fade-out | `--fade-out` | `--fade-out 4` |
| Fix start position | `--audio-start` | `--audio-start 30` |

---

## Meme Effects

| Effect | Flag | Example |
|---|---|---|
| Darker meme | `--meme-brightness` | `--meme-brightness 0.8` |
| White border | `--meme-border` + `--meme-border-color` | `--meme-border 6 --meme-border-color 255,255,255` |
| Rounded corners | `--meme-border-radius` | `--meme-border-radius 20` |

---

## Render Settings

The generator auto-detects the best available encoder in this order:

1. NVIDIA NVENC (`h264_nvenc`)
2. Intel VAAPI (`h264_vaapi`)
3. Intel Quick Sync (`h264_qsv`)
4. AMD AMF (`h264_amf`)
5. Apple VideoToolbox (`h264_videotoolbox`)
6. CPU libx264 (always available)

```bash
# Check which encoders are available on your machine
uv run generate --list-encoders

# Force CPU encoding
uv run generate --cpu

# Slower preset = smaller file (CPU only)
uv run generate --preset medium
```

---

## Examples

```bash
# Minimal — 30 seconds, random assets, full layout
uv run generate

# Custom subreddits and duration
uv run generate -d 45 -s ProgrammerHumor Unexpected

# ── Split layout ───────────────────────────────────────────────────────────

# Subway Surfers at 1.5× speed
uv run generate --layout split \
  --gameplay subway_surfers.mp4 \
  --gameplay-speed 1.5 \
  --slide-duration 4 \
  --slide-transition 0.5

# Stitch three gameplay clips together
uv run generate --layout split \
  --gameplay clip1.mp4 clip2.mp4 clip3.mp4

# ── Dual layout ───────────────────────────────────────────────────────────

# Fully automatic — picks random focus + distraction from asset folders
uv run generate --layout dual

# Specific focus video, distraction stitched automatically
uv run generate --layout dual --focus my_reaction.mp4

# Specific both, distraction at 1.2× speed
uv run generate --layout dual \
  --focus my_reaction.mp4 \
  --distraction subway_surfers.mp4 \
  --distraction-speed 1.2

# Custom background image
uv run generate --layout dual \
  --focus my_reaction.mp4 \
  --dual-bg dark_gradient.png

# Plain black background
uv run generate --layout dual --dual-bg none

# Cap focus to 60 seconds, loop the distraction clip
uv run generate --layout dual \
  --focus long_video.mp4 \
  --focus-max-duration 60 \
  --distraction filler.mp4 \
  --loop-distraction

# ── Text overlay ──────────────────────────────────────────────────────────

# Vertical text on the right edge
uv run generate \
  --text "Like & Subscribe 🔔" \
  --text-position right

# Custom font, colored text, no shadow
uv run generate \
  --text "Daily memes 💀" \
  --text-font /path/to/font.ttf \
  --text-color 255,220,0 \
  --text-size 60 \
  --no-shadow \
  --stroke-width 3

# ── Full control (split) ──────────────────────────────────────────────────

uv run generate \
  --layout split \
  --duration 60 \
  --subreddits memes dankmemes \
  --sort top \
  --video minecraft_bg.mp4 \
  --audio lofi.mp3 \
  --volume 0.6 \
  --fade-in 2 \
  --fade-out 3 \
  --gameplay subway.mp4 \
  --gameplay-speed 1.5 \
  --slide-duration 5 \
  --slide-transition 0.3 \
  --text "Follow for daily memes! 😂" \
  --text-position bottom \
  --overlay-mode strip \
  --text-size 48 \
  --output my_video

# ── Full control (dual) ───────────────────────────────────────────────────

uv run generate \
  --layout dual \
  --focus my_reaction.mp4 \
  --focus-start 5 \
  --distraction subway_surfers.mp4 minecraft.mp4 \
  --distraction-speed 1.3 \
  --text "POV: you can't look away 😂🔥" \
  --text-position bottom \
  --text-size 52 \
  --output reaction_video
```

---

## Render Progress

When rendering you'll see a live progress bar:

```
──────────────────────────────────────────────────────────
  Dual layout
  Duration : 0:45  ·  1080 frames  ·  24 fps
  Encoder  : CPU (libx264)
──────────────────────────────────────────────────────────
[🎬] Rendering:  67%  ████████████░░░░░░  720/1080 frames [00:24<00:12]
──────────────────────────────────────────────────────────
  ✓ Finished in 48.2s
  → output/meme_video_dual_20260313_091532.mp4
──────────────────────────────────────────────────────────
```

`split` and `dual` modes render at 24 fps (vs 30 fps for `full`) for faster export.
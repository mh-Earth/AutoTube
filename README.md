# 🎬 Meme Video Generator

Automatically generates viral short-form videos (YouTube Shorts / TikTok / Instagram Reels) by pulling memes from Reddit, overlaying them on background video footage, and mixing in background music.

Outputs **9:16 portrait videos** at 1080×1920 in two layout modes:

| Mode | Description |
|---|---|
| `full` | Single meme centered on the background video |
| `split` | Meme slideshow on top, gameplay/reaction video on bottom |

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
- [Audio Options](#audio-options)
- [Meme Effects](#meme-effects)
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
│   ├── backgrounds/            # Background videos (.mp4, .mov, .avi, ...)
│   ├── music/                  # Background music (.mp3, .wav, .aac, .m4a, .ogg)
│   └── gameplay/               # Bottom-panel videos for split layout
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
    ├── text_overlay.py         # Text overlay (with emoji support)
    ├── slideshow.py            # Meme slideshow for split mode
    ├── gameplay_video.py       # Gameplay/bottom-panel video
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

| Folder | Contents |
|---|---|
| `assets/backgrounds/` | Any video file to use as the background |
| `assets/music/` | Any audio file to play in the background |
| `assets/gameplay/` | Videos for the bottom panel in split mode |

**Supported formats:**
- Video: `.mp4`, `.mov`, `.avi`, `.mkv`, `.webm`
- Audio: `.mp3`, `.wav`, `.aac`, `.m4a`, `.ogg`

---

## Usage

```bash
# Activate the uv environment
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

---

## All CLI Options

### Core

| Flag | Default | Description |
|---|---|---|
| `--duration`, `-d` | `30` | Output length in seconds |
| `--subreddits`, `-s` | `memes dankmemes me_irl` | Subreddits to pull memes from (space-separated) |
| `--sort` | `hot` | Post sort: `hot`, `top`, `new`, `rising` |
| `--output`, `-o` | *(timestamped)* | Output filename without extension |

### Asset Overrides

| Flag | Default | Description |
|---|---|---|
| `--video`, `-v` | *(random)* | Background video filename or absolute path |
| `--audio`, `-a` | *(random)* | Music filename or absolute path |
| `--video-start` | *(random)* | Start time in seconds for background video |
| `--audio-start` | *(random)* | Start time in seconds for audio |
| `--volume` | `1.0` | Audio volume multiplier (`0.5` = quieter, `1.5` = louder) |
| `--fade-in` | `1.0` | Audio fade-in duration in seconds (`0` to disable) |
| `--fade-out` | `2.0` | Audio fade-out duration in seconds (`0` to disable) |

### Split Layout

| Flag | Default | Description |
|---|---|---|
| `--layout` | `full` | `full` or `split` |
| `--gameplay` | *(random)* | Gameplay video(s) — one filename, or multiple filenames to stitch |
| `--gameplay-start` | *(random)* | Start offset in seconds within the first gameplay video |
| `--gameplay-speed` | `1.0` | Playback speed multiplier (`2.0` = 2× faster, `0.5` = half speed) |
| `--slide-duration` | `5.0` | Seconds each meme is shown in the slideshow |
| `--slide-transition` | `0.3` | Cross-fade duration between slides (`0` = hard cut) |
| `--meme-count` | *(auto)* | Number of memes to fetch (default: `ceil(duration / slide-duration)`) |

### Text Overlay

| Flag | Default | Description |
|---|---|---|
| `--text`, `-t` | `"Follow for more! 😂🔥"` | Text to display |
| `--text-position` | `bottom` | `top`, `bottom`, `left`, or `right` |
| `--text-opacity` | `0.55` | Background band opacity (`0.0`–`1.0`) |
| `--overlay-mode` | `full` | `full` = dark layer over entire canvas, `strip` = only behind text |
| `--text-size` | `52` | Font size in pixels |
| `--text-font` | *(auto)* | Path to a `.ttf` / `.otf` font file |
| `--text-color` | `255,255,255` | Text color as `R,G,B` |

### Text Effects

| Flag | Default | Description |
|---|---|---|
| `--no-shadow` | — | Disable drop shadow |
| `--shadow-color` | `0,0,0` | Shadow color as `R,G,B` |
| `--shadow-offset` | `4,4` | Shadow offset in pixels as `X,Y` |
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

One meme image is centered over the full-screen background video. The background loops or is trimmed to the output duration.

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
│    GAMEPLAY VIDEO  1040×930 │  ← your gameplay / reaction footage
│                             │
├─────────────────────────────┤  y=1900
│  20px padding               │
└─────────────────────────────┘  y=1920
```

The top panel cycles through multiple meme images with optional cross-fade transitions. The bottom panel plays gameplay footage with speed control and automatic stitching.

In split mode the text overlay automatically switches to `strip` mode so neither panel is dimmed — only the band directly behind the text gets a dark background.

---

## Text Overlay

Text is rendered with full **emoji support** using the color emoji font on your system (NotoColorEmoji on Linux, Segoe UI Emoji on Windows, Apple Color Emoji on macOS). No extra dependencies needed.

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

`strip` is automatically used in split mode to preserve both panels. Override with `--overlay-mode full`.

---

## Gameplay Video Control

The `--gameplay` flag accepts one or more filenames from `assets/gameplay/` (or absolute paths).

### Single video (auto-repeat)

If the video is shorter than `--duration`, copies are stitched end-to-end automatically until the duration is filled.

```bash
uv run generate --layout split --gameplay subway_surfers.mp4
```

### Multiple videos (sequential stitch)

Pass multiple filenames separated by spaces. They are stitched in order. If the total is still shorter than `--duration`, the sequence loops round-robin.

```bash
uv run generate --layout split \
  --gameplay clip1.mp4 clip2.mp4 clip3.mp4
```

### Speed control

```bash
# 1.5× faster — covers more content in the same duration
uv run generate --layout split --gameplay-speed 1.5

# 0.75× slower — stretches content
uv run generate --layout split --gameplay-speed 0.75
```

Speed and stitching interact naturally: at 2× speed a 10-second clip contributes only 5 seconds of output, so the stitcher automatically appends another segment to fill the gap.

---

## Audio Options

Music files are picked randomly from `assets/music/` unless you specify one:

```bash
uv run generate --audio lofi_beat.mp3
```

The audio is trimmed to match the video duration. Fades are applied in pure numpy for reliability across all audio formats.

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

## Examples

```bash
# Minimal — 30 seconds, random assets, full layout
uv run generate

# Custom subreddits and duration
uv run generate -d 45 -s ProgrammerHumor Unexpected

# Split layout — Subway Surfers at 1.5× speed
uv run generate --layout split \
  --gameplay subway_surfers.mp4 \
  --gameplay-speed 1.5 \
  --slide-duration 4 \
  --slide-transition 0.5

# Stitch three clips together
uv run generate --layout split \
  --gameplay clip1.mp4 clip2.mp4 clip3.mp4 \
  --gameplay-speed 1.2

# Vertical text on the right edge
uv run generate \
  --text "Like & Subscribe 🔔" \
  --text-position right

# Custom font + colored text + no shadow
uv run generate \
  --text "Daily memes 💀" \
  --text-font /path/to/font.ttf \
  --text-color 255,220,0 \
  --text-size 60 \
  --no-shadow \
  --stroke-width 3

# Meme with rounded white border
uv run generate \
  --meme-border 8 \
  --meme-border-color 255,255,255 \
  --meme-border-radius 20

# Full control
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
```

---

## Render Progress

When rendering you'll see a live progress bar:

```
──────────────────────────────────────────────────────────
  Split layout
  Duration : 0:30  ·  720 frames  ·  24 fps
──────────────────────────────────────────────────────────
[🎬] Rendering:  67%  ████████████░░░░░░  480/720 frames [00:18<00:09]
──────────────────────────────────────────────────────────
  ✓ Finished in 31.4s
  → output/meme_video_split_20260312_143021.mp4
──────────────────────────────────────────────────────────
```

Split mode renders at 24 fps (vs 30 fps for full mode) for faster export times.
# 🎬 Meme Video Generator

Automatically generates viral short-form videos (YouTube Shorts / TikTok / Instagram Reels) by pulling memes from Reddit, overlaying them on background footage, and mixing in music — or reading full stories aloud with word-by-word animated subtitles.

Outputs **9:16 portrait videos** at 1080×1920 in four layout modes:

| Mode | Description |
|---|---|
| `full` | Single meme centred on a background video with music |
| `split` | Meme slideshow on top, gameplay/reaction video on bottom |
| `dual` | Two videos side-by-side — focus (left) + distraction (right) with a gradient seam |
| `story` | Full-screen background video + Kokoro TTS voice + word-by-word animated subtitles |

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
- [Story Mode](#story-mode)
- [Sticker Badges](#sticker-badges)
- [Hashtags & Metadata](#hashtags--metadata)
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
- *(Story mode only)* Internet connection on first run to download the Kokoro TTS model (~335 MB, cached after that)

---

## Installation

```bash
# Clone the repo
git clone <repo-url>
cd meme-video-generator

# Install all dependencies (including Kokoro TTS)
uv sync

# Copy the example env file and fill in your credentials
cp .env.example .env
```

---

## Project Structure

```
meme-video-generator/
├── .env                        # Reddit API credentials (never commit this)
├── .env.example
├── .kokoro_cache/              # Kokoro TTS model files (auto-downloaded on first story run)
├── pyproject.toml
├── README.md
├── my_story.txt                # Drop your story .txt files here (or anywhere)
│
├── assets/
│   ├── backgrounds/            # Background videos for full / split / story fallback
│   ├── music/                  # Background music (.mp3, .wav, .aac, .m4a, .ogg)
│   ├── gameplay/               # Bottom-panel videos for split mode
│   ├── story/
│   │   └── backgrounds/        # Background videos for story mode (falls back to assets/backgrounds/)
│   └── dual/
│       ├── focus/              # Main/reaction videos for the LEFT panel in dual mode
│       ├── distraction/        # Filler clips for the RIGHT panel in dual mode
│       └── backgrounds/        # Background images shown behind both panels in dual mode
│
├── output/                     # Generated .mp4 files appear here
│                               # Each story video also gets a .txt file with title + hashtags
│
└── src/meme_video_generator/
    ├── main.py                 # Entry point & CLI
    ├── config.py               # All constants and defaults
    ├── utils.py                # Shared helpers
    ├── reddit.py               # Reddit meme downloader (PRAW)
    ├── background_video.py     # Background clip prep (full / split)
    ├── audio.py                # Music loader, trimmer, fader
    ├── overlay.py              # Meme image overlay
    ├── text_overlay.py         # Text overlay (emoji-aware, shadow, stroke)
    ├── slideshow.py            # Meme slideshow for split mode
    ├── gameplay_video.py       # Gameplay / bottom-panel video
    ├── dual_video.py           # Dual layout: focus + distraction panels
    ├── story_video.py          # Story background: loop / stitch to fill duration
    ├── tts.py                  # Kokoro TTS — text → WAV + subtitle timing
    ├── subtitles.py            # Word-by-word highlighted subtitle clip
    ├── sticker.py              # Reusable sticker badge component
    ├── hashtags.py             # AI-generated titles + hashtags (Claude API)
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

> **Story mode does not need Reddit credentials** — it uses your own text and Kokoro TTS.

---

## Adding Assets

Drop files into the appropriate folders — the app picks randomly unless you specify a file explicitly.

| Folder | Used by | Contents |
|---|---|---|
| `assets/backgrounds/` | `full`, `split`, `story` (fallback) | Background video clips |
| `assets/music/` | `full`, `split` | Background music tracks |
| `assets/gameplay/` | `split` | Gameplay / reaction clips for the bottom panel |
| `assets/story/backgrounds/` | `story` | Background videos for story mode |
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

# Or via the installed script entry point
uv run generate [options]
```

**Quickstart — 30-second full-screen meme video:**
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

**Story mode — read a story with animated subtitles:**
```bash
uv run generate --layout story --story-file my_story.txt --sticker-part 1
```

---

## All CLI Options

### Core

| Flag | Default | Description |
|---|---|---|
| `--duration`, `-d` | `30` | Output length in seconds (ignored in `dual` and `story` modes) |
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
| `--volume` | `1.0` | Audio volume multiplier |
| `--fade-in` | `1.0` | Audio fade-in in seconds (`0` to disable) |
| `--fade-out` | `2.0` | Audio fade-out in seconds (`0` to disable) |

### Layout

| Flag | Default | Description |
|---|---|---|
| `--layout` | `full` | `full`, `split`, `dual`, or `story` |

### Split Layout

| Flag | Default | Description |
|---|---|---|
| `--gameplay` | *(random)* | Gameplay video(s) — one filename, or multiple to stitch |
| `--gameplay-start` | *(random)* | Start offset in seconds within the first gameplay video |
| `--gameplay-speed` | `1.0` | Playback speed multiplier |
| `--slide-duration` | `5.0` | Seconds each meme is shown |
| `--slide-transition` | `0.3` | Cross-fade duration between slides (`0` = hard cut) |
| `--meme-count` | *(auto)* | Number of memes to fetch |

### Dual Layout

| Flag | Default | Description |
|---|---|---|
| `--focus` | *(random from `dual/focus/`)* | Focus video for the LEFT panel |
| `--focus-start` | `0` | Start offset into the focus video in seconds |
| `--focus-max-duration` | *(full length)* | Cap the focus video to this many seconds |
| `--distraction` | *(random from `dual/distraction/`)* | Distraction video(s) for the RIGHT panel |
| `--distraction-start` | *(random)* | Start offset in the first distraction clip |
| `--distraction-speed` | `1.0` | Distraction playback speed multiplier |
| `--loop-distraction` | off | Loop the given clip instead of stitching others |
| `--dual-bg` | *(random from `dual/backgrounds/`)* | Background image. Pass `none` for plain black |

### Story Layout

| Flag | Default | Description |
|---|---|---|
| `--story` | — | Story text as a string (use quotes). For long stories use `--story-file` instead |
| `--story-file` | — | Path to a `.txt` file containing the story |
| `--voice` | `af_bella` | Kokoro TTS voice. Run `--list-voices` to see all 12 options |
| `--story-speed` | `1.0` | TTS speech speed (`0.8` = slower, `1.2` = faster) |
| `--story-video` | *(random from `story/backgrounds/`)* | Background video filename or path |
| `--story-video-start` | `0` | Start time in seconds for the background video |
| `--story-bg-mode` | `loop` | How to fill a background shorter than the story: `loop` = repeat same clip, `stitch` = join different clips from the folder |
| `--subtitle-size` | `62` | Subtitle font size in pixels |
| `--subtitle-color` | `255,255,255` | Subtitle text colour as `R,G,B` |
| `--subtitle-opacity` | `0.72` | Subtitle strip background opacity (`0.0`–`1.0`) |
| `--subtitle-margin` | `70` | Pixels from canvas bottom edge (used when `--subtitle-position bottom`) |
| `--box-color` | `255,220,0` | Highlight box colour as `R,G,B` (default: yellow) |
| `--box-opacity` | `0.85` | Highlight box opacity (`0.0`–`1.0`) |
| `--list-voices` | — | Print all available Kokoro TTS voices and exit |

### Sticker Badge

Adds a customisable rounded-rectangle badge to the video. Works on `story` mode via the CLI; usable on any layout in Python code.

| Flag | Default | Description |
|---|---|---|
| `--sticker-text` | — | Text on the badge (e.g. `"Part 1"`, `"NEW"`, `"🔥 POV"`). Pass `""` to disable the sticker |
| `--sticker-part` | — | Auto-generates `"Part N"` label — shortcut for `--sticker-text "Part N"` |
| `--sticker-bg` | `255,60,80` | Badge background colour as `R,G,B` |
| `--sticker-color` | `255,255,255` | Badge text colour as `R,G,B` |
| `--sticker-size` | `52` | Badge font size in pixels |
| `--sticker-rotation` | `-6` | Badge rotation in degrees — negative tilts left, positive tilts right |
| `--sticker-opacity` | `1.0` | Badge opacity (`0.0`–`1.0`) |
| `--sticker-position` | `top-right` | `top-left`, `top-right`, `top-center`, `bottom-left`, `bottom-right`, `bottom-center`, `center` |
| `--sticker-margin` | `50` | Pixels from canvas edge |
| `--sticker-radius` | `20` | Corner rounding radius in pixels (`0` = sharp) |
| `--no-sticker-shadow` | — | Disable the drop shadow behind the badge |

### Hashtags & Metadata

| Flag | Default | Description |
|---|---|---|
| `--genre` | `general` | Story genre for hashtag tailoring: `drama`, `horror`, `funny`, `motivational`, `romance`, `mystery`, `general` |
| `--no-hashtags` | — | Skip title and hashtag generation after render |

### Text Overlay

| Flag | Default | Description |
|---|---|---|
| `--text`, `-t` | `"Follow for more! 😂🔥"` | Text to display |
| `--text-position` | `bottom` | `top`, `bottom`, `left`, or `right` |
| `--text-opacity` | `0.55` | Background band opacity (`0.0`–`1.0`) |
| `--overlay-mode` | `full` | `full` = dark layer over entire canvas; `strip` = only behind text |
| `--text-size` | `52` | Font size in pixels |
| `--text-font` | *(auto)* | Path to a `.ttf` / `.otf` font file |
| `--text-color` | `255,255,255` | Text colour as `R,G,B` |

### Text Effects

| Flag | Default | Description |
|---|---|---|
| `--no-shadow` | — | Disable drop shadow |
| `--shadow-color` | `0,0,0` | Shadow colour as `R,G,B` |
| `--shadow-offset` | `4,4` | Shadow offset as `X,Y` in pixels |
| `--shadow-blur` | `6` | Shadow blur radius (`0` = hard shadow) |
| `--text-blur` | `0` | Blur the text itself (`0` = sharp) |
| `--stroke-width` | `2` | Outline thickness in pixels (`0` to disable) |
| `--stroke-color` | `0,0,0` | Outline colour as `R,G,B` |

### Meme Effects

| Flag | Default | Description |
|---|---|---|
| `--meme-brightness` | `1.0` | Meme brightness (`<1.0` = darker, `>1.0` = brighter) |
| `--meme-border` | `0` | Border thickness in pixels (`0` to disable) |
| `--meme-border-color` | `255,255,255` | Border colour as `R,G,B` |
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
┌─────────────────────────┐
│    background video     │
│                         │
│    ┌─────────────────┐  │
│    │   meme image    │  │
│    └─────────────────┘  │
│                         │
│  Follow for more! 😂🔥  │  ← optional text overlay
└─────────────────────────┘
```

One meme centred on a looping background clip with background music. Duration is set by `--duration`.

### Split-Screen (`--layout split`)

```
┌─────────────────────────┐
│  [meme 1] [meme 2] ...  │  ← slideshow, one meme at a time
├─────────────────────────┤
│    gameplay / reaction   │  ← Minecraft, Subway Surfers, etc.
└─────────────────────────┘
```

Memes cycle every `--slide-duration` seconds. Gameplay stitches automatically if too short.

### Dual Side-by-Side (`--layout dual`)

```
┌───────────────────────────────────┐
│         background image          │
│  ┌─────────────┐░░┌─────────────┐ │
│  │   FOCUS     │░░│ DISTRACTION │ │  ← gradient seam
│  │  500 × 700  │░░│  500 × 700  │ │
│  └─────────────┘░░└─────────────┘ │
│         background image          │
└───────────────────────────────────┘
```

The focus video's audio track is used. The distraction panel is stitched from your `assets/dual/distraction/` folder.

---

## Story Mode

Story mode generates **Reddit-style story videos** — the format popular on TikTok and YouTube Shorts where a voice reads a story over gameplay footage with on-screen subtitles.

```
┌─────────────────────────────┐
│                             │
│    [background video]       │
│    Minecraft / Subway       │
│    Surfers / nature, etc.   │
│                             │
│  ┌───────────────────────┐  │
│  │ She never expected    │  │  ← full sentence visible
│  │ ╔═══════════╗ day     │  │  ← current word in box
│  │ ║  this one ║         │  │
│  │ ╚═══════════╝         │  │
│  └───────────────────────┘  │
│                             │
│  ┌────────┐                 │
│  │ Part 1 │                 │  ← optional sticker badge
│  └────────┘                 │
└─────────────────────────────┘
```

### How subtitles work

- Each sentence from the story is shown in full
- Words are revealed one at a time as they are spoken
- The current word gets a coloured rounded-rectangle box behind it
- Already-spoken words remain visible in white
- Upcoming words are invisible until their turn
- Word timing is estimated proportionally by character count

### Story quickstart

```bash
# 1. Create a story text file in the project root
echo "Your story goes here..." > my_story.txt

# 2. Add a background video
mkdir -p assets/story/backgrounds
# Copy any .mp4 into assets/story/backgrounds/

# 3. Run
uv run generate --layout story --story-file my_story.txt
```

### TTS voices

```bash
# List all 12 available voices
uv run generate --list-voices
```

| Voice | Description |
|---|---|
| `af_bella` | American Female — warm, storytelling *(default)* |
| `af_heart` | American Female — friendly |
| `af_nicole` | American Female — clear |
| `af_sarah` | American Female — calm |
| `af_sky` | American Female — bright |
| `am_adam` | American Male — neutral |
| `am_echo` | American Male — deep |
| `am_eric` | American Male — conversational |
| `am_fenrir` | American Male — authoritative |
| `am_liam` | American Male — young |
| `am_michael` | American Male — professional |
| `am_onyx` | American Male — rich |

### Model download

On the **first story run** only, two model files are downloaded from GitHub:

- `kokoro-v1.0.onnx` (~310 MB)
- `voices-v1.0.bin` (~25 MB)

They are cached in `.kokoro_cache/` at the project root and never downloaded again.

### Background video fill modes

Story mode handles background videos shorter than the story automatically:

```bash
# Loop the same clip (default)
uv run generate --layout story --story-file my_story.txt --story-bg-mode loop

# Stitch different clips from assets/story/backgrounds/
uv run generate --layout story --story-file my_story.txt --story-bg-mode stitch
```

`stitch` mode picks random clips from the backgrounds folder and joins them end-to-end until the story duration is covered — keeping the background visually varied for longer stories. Falls back to looping if only one video is available.

---

## Sticker Badges

The sticker component renders a customisable rounded-rectangle badge on top of the video. It is a standalone module that works with any layout.

### Via CLI (story mode)

```bash
# Auto "Part 1" label
uv run generate --layout story --story-file story.txt --sticker-part 1

# Custom text
uv run generate --layout story --story-file story.txt --sticker-text "NEW 🔥"

# Fully custom style
uv run generate --layout story --story-file story.txt \
  --sticker-part 2 \
  --sticker-bg 80,200,120 \
  --sticker-color 0,0,0 \
  --sticker-rotation 5 \
  --sticker-position top-left

# Disable sticker entirely
uv run generate --layout story --story-file story.txt --sticker-text ""
```

### Via Python (any layout)

```python
from meme_video_generator.sticker import create_sticker, create_part_sticker
from moviepy import CompositeVideoClip

# Shortcut for "Part N"
sticker = create_part_sticker(1, duration=video_duration)

# Fully custom
sticker = create_sticker(
    text       = "Part 1",
    duration   = 60.0,
    bg_color   = (255, 60, 80),     # red
    text_color = (255, 255, 255),   # white
    rotation   = -6,                # tilt left
    position   = "top-right",       # named position
    font_size  = 52,
    opacity    = 1.0,
    shadow     = True,
)

# Composite on top of any video
final = CompositeVideoClip([background, meme_overlay, sticker])
```

### Position options

`top-left`, `top-center`, `top-right`, `bottom-left`, `bottom-center`, `bottom-right`, `center`

Or pass an explicit `(x, y)` pixel tuple for exact placement.

---

## Hashtags & Metadata

After every story render, the app automatically generates a video title, description, and hashtags and saves them as a `.txt` file alongside the video in `output/`.

```
output/
├── story_video_20260314_123456.mp4
└── story_video_20260314_123456.txt   ← copy-paste ready for TikTok/YouTube
```

The `.txt` file contains:

```
She Built Her Dream From Nothing | Part 1

Watch until the end — you won't believe how this turns out. Part 1 of 10.
Follow for Part 2!

#StoryTime #RedditStory #Drama #Motivation #LifeStory #Emotional #Shorts
```

### Genre tailoring

```bash
# Drama / emotional story
uv run generate --layout story --story-file story.txt --genre drama

# Horror / creepy
uv run generate --layout story --story-file story.txt --genre horror

# Motivational / comeback
uv run generate --layout story --story-file story.txt --genre motivational
```

Available genres: `drama`, `horror`, `funny`, `motivational`, `romance`, `mystery`, `general`

### Skip hashtag generation

```bash
uv run generate --layout story --story-file story.txt --no-hashtags
```

### In Python

```python
from meme_video_generator.hashtags import generate_metadata, generate_series_metadata

# Single part
meta = generate_metadata(story_text, genre="drama", part=1, parts=10)
print(meta.title)       # "She Built Her Dream From Nothing | Part 1"
print(meta.hashtags)    # "#StoryTime #Drama ..."
print(meta.full_block)  # Title + description + hashtags combined
meta.print()            # Pretty-print to terminal

# Generate metadata for all 10 parts at once
all_meta = generate_series_metadata(story_text, total_parts=10, genre="drama")
for i, m in enumerate(all_meta, 1):
    print(f"Part {i}: {m.title}")
```

Uses the Claude API when `ANTHROPIC_API_KEY` is set in your environment. Falls back to built-in genre templates automatically if the API is unavailable — no crashes.

---

## Text Overlay

```bash
# Bottom text (default)
uv run generate --text "Follow for more! 😂🔥"

# Top position
uv run generate --text "Daily memes 💀" --text-position top

# Vertical text on the right edge
uv run generate --text "Like & Subscribe 🔔" --text-position right

# Strip mode — narrow band only behind the text (good for split layout)
uv run generate --text "Part 3 🔥" --overlay-mode strip

# Custom font and colours
uv run generate \
  --text "Daily memes 💀" \
  --text-font /path/to/font.ttf \
  --text-color 255,220,0 \
  --text-size 60 \
  --no-shadow \
  --stroke-width 3
```

Emoji are fully supported — the system auto-detects NotoColorEmoji, Segoe UI Emoji, or Apple Color Emoji.

---

## Gameplay Video Control

The `--gameplay` flag accepts one or more filenames from `assets/gameplay/` (or absolute paths).

**Single video — auto-expands when too short:**

If the clip is shorter than `--duration`, additional videos are pulled from `assets/gameplay/` and stitched automatically.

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
uv run generate --layout split --gameplay-speed 1.5   # 1.5× faster
uv run generate --layout split --gameplay-speed 0.75  # 0.75× slower
```

---

## Dual Layout Control

### Asset folders

| Folder | Purpose |
|---|---|
| `assets/dual/focus/` | Your main / reaction / commentary videos |
| `assets/dual/distraction/` | Filler clips (Subway Surfers, Minecraft, etc.) |

Both folders are picked from randomly when the flags are omitted.

### Distraction fill behaviour

By default, when the distraction clip is shorter than the focus video, the generator stitches other clips from `assets/dual/distraction/` in random order. Pass `--loop-distraction` to repeat the same clip instead.

```bash
uv run generate --layout dual --distraction subway_surfers.mp4             # stitch
uv run generate --layout dual --distraction subway_surfers.mp4 --loop-distraction  # loop
```

### Focus video control

```bash
uv run generate --layout dual \
  --focus my_reaction.mp4 \
  --focus-start 10 \
  --focus-max-duration 60
```

### Background image

```bash
uv run generate --layout dual --dual-bg dark_gradient.jpg   # specific image
uv run generate --layout dual --dual-bg none                # plain black
```

---

## Audio Options

In `full` and `split` modes, music is picked randomly from `assets/music/` unless you specify one:

```bash
uv run generate --audio lofi_beat.mp3
```

In `dual` mode, the focus video's own audio track is used — no separate music file.

In `story` mode, the Kokoro TTS output is the audio track — no music file.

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
uv run generate --list-encoders   # check what's available
uv run generate --cpu             # force CPU
uv run generate --preset medium   # slower = smaller file (CPU only)
```

---

## Examples

```bash
# ── Full layout ────────────────────────────────────────────────────────────

# Minimal — 30 seconds, random assets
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

# Stitch three gameplay clips
uv run generate --layout split \
  --gameplay clip1.mp4 clip2.mp4 clip3.mp4

# ── Dual layout ───────────────────────────────────────────────────────────

# Fully automatic
uv run generate --layout dual

# Specific focus, distraction stitched automatically
uv run generate --layout dual --focus my_reaction.mp4

# Both specified, distraction at 1.2× speed
uv run generate --layout dual \
  --focus my_reaction.mp4 \
  --distraction subway_surfers.mp4 \
  --distraction-speed 1.2

# Plain black background, loop distraction
uv run generate --layout dual \
  --focus long_video.mp4 \
  --focus-max-duration 60 \
  --distraction filler.mp4 \
  --loop-distraction \
  --dual-bg none

# ── Story layout ──────────────────────────────────────────────────────────

# Minimal story video
uv run generate --layout story --story-file my_story.txt

# With Part 1 sticker + drama hashtags
uv run generate --layout story \
  --story-file my_story.txt \
  --sticker-part 1 \
  --genre drama

# Custom voice, slower speed, green sticker
uv run generate --layout story \
  --story-file my_story.txt \
  --voice am_echo \
  --story-speed 0.9 \
  --sticker-part 1 \
  --sticker-bg 80,200,120 \
  --sticker-color 0,0,0 \
  --sticker-rotation 5

# Stitch different backgrounds, custom subtitle box colour
uv run generate --layout story \
  --story-file my_story.txt \
  --story-bg-mode stitch \
  --box-color 255,100,200 \
  --box-opacity 0.8 \
  --subtitle-opacity 0.5

# Inline story text for quick tests
uv run generate --layout story \
  --story "She had nothing. Then she built everything." \
  --voice af_bella \
  --sticker-text "True Story 🔥"

# No sticker, no hashtag file
uv run generate --layout story \
  --story-file my_story.txt \
  --sticker-text "" \
  --no-hashtags

# ── Text overlay ──────────────────────────────────────────────────────────

# Vertical text on the right edge
uv run generate \
  --text "Like & Subscribe 🔔" \
  --text-position right

# Custom font, coloured text, no shadow
uv run generate \
  --text "Daily memes 💀" \
  --text-font /path/to/font.ttf \
  --text-color 255,220,0 \
  --text-size 60 \
  --no-shadow \
  --stroke-width 3

# ── Full control (story) ──────────────────────────────────────────────────

uv run generate \
  --layout story \
  --story-file my_story.txt \
  --voice af_bella \
  --story-speed 0.92 \
  --story-video minecraft_parkour.mp4 \
  --story-bg-mode loop \
  --subtitle-size 64 \
  --subtitle-color 255,255,255 \
  --subtitle-opacity 0.65 \
  --box-color 255,220,0 \
  --box-opacity 0.85 \
  --sticker-part 1 \
  --sticker-bg 255,60,80 \
  --sticker-color 255,255,255 \
  --sticker-rotation -6 \
  --sticker-position top-right \
  --genre drama \
  --preset fast \
  --output part_1
```

---

## Render Progress

```
──────────────────────────────────────────────────────────
  Story layout
  Duration : 2:04  ·  2976 frames  ·  24 fps
  Encoder  : CPU (libx264)
──────────────────────────────────────────────────────────
[🎬] Rendering:  67%  ████████████░░░░░░  1994/2976 frames [00:48<00:24]
──────────────────────────────────────────────────────────
  ✓ Finished in 91.3s
  → output/story_video_20260314_123456.mp4
──────────────────────────────────────────────────────────

────────────────────────────────────────────────────────────
  TITLE
  She Built Her Dream From Nothing | Part 1

  DESCRIPTION
  Watch until the end — this story will stay with you. Part 1 of 10.
  Follow for Part 2!

  HASHTAGS
  #StoryTime #RedditStory #Drama #Motivation #LifeStory #Emotional #Shorts
────────────────────────────────────────────────────────────
```

`split`, `dual`, and `story` modes render at 24 fps (vs 30 fps for `full`) for faster export.
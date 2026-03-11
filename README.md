# Meme Video Generator

Automatically generates 9:16 portrait videos (YouTube Shorts / TikTok / Reels)
by combining a background video, a Reddit meme, and viral background music.

## Setup

### 1. Install dependencies with UV

```bash
uv sync
```

### 2. Create your `.env` file

```bash
cp .env.example .env
```

Then fill in your Reddit API credentials. Get them at https://www.reddit.com/prefs/apps
(create a "script" type app).

```env
REDDIT_CLIENT_ID=your_client_id
REDDIT_CLIENT_SECRET=your_client_secret
REDDIT_USER_AGENT=meme-video-generator/0.1.0
```

### 3. Add your assets

- Drop background videos (`.mp4`, `.mov`, `.avi`, `.mkv`) into `assets/backgrounds/`
- Drop music tracks (`.mp3`, `.wav`, `.aac`) into `assets/music/`

---

## Usage

```bash
# Basic — 30 second video from r/memes (hot posts)
uv run -m .main

# Custom duration and subreddits
uv run -m .main --duration 60 --subreddits dankmemes me_irl

# Top posts of the day
uv run -m .main --sort top

# Custom output filename
uv run -m .main --output my_video
```

Output videos are saved to the `output/` folder.

---

## Project Structure

```
meme-video-generator/
├── .env                   # Your Reddit API credentials
├── .env.example           # Credential template
├── pyproject.toml         # UV dependencies
├── assets/
│   ├── backgrounds/       # Background video files
│   └── music/             # Music/audio files
├── output/                # Generated videos
└── src//
    ├── main.py            # Entry point & CLI
    ├── config.py          # Constants & env vars
    ├── utils.py           # Shared helpers
    ├── background_video.py
    ├── reddit.py
    ├── audio.py
    ├── overlay.py
    └── composer.py
```

## CLI Options

| Flag | Default | Description |
|---|---|---|
| `--duration` / `-d` | `30.0` | Output video length (seconds) |
| `--subreddits` / `-s` | `memes dankmemes me_irl` | Subreddit(s) to pull from |
| `--sort` | `hot` | `hot` / `top` / `new` / `rising` |
| `--output` / `-o` | timestamped | Output filename (no extension) |

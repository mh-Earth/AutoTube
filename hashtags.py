"""
hashtags.py
Generates video titles and hashtags for short-form content using the
Anthropic Claude API.

Standalone module — no other meme_video_generator imports needed.
Works offline with a built-in fallback if the API is unavailable.

Usage
-----
    from hashtags import generate_metadata

    meta = generate_metadata(
        story_text = "Once upon a time ...",
        genre      = "drama",          # drama | horror | funny | motivational | romance
        parts      = 10,               # number of parts in the series
        part       = 1,                # current part number (None = single video)
    )

    print(meta.title)        # "She Built Her Dream From Nothing | Part 1"
    print(meta.hashtags)     # "#StoryTime #RedditStory #Motivation ..."
    print(meta.description)  # Full YouTube/TikTok description block
    print(meta.full_block)   # Everything combined, ready to copy-paste
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Literal

from utils import get_logger

log = get_logger(__name__)

Genre = Literal["drama", "horror", "funny", "motivational", "romance", "mystery", "general"]

# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------

@dataclass
class VideoMetadata:
    title:       str
    hashtags:    str          # space-separated string ready to paste
    description: str          # 2-3 sentence hook
    full_block:  str          # title + description + hashtags, copy-paste ready

    def print(self) -> None:
        """Pretty-print to terminal."""
        sep = "─" * 60
        print(f"\n{sep}")
        print(f"  TITLE\n  {self.title}")
        print(f"\n  DESCRIPTION\n  {self.description}")
        print(f"\n  HASHTAGS\n  {self.hashtags}")
        print(f"{sep}\n")


# ---------------------------------------------------------------------------
# Genre hashtag banks (fallback, used when API is unavailable)
# ---------------------------------------------------------------------------

_GENRE_HASHTAGS: dict[str, list[str]] = {
    "drama": [
        "#StoryTime", "#RedditStory", "#Drama", "#LifeStory", "#TrueStory",
        "#Emotional", "#MustWatch", "#Storytime", "#ShortsDrama", "#ViralStory",
        "#Relatable", "#DeepStory", "#SeriesAlert", "#PartOne", "#Shorts",
    ],
    "horror": [
        "#HorrorStory", "#ScaryStory", "#Reddit", "#CreepyStory", "#Horror",
        "#TrueHorror", "#NightStory", "#SpookyStory", "#Shorts", "#StoryTime",
        "#RedditHorror", "#CreekyTales", "#ViralHorror", "#ScarySeries", "#Chilling",
    ],
    "funny": [
        "#Funny", "#Comedy", "#Reddit", "#AITA", "#Hilarious", "#StoryTime",
        "#LOL", "#FunnyStory", "#RedditStory", "#Relatable", "#Shorts",
        "#Comedy", "#Laughing", "#FunnyMoments", "#ViralFunny",
    ],
    "motivational": [
        "#Motivation", "#Inspiration", "#SuccessStory", "#NeverGiveUp",
        "#GlowUp", "#FromNothing", "#Hustle", "#Mindset", "#Shorts",
        "#MotivationalStory", "#Inspiring", "#RedditStory", "#LifeLesson",
        "#Growth", "#Believe",
    ],
    "romance": [
        "#LoveStory", "#Romance", "#Relationship", "#StoryTime", "#RedditStory",
        "#Romantic", "#Cute", "#Couple", "#Shorts", "#Love", "#Heartwarming",
        "#RelationshipGoals", "#TrueStory", "#Series", "#ViralLove",
    ],
    "mystery": [
        "#Mystery", "#Thriller", "#RedditStory", "#MysteryStory", "#WTF",
        "#Unexplained", "#Shorts", "#StoryTime", "#MindBlowing", "#Unbelievable",
        "#ViralMystery", "#TrueStory", "#Shocking", "#CantLookAway", "#WatchTill",
    ],
    "general": [
        "#StoryTime", "#RedditStory", "#Shorts", "#ViralVideo", "#TrueStory",
        "#Relatable", "#MustWatch", "#Series", "#Storytelling", "#ShortVideo",
        "#Trending", "#NewVideo", "#WatchNow", "#ViralShorts", "#ContentCreator",
    ],
}

_GENRE_TITLE_TEMPLATES: dict[str, list[str]] = {
    "drama": [
        "She Survived Everything Life Threw at Her",
        "They Said She'd Never Make It. They Were Wrong.",
        "From Broke and Broken to Everything She Dreamed Of",
        "The Hardest Years of Her Life Changed Everything",
        "Nobody Believed In Her. She Believed In Herself.",
    ],
    "horror": [
        "Something Was Wrong With This House From Day One",
        "She Ignored the Signs. She Shouldn't Have.",
        "The Last Thing She Expected Was the Most Terrifying",
        "It Started as a Coincidence. It Wasn't.",
        "Nobody Believed Her — Until It Was Too Late",
    ],
    "funny": [
        "This Went Completely Wrong in the Best Way",
        "Nobody Saw This Coming and Neither Did I",
        "The Most Chaotic Day of Her Entire Life",
        "She Did Not Handle This Situation Well",
        "Absolutely Nobody Behaved Normally in This Story",
    ],
    "motivational": [
        "She Had Nothing. Then She Built Everything.",
        "From Survival Mode to Living Her Dream Life",
        "The Comeback Story Nobody Thought Was Possible",
        "Every Hard Year Was Building Something Beautiful",
        "She Fell Seven Times and Rose Eight",
    ],
    "romance": [
        "She Didn't Plan to Fall in Love. Life Had Other Ideas.",
        "The Wrong Timing. The Right Person.",
        "He Waited. She Finally Stopped Running.",
        "Three Years of Almost. One Moment of Finally.",
        "She Protected Her Heart Until She Didn't Have To",
    ],
    "mystery": [
        "Something About This Story Didn't Add Up",
        "The More She Dug, the Stranger It Got",
        "Nobody Could Explain What Happened That Night",
        "She Found the Truth. She Wasn't Ready For It.",
        "The Clues Were There the Whole Time",
    ],
    "general": [
        "You Won't Believe How This Story Ends",
        "This Changed Everything For Her",
        "The Story That Kept Me Up All Night",
        "She Made It Through — Here's How",
        "Nobody Expected This Ending",
    ],
}


# ---------------------------------------------------------------------------
# Fallback (no API)
# ---------------------------------------------------------------------------

def _fallback_metadata(
    genre: Genre,
    part: int | None,
    parts: int | None,
) -> VideoMetadata:
    """Generate metadata from templates — used when API call fails."""
    import random

    titles   = _GENRE_TITLE_TEMPLATES.get(genre, _GENRE_TITLE_TEMPLATES["general"])
    hashtags = _GENRE_HASHTAGS.get(genre, _GENRE_HASHTAGS["general"])

    title = random.choice(titles)
    if part is not None:
        total = f"/{parts}" if parts else ""
        title = f"{title} | Part {part}{total}"

    tags = " ".join(hashtags[:12])

    part_line = f" Part {part} of {parts}." if part and parts else ""
    description = (
        f"Watch until the end — you won't believe how this turns out.{part_line} "
        f"Follow for Part {(part or 0) + 1}!" if part else
        f"Watch until the end — you won't believe how this turns out. "
        f"Follow for more stories like this!"
    )

    full_block = f"{title}\n\n{description}\n\n{tags}"

    return VideoMetadata(
        title=title,
        hashtags=tags,
        description=description,
        full_block=full_block,
    )


# ---------------------------------------------------------------------------
# API call
# ---------------------------------------------------------------------------

def _call_claude(prompt: str) -> str | None:
    """
    Call the Anthropic API and return the response text.
    Returns None if the call fails (network error, missing package, etc.).
    """
    try:
        import anthropic
    except ImportError:
        log.warning("anthropic package not installed — using fallback metadata. "
                    "Install with: uv add anthropic")
        return None

    try:
        client   = anthropic.Anthropic()
        response = client.messages.create(
            model      = "claude-sonnet-4-5",
            max_tokens = 600,
            messages   = [{"role": "user", "content": prompt}],
        )
        return response.content[0].text.strip()
    except Exception as exc:
        log.warning(f"Claude API call failed ({exc}) — using fallback metadata.")
        return None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_metadata(
    story_text: str,
    genre: Genre        = "general",
    part: int | None    = None,
    parts: int | None   = None,
    platform: str       = "tiktok",   # "tiktok" | "youtube" | "instagram"
) -> VideoMetadata:
    """
    Generate a title, hashtags, and description for a short-form story video.

    Uses Claude API when available; falls back to built-in templates otherwise.
    The API key is read from the ANTHROPIC_API_KEY environment variable
    (automatically available when running inside Claude.ai / via the SDK).

    Parameters
    ----------
    story_text : the full story text (or a summary/excerpt)
    genre      : "drama" | "horror" | "funny" | "motivational" |
                 "romance" | "mystery" | "general"
    part       : current part number (None for single-part videos)
    parts      : total number of parts in the series
    platform   : "tiktok" | "youtube" | "instagram"
                 affects hashtag count and description length

    Returns
    -------
    VideoMetadata with .title, .hashtags, .description, .full_block
    """
    if genre not in ("drama", "horror", "funny", "motivational",
                     "romance", "mystery", "general"):
        log.warning(f"Unknown genre {genre!r} — using 'general'")
        genre = "general"

    # Truncate story text for the prompt (keep it focused)
    excerpt = story_text.strip()[:800] if story_text else ""

    # Determine hashtag count by platform
    tag_count = {"tiktok": 6, "instagram": 15, "youtube": 10}.get(platform, 8)

    part_context = ""
    if part is not None:
        total = f" of {parts}" if parts else ""
        part_context = f" This is Part {part}{total} of a multi-part series."

    prompt = f"""You are writing metadata for a short-form video (TikTok/YouTube Shorts/Instagram Reels).

Story genre: {genre}
Platform: {platform}{part_context}

Story excerpt:
\"\"\"{excerpt}\"\"\"

Generate the following in JSON format (no markdown, pure JSON):
{{
  "title": "A compelling, curiosity-hook video title. Max 70 characters.{' Include Part {part} at the end.' if part else ''} No emojis in the title.",
  "description": "2-3 sentence hook. Tease the story without spoiling it. End with a call to action like 'Follow for Part {(part or 0)+1}!' or 'Follow for more!'",
  "hashtags": ["list", "of", "{tag_count}", "hashtags", "without", "the", "#", "symbol"]
}}

Rules:
- Title must create curiosity or emotional pull
- No clickbait lies — the title must be accurate to the story
- Hashtags must be relevant to both the content and the platform
- Always include at least: StoryTime, Shorts, and one genre-specific tag
- Description should feel human, not corporate"""

    raw = _call_claude(prompt)

    if raw:
        try:
            # Strip any accidental markdown fences
            cleaned = re.sub(r"```(?:json)?|```", "", raw).strip()
            data    = json.loads(cleaned)

            title       = data.get("title", "").strip()
            description = data.get("description", "").strip()
            tags_list   = data.get("hashtags", [])

            if not isinstance(tags_list, list):
                raise ValueError("hashtags must be a list")

            # Prefix # if missing
            hashtags = " ".join(
                f"#{t.lstrip('#').strip()}" for t in tags_list if t.strip()
            )

            if title and hashtags:
                full_block = f"{title}\n\n{description}\n\n{hashtags}"
                meta = VideoMetadata(
                    title=title,
                    hashtags=hashtags,
                    description=description,
                    full_block=full_block,
                )
                log.info(f"Metadata generated via Claude API  genre={genre}")
                return meta

        except Exception as exc:
            log.warning(f"Failed to parse Claude API response ({exc}) — using fallback.")

    # Fallback
    log.info(f"Using fallback metadata templates  genre={genre}")
    return _fallback_metadata(genre, part, parts)


def generate_series_metadata(
    story_text: str,
    total_parts: int,
    genre: Genre  = "general",
    platform: str = "tiktok",
) -> list[VideoMetadata]:
    """
    Generate metadata for every part of a multi-part series at once.

    Returns a list of VideoMetadata objects, one per part.

    Example
    -------
        all_meta = generate_series_metadata(story, total_parts=10, genre="drama")
        for i, meta in enumerate(all_meta, 1):
            print(f"Part {i}: {meta.title}")
    """
    return [
        generate_metadata(
            story_text=story_text,
            genre=genre,
            part=i,
            parts=total_parts,
            platform=platform,
        )
        for i in range(1, total_parts + 1)
    ]
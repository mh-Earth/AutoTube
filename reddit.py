"""
reddit.py
Fetches top image posts from Reddit using PRAW and downloads them locally.
"""

import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
import random

import praw
import requests
from praw.models import Submission

from config import (
    REDDIT_CLIENT_ID,
    REDDIT_CLIENT_SECRET,
    REDDIT_USER_AGENT,
    DEFAULT_SUBREDDITS,
    DEFAULT_POST_LIMIT,
    MEME_IMAGE_EXTENSIONS,
)
from utils import get_logger, ensure_dir, sanitize_filename

log = get_logger(__name__)


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class RedditError(Exception):
    """Base exception for Reddit-related errors."""

class RedditAuthError(RedditError):
    """Missing or invalid Reddit API credentials."""

class RedditFetchError(RedditError):
    """Failed to fetch posts from Reddit."""

class MemeDownloadError(RedditError):
    """Failed to download a meme image."""

class NoMemesFoundError(RedditError):
    """No suitable image posts found in the given subreddit(s)."""


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class Meme:
    title:      str
    url:        str
    post_id:    str
    subreddit:  str
    score:      int
    local_path: Optional[Path] = None


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _build_client() -> praw.Reddit:
    """Create and return an authenticated read-only Reddit client."""
    if not REDDIT_CLIENT_ID or not REDDIT_CLIENT_SECRET:
        raise RedditAuthError(
            "Reddit API credentials are missing. "
            "Set REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET in your .env file.\n"
            "Get credentials at: https://www.reddit.com/prefs/apps"
        )

    try:
        client = praw.Reddit(
            client_id=REDDIT_CLIENT_ID,
            client_secret=REDDIT_CLIENT_SECRET,
            user_agent=REDDIT_USER_AGENT,
        )
        # Trigger a lightweight call to validate credentials
        _ = client.user.me()
        return client
    except praw.exceptions.PRAWException as exc:
        raise RedditAuthError(f"Reddit authentication failed: {exc}") from exc
    except Exception as exc:
        raise RedditAuthError(
            f"Could not connect to Reddit API: {exc}"
        ) from exc


def _is_image_post(post: Submission) -> bool:
    """Return True if the post links directly to a supported image."""
    ext = Path(post.url).suffix.lower()
    return (
        not post.is_self
        and not post.stickied
        and ext in MEME_IMAGE_EXTENSIONS
    )


def _download_image(url: str, dest_path: Path, timeout: int = 15) -> Path:
    """Download *url* to *dest_path*. Returns the path on success."""
    try:
        response = requests.get(url, stream=True, timeout=timeout)
        response.raise_for_status()

        with open(dest_path, "wb") as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)

        return dest_path

    except requests.exceptions.Timeout:
        raise MemeDownloadError(f"Download timed out for: {url}")
    except requests.exceptions.HTTPError as exc:
        raise MemeDownloadError(f"HTTP error downloading '{url}': {exc}") from exc
    except requests.exceptions.RequestException as exc:
        raise MemeDownloadError(f"Network error downloading '{url}': {exc}") from exc
    except OSError as exc:
        raise MemeDownloadError(
            f"Could not write image to '{dest_path}': {exc}"
        ) from exc


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def fetch_memes(
    subreddits: Optional[list[str]] = None,
    limit: int = DEFAULT_POST_LIMIT,
    sort: str = "hot",          # "hot" | "top" | "new" | "rising"
    time_filter: str = "day",   # used only when sort="top"
) -> list[Meme]:
    """
    Fetch image posts from one or more subreddits.

    Parameters
    ----------
    subreddits  : list of subreddit names (default: DEFAULT_SUBREDDITS)
    limit       : max posts to fetch per subreddit
    sort        : listing sort order
    time_filter : time window when sort="top"

    Returns
    -------
    List of Meme objects (not yet downloaded locally).
    """
    subreddits = subreddits or DEFAULT_SUBREDDITS
    client = _build_client()
    memes: list[Meme] = []

    for sub_name in subreddits:
        log.info(f"Fetching r/{sub_name} [{sort}] ...")
        try:
            subreddit = client.subreddit(sub_name)

            if sort == "top":
                posts = subreddit.top(time_filter=time_filter, limit=limit)
            elif sort == "new":
                posts = subreddit.new(limit=limit)
            elif sort == "rising":
                posts = subreddit.rising(limit=limit)
            else:
                posts = subreddit.hot(limit=limit)

            for post in posts:
                if _is_image_post(post):
                    memes.append(Meme(
                        title=post.title,
                        url=post.url,
                        post_id=post.id,
                        subreddit=sub_name,
                        score=post.score,
                    ))

        except praw.exceptions.PRAWException as exc:
            raise RedditFetchError(
                f"Failed to fetch posts from r/{sub_name}: {exc}"
            ) from exc

    if not memes:
        raise NoMemesFoundError(
            f"No image posts found in: {', '.join(subreddits)}. "
            f"Try different subreddits or a different sort order."
        )

    log.info(f"Found {len(memes)} image post(s) across {len(subreddits)} subreddit(s).")
    return memes


def download_meme(meme: Meme, download_dir: Path) -> Meme:
    """
    Download the image for *meme* into *download_dir*.
    Updates meme.local_path and returns the updated Meme.
    """
    ensure_dir(download_dir)

    ext      = Path(meme.url).suffix.lower() or ".jpg"
    filename = sanitize_filename(meme.title) + f"_{meme.post_id}{ext}"
    dest     = download_dir / filename

    if dest.exists():
        log.info(f"Already downloaded: {dest.name}")
        meme.local_path = dest
        return meme

    log.info(f"Downloading: {meme.title[:60]}  [{meme.score:,} pts]")
    meme.local_path = _download_image(meme.url, dest)
    log.info(f"Saved to: {dest.name}")
    return meme


def fetch_and_download_memes(
    download_dir: Path,
    subreddits: Optional[list[str]] = None,
    limit: int = DEFAULT_POST_LIMIT,
    sort: str = "hot",
    time_filter: str = "day",
    max_downloads: int = 5,
    delay: float = 0.5,         # polite delay between downloads (seconds)
) -> list[Meme]:
    """
    Convenience function: fetch posts then download the images.

    Parameters
    ----------
    download_dir  : where to save image files
    subreddits    : list of subreddit names
    limit         : posts to fetch per subreddit
    sort          : "hot" | "top" | "new" | "rising"
    time_filter   : time window for sort="top"
    max_downloads : cap on how many images to actually download
    delay         : seconds to wait between each download

    Returns
    -------
    List of Meme objects with local_path set.
    """
    memes = fetch_memes(subreddits, limit, sort, time_filter)
    random.shuffle(memes)   # pick a different meme every run
    results: list[Meme] = []

    for meme in memes[:max_downloads]:
        try:
            downloaded = download_meme(meme, download_dir)
            results.append(downloaded)
            if delay > 0:
                time.sleep(delay)
        except MemeDownloadError as exc:
            log.warning(f"Skipping meme '{meme.title[:40]}': {exc}")

    if not results:
        raise NoMemesFoundError(
            "All meme downloads failed. Check your network connection."
        )

    log.info(f"Downloaded {len(results)} meme(s) to '{download_dir}'.")
    return results

"""
YouTube Channel Info Extractor using yt-dlp
============================================
Extracts channel profile image, subscriber count, number of videos,
title, description, and other metadata from a YouTube channel URL.

Usage:
    python channel_info.py
    python channel_info.py <channel_url>

Requirements:
    pip install yt-dlp
"""

import sys
import json
import yt_dlp


def get_channel_info(channel_url: str) -> dict:
    """
    Extract channel metadata from a YouTube channel URL.

    Args:
        channel_url: URL of the YouTube channel
                     (e.g., https://www.youtube.com/@MrBeast)

    Returns:
        Dictionary containing channel information.
    """

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": True,       # Don't download individual videos
        "playlist_items": "0",      # Don't fetch any playlist entries
        "skip_download": True,
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(channel_url, download=False)

    if info is None:
        raise ValueError("Could not extract channel information. Check the URL.")

    # Build a clean result dict
    result = {
        "title": info.get("title") or info.get("channel"),
        "channel_id": info.get("channel_id") or info.get("id"),
        "channel_url": info.get("channel_url") or info.get("webpage_url"),
        "description": info.get("description"),
        "subscriber_count": info.get("channel_follower_count"),
        "video_count": info.get("playlist_count"),
        "profile_image": (
            info.get("thumbnails", [{}])[-1].get("url")
            if info.get("thumbnails")
            else None
        ),
        "tags": info.get("tags"),
        "uploader": info.get("uploader"),
    }

    return result


def format_count(n) -> str:
    """Format large numbers nicely (e.g., 1.2M, 350K)."""
    if n is None:
        return "N/A"
    if n >= 1_000_000_000:
        return f"{n / 1_000_000_000:.1f}B"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


def display_channel_info(info: dict) -> None:
    """Pretty-print the channel information."""

    border = "═" * 55
    print(f"\n╔{border}╗")
    print(f"║{'YOUTUBE CHANNEL INFO':^55}║")
    print(f"╠{border}╣")

    rows = [
        ("Channel Name", info.get("title") or "N/A"),
        ("Channel ID", info.get("channel_id") or "N/A"),
        ("Subscribers", format_count(info.get("subscriber_count"))),
        ("Total Videos", format_count(info.get("video_count"))),
        ("Uploader", info.get("uploader") or "N/A"),
    ]

    for label, value in rows:
        print(f"║  {label:<18}: {str(value):<33}║")

    print(f"╠{border}╣")

    # Description (truncated)
    desc = info.get("description") or "N/A"
    if len(desc) > 200:
        desc = desc[:200] + "..."
    print(f"║  Description:                                        ║")
    # Wrap description text
    for i in range(0, len(desc), 53):
        chunk = desc[i : i + 53]
        print(f"║  {chunk:<53}║")

    print(f"╠{border}╣")

    # Profile image URL
    profile_img = info.get("profile_image") or "N/A"
    print(f"║  Profile Image URL:                                  ║")
    for i in range(0, len(profile_img), 53):
        chunk = profile_img[i : i + 53]
        print(f"║  {chunk:<53}║")

    # Channel URL
    ch_url = info.get("channel_url") or "N/A"
    print(f"║  Channel URL:                                        ║")
    for i in range(0, len(ch_url), 53):
        chunk = ch_url[i : i + 53]
        print(f"║  {chunk:<53}║")

    # Tags
    tags = info.get("tags")
    if tags:
        tag_str = ", ".join(tags[:10])
        if len(tags) > 10:
            tag_str += f"  ... (+{len(tags) - 10} more)"
        print(f"╠{border}╣")
        print(f"║  Tags:                                               ║")
        for i in range(0, len(tag_str), 53):
            chunk = tag_str[i : i + 53]
            print(f"║  {chunk:<53}║")

    print(f"╚{border}╝\n")


def save_to_json(info: dict, filename: str = "channel_info.json") -> None:
    """Save the channel info to a JSON file."""
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(info, f, indent=2, ensure_ascii=False)
    print(f"✅ Channel info saved to {filename}")


def main():
    if len(sys.argv) > 1:
        url = sys.argv[1]
    else:
        print("=" * 45)
        print("  YouTube Channel Info Extractor (yt-dlp)")
        print("=" * 45)
        url = input("\n🔗 Enter YouTube channel URL: ").strip()

    if not url:
        print("❌ No URL provided. Exiting.")
        sys.exit(1)

    # Normalize URL — append /videos if it's just a channel handle
    if not any(path in url for path in ["/videos", "/about", "/playlists", "/streams"]):
        url = url.rstrip("/") + "/videos"

    print(f"\n⏳ Fetching channel info for:\n   {url}\n")

    try:
        info = get_channel_info(url)
        display_channel_info(info)

        save = input("💾 Save to JSON file? (y/n): ").strip().lower()
        if save == "y":
            save_to_json(info)

    except Exception as e:
        print(f"\n❌ Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()

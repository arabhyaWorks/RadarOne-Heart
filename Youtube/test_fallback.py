import yt_dlp

def test_fallback(channel_name):
    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": True,
        "playlistend": 1
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        try:
            print(f"Searching for {channel_name}...")
            # We search for the channel name, e.g., "PowerDrift channel"
            res = ydl.extract_info(f"ytsearch1:{channel_name} channel", download=False)
            if "entries" in res and res["entries"]:
                video = res["entries"][0]
                channel_url = video.get("channel_url")
                print(f"Found channel URL: {channel_url}")
                return channel_url
            else:
                print("No entries found.")
        except Exception as e:
            print(f"Error: {e}")

test_fallback("PowerDrift")

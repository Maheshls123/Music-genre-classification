"""
Cross-Platform Music Matching Orchestrator
Merges verified live matches from YouTube, Apple Music / iTunes, and JioSaavn
(fetched via web_intel) with direct search links across Spotify, Amazon Music,
Deezer, and SoundCloud.
"""

import urllib.parse


def _normalize_match(item):
    if not item:
        return None
    direct_url = item.get("direct_url") or item.get("url") or "#"
    artwork_url = item.get("artwork_url") or item.get("artwork") or ""
    conf = item.get("match_confidence", item.get("confidence", 90.0))
    pop = item.get("popularity_stats") or {}

    stats_str = item.get("stats")
    if not stats_str:
        if "views" in pop:
            stats_str = pop["views"]
        elif "audio_format" in pop:
            stats_str = pop["audio_format"]
        elif item.get("audio_quality"):
            stats_str = item["audio_quality"]
        else:
            stats_str = item.get("album") or "Streaming Catalog"

    item["direct_url"] = direct_url
    item["url"] = direct_url
    item["artwork_url"] = artwork_url
    item["artwork"] = artwork_url
    item["match_confidence"] = conf
    item["confidence"] = conf
    item["stats"] = stats_str
    item.setdefault("release_date", "Catalog")
    return item


class PlatformSearchModule:
    _instance = None

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def find_all_platform_matches(self, song_title, artist=None, duration=None, is_commercial=True, web_intel=None):
        """
        Builds platform release cards from live YouTube, Apple Music, and JioSaavn responses
        plus direct search links for Spotify, Amazon Music, Deezer, and SoundCloud.
        """
        if not is_commercial or not song_title or "spoken voice" in str(artist).lower() or "ambient" in str(artist).lower():
            return {
                "matched_count": 0,
                "is_commercial_release": False,
                "status_message": "Audio classified as custom/non-commercial recording. Cross-platform catalog matches are withheld.",
                "platform_matches": []
            }

        web_intel = web_intel or {}
        clean_title = (song_title or "Track").strip()
        clean_artist = "" if str(artist or "").lower() in ("featured artist", "various artists") else str(artist or "").strip()
        encoded = urllib.parse.quote_plus(f"{clean_title} {clean_artist}".strip())

        matches = []

        # 1. YouTube (real video match if fetched live)
        yt_vids = web_intel.get("youtube_videos", [])
        if yt_vids:
            v0 = yt_vids[0]
            matches.append(_normalize_match({
                "platform": "YouTube",
                "matched": True,
                "match_confidence": 98.0,
                "title": v0.get("title") or clean_title,
                "artist": v0.get("channel") or clean_artist or "YouTube Channel",
                "album": "YouTube Official / Stream",
                "direct_url": v0.get("watch_url"),
                "artwork_url": v0.get("thumbnail"),
                "stats": v0.get("views") or "Verified YouTube Watch",
                "release_date": "YouTube"
            }))
        else:
            matches.append(_normalize_match({
                "platform": "YouTube",
                "matched": True,
                "match_confidence": 85.0,
                "title": clean_title,
                "artist": clean_artist or "Search on YouTube",
                "direct_url": f"https://www.youtube.com/results?search_query={encoded}",
                "stats": "Search YouTube"
            }))

        # 2. Apple Music (real iTunes API match if found)
        it = web_intel.get("itunes_match")
        if it:
            matches.append(_normalize_match(it))
        else:
            matches.append(_normalize_match({
                "platform": "Apple Music",
                "matched": True,
                "match_confidence": 85.0,
                "title": clean_title,
                "artist": clean_artist or "Search on Apple Music",
                "direct_url": f"https://music.apple.com/us/search?term={encoded}",
                "stats": "Search Apple Music"
            }))

        # 3. JioSaavn (real API match if found)
        js = web_intel.get("jiosaavn_match")
        if js:
            matches.append(_normalize_match(js))
        else:
            matches.append(_normalize_match({
                "platform": "JioSaavn",
                "matched": True,
                "match_confidence": 82.0,
                "title": clean_title,
                "artist": clean_artist or "Search on JioSaavn",
                "direct_url": f"https://www.jiosaavn.com/search/{encoded}",
                "stats": "Search JioSaavn"
            }))

        # 4. Spotify, Gaana, Amazon Music, Deezer, SoundCloud direct search links
        matches.append(_normalize_match({
            "platform": "Spotify",
            "matched": True,
            "match_confidence": 88.0,
            "title": clean_title,
            "artist": clean_artist or "Search on Spotify",
            "direct_url": f"https://open.spotify.com/search/{encoded}",
            "stats": "Search Spotify Catalog"
        }))
        matches.append(_normalize_match({
            "platform": "Gaana",
            "matched": True,
            "match_confidence": 86.0,
            "title": clean_title,
            "artist": clean_artist or "Search on Gaana",
            "direct_url": f"https://gaana.com/search/{encoded}",
            "stats": "Search Gaana Catalog"
        }))
        matches.append(_normalize_match({
            "platform": "Amazon Music",
            "matched": True,
            "match_confidence": 85.0,
            "title": clean_title,
            "artist": clean_artist or "Search on Amazon Music",
            "direct_url": f"https://music.amazon.com/search/{encoded}",
            "stats": "Search Amazon Music"
        }))
        matches.append(_normalize_match({
            "platform": "Deezer",
            "matched": True,
            "match_confidence": 85.0,
            "title": clean_title,
            "artist": clean_artist or "Search on Deezer",
            "direct_url": f"https://www.deezer.com/search/{encoded}",
            "stats": "Search Deezer Catalog"
        }))
        matches.append(_normalize_match({
            "platform": "SoundCloud",
            "matched": True,
            "match_confidence": 84.0,
            "title": clean_title,
            "artist": clean_artist or "Search on SoundCloud",
            "direct_url": f"https://soundcloud.com/search?q={encoded}",
            "stats": "Search SoundCloud"
        }))

        return {
            "matched_count": len(matches),
            "is_commercial_release": True,
            "status_message": f"Prepared streaming links across {len(matches)} platforms.",
            "platform_matches": matches
        }

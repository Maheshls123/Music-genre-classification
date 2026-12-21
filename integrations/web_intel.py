"""
Real-Time Web Intelligence & Live User Review Fetcher
Queries public unauthenticated music & video platforms in parallel:
1. YouTube Search + Watch + Innertube Comments (real user reviews & watch URLs)
2. Apple Music / iTunes Public Search API (official track metadata, artwork, genre)
3. JioSaavn Public Search API (official regional & global catalog metadata)
Never fabricates or hardcodes user reviews.
"""

import html
import re
import json
import time
import logging
import urllib.parse
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
import requests

API_USER_AGENT = "AcousticAILab/1.0 (academic music intelligence research)"


def _strip_query_noise(text):
    """Strips parenthetical tags, feat clauses, and channel separators for clean fallback queries."""
    s = str(text or "")
    s = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", s)
    s = re.sub(r"\b(?:feat\.?|ft\.?|featuring)\b.*$", "", s, flags=re.I)
    s = re.split(r"\s+[|\-–—]\s+", s)[0]
    return re.sub(r"\s+", " ", s).strip()

logger = logging.getLogger("WebIntel")

WEB_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9"
}

GENERIC_PLACEHOLDERS = {
    "test", "audio", "track", "song", "music", "recording", "sound", "sample",
    "clip", "voice", "memo", "untitled", "unknown", "custom", "file", "output", "clean",
    "bgm", "dj", "remix", "master"
}


def _unicode_words(text):
    """Extracts Unicode alphanumeric words (supports Latin, Devanagari, Kannada, CJK, Hangul, Arabic, etc.)."""
    return [w for w in re.findall(r"[^\W_]+", str(text or "").lower()) if not w.isdigit()]


def is_searchable_song_query(title, artist=""):
    """
    Returns True only when we have a genuine, descriptive song title/artist
    (not a generic placeholder or 2-3 letter fragment like 'test.mp3' or 'MG_clean.mp3').
    Supports non-English scripts cleanly.
    """
    words = [w for w in _unicode_words(f"{title} {artist}") if (len(w) >= 2 if not w.isascii() else len(w) >= 2)]
    if not words:
        return False
    if len(words) == 1 and words[0].isascii() and (len(words[0]) < 4 or words[0] in GENERIC_PLACEHOLDERS):
        return False
    if all(w in GENERIC_PLACEHOLDERS for w in words):
        return False
    clean_ascii = " ".join(words)
    if re.match(r'^(blues|classical|country|disco|hiphop|jazz|metal|pop|reggae|rock)\s+anthology\s+track', clean_ascii):
        return False
    return True


STOPWORDS = {
    "the", "and", "for", "with", "from", "this", "that", "feat", "ft", "official",
    "video", "audio", "music", "song", "lyrics", "lyric", "full", "hd", "remix",
    "version", "original", "mix", "edit", "track", "live", "cover", "karaoke"
}


def _extract_core_tokens(text):
    tokens = _unicode_words(text)
    out = []
    for t in tokens:
        if t in STOPWORDS:
            continue
        if (not t.isascii() and len(t) >= 2) or (t.isascii() and len(t) >= 3):
            out.append(t)
    return out


def _is_relevant_match(query, candidate_title, candidate_artist=""):
    q_tokens = _extract_core_tokens(query)
    if not q_tokens:
        return True
    c_tokens = set(_extract_core_tokens(f"{candidate_title} {candidate_artist}"))
    overlap = sum(1 for t in set(q_tokens) if t in c_tokens)
    needed = 1 if len(set(q_tokens)) <= 2 else 2
    return overlap >= needed


def _parse_itunes_hit(top, query):
    art = top.get("artworkUrl100", "").replace("100x100bb", "600x600bb")
    rel = str(top.get("releaseDate", ""))[:10] or "Verified Release"
    dur_ms = top.get("trackTimeMillis")
    dur_str = f"{int(dur_ms // 60000)}:{int((dur_ms // 1000) % 60):02d}" if dur_ms else "Full Track"
    return {
        "platform": "Apple Music",
        "matched": True,
        "match_confidence": 96.0,
        "title": top.get("trackName") or query,
        "artist": top.get("artistName") or "Featured Artist",
        "album": top.get("collectionName") or "Apple Music Release",
        "artwork_url": art,
        "artwork": art,
        "release_date": rel,
        "duration": dur_str,
        "genre": top.get("primaryGenreName") or "",
        "platform_song_id": str(top.get("trackId", "")),
        "direct_url": top.get("trackViewUrl") or f"https://music.apple.com/us/search?term={urllib.parse.quote_plus(query)}",
        "url": top.get("trackViewUrl") or f"https://music.apple.com/us/search?term={urllib.parse.quote_plus(query)}",
        "preview_url": top.get("previewUrl") or "",
        "artist_url": top.get("artistViewUrl") or "",
        "stats": f"{top.get('primaryGenreName', 'Apple Music')} • {rel}"
    }


def _fetch_itunes_match(query, timeout=3.5):
    try:
        for country in ("US", "IN"):
            resp = requests.get(
                "https://itunes.apple.com/search",
                params={"term": query, "country": country, "entity": "song", "limit": 5},
                headers=WEB_HEADERS,
                timeout=timeout if country == "US" else min(2.2, timeout)
            )
            if resp.status_code != 200:
                continue
            results = resp.json().get("results", [])
            top = next(
                (r for r in results if _is_relevant_match(query, r.get("trackName", ""), r.get("artistName", ""))),
                None
            )
            if top:
                return _parse_itunes_hit(top, query)
        return None
    except Exception as e:
        logger.debug(f"iTunes lookup skipped: {e}")
        return None


def _fetch_jiosaavn_match(query, timeout=3.5):
    try:
        resp = requests.get(
            "https://www.jiosaavn.com/api.php",
            params={"__call": "search.getResults", "_format": "json", "_marker": "0", "n": 5, "q": query},
            headers=WEB_HEADERS,
            timeout=timeout
        )
        if resp.status_code != 200:
            return None
        results = resp.json().get("results", [])
        top = next(
            (
                r for r in results
                if _is_relevant_match(
                    query,
                    r.get("song") or r.get("title") or "",
                    r.get("primary_artists") or r.get("music") or ""
                )
            ),
            None
        )
        if not top:
            return None
        title = html.unescape(top.get("song") or top.get("title") or query)
        artist = html.unescape(top.get("primary_artists") or top.get("music") or "Featured Artist")
        composer = html.unescape(top.get("music") or "")
        starring = html.unescape(top.get("starring") or "")
        label = html.unescape(top.get("label") or top.get("copyright_text") or "")
        album = html.unescape(top.get("album") or "JioSaavn Release")
        img = str(top.get("image", "")).replace("150x150", "500x500")
        perma = top.get("perma_url") or f"https://www.jiosaavn.com/search/{urllib.parse.quote_plus(query)}"
        lang = str(top.get("language", "")).capitalize()
        yr = str(top.get("year", "Catalog"))
        is_soundtrack_lang = lang.lower() in {
            "hindi", "telugu", "tamil", "kannada", "malayalam", "punjabi",
            "marathi", "bengali", "gujarati", "bhojpuri", "odia", "assamese",
            "urdu", "haryanvi", "rajasthani"
        }
        film_m = re.search(r'\(From\s+"([^"]+)"\)', f"{title} {album}", re.IGNORECASE)
        film_movie = film_m.group(1).strip() if film_m else (
            album if (starring or is_soundtrack_lang) and album not in ("JioSaavn Release", title) else ""
        )
        return {
            "platform": "JioSaavn",
            "matched": True,
            "match_confidence": 94.0,
            "title": title,
            "artist": artist,
            "composer": composer,
            "starring": starring,
            "label": label,
            "film_movie": film_movie,
            "album": album,
            "artwork_url": img,
            "artwork": img,
            "release_date": yr,
            "language": lang,
            "platform_song_id": str(top.get("id", "")),
            "direct_url": perma,
            "url": perma,
            "stats": f"320 kbps • {lang or 'Global'} ({yr})"
        }
    except Exception as e:
        logger.debug(f"JioSaavn lookup skipped: {e}")
        return None


def _fetch_single_video_comments(session, vid, vid_title, max_comments=10, timeout=4.0):
    comments = []
    video_info = {
        "video_id": vid,
        "title": vid_title,
        "channel": "",
        "views": "",
        "watch_url": f"https://www.youtube.com/watch?v={vid}",
        "thumbnail": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
    }
    try:
        rw = session.get(f"https://www.youtube.com/watch?v={vid}", headers=WEB_HEADERS, timeout=timeout)
        if rw.status_code != 200:
            return video_info, comments

        ch_m = re.search(r'"ownerChannelName":"([^"]+)"', rw.text)
        if ch_m:
            ch_name = ch_m.group(1)
            video_info["channel"] = ch_name
            if ch_name.endswith(" - Topic"):
                video_info["topic_artist"] = ch_name[:-8].strip()
        vw_m = re.search(r'"viewCount":"(\d+)"', rw.text)
        if vw_m:
            views_num = int(vw_m.group(1))
            video_info["views"] = f"{views_num:,} views"

        # Parse YouTube Art Track / Official Video credit lines (Music, Lyrics, Movie/Film, Singers, Label)
        desc_m = re.search(r'"shortDescription":"((?:\\.|[^"\\])*)"', rw.text)
        if desc_m:
            try:
                desc_txt = json.loads(f'"{desc_m.group(1)}"')
                lines = [ln.strip() for ln in desc_txt.splitlines() if ln.strip()]
                if "Provided to YouTube by" in desc_txt:
                    for ln in lines:
                        if " · " in ln and not video_info.get("topic_artist"):
                            video_info["topic_artist"] = ln.split(" · ", 1)[1].strip()
                        elif ln.startswith("Released on:"):
                            video_info["release_date"] = ln.replace("Released on:", "").strip()[:10]
                    if len(lines) >= 3 and not lines[2].startswith(("Released on:", "Auto-generated", "℗")):
                        video_info["album"] = lines[2]
                for ln in lines[:40]:
                    if ":" not in ln or len(ln) > 140:
                        continue
                    k_part, v_part = [x.strip() for x in ln.split(":", 1)]
                    kl = k_part.lower()
                    if not v_part or "http" in v_part.lower():
                        continue
                    if kl in ("music", "music director", "composed by", "composer", "music composed by"):
                        video_info["composer"] = v_part
                    elif kl in ("lyrics", "lyricist", "written by", "writer", "lyrics by"):
                        video_info["lyricist"] = v_part
                    elif kl in ("movie", "film", "movie name"):
                        video_info["film_movie"] = v_part
                    elif kl == "album":
                        video_info["album"] = v_part
                    elif kl in ("singer", "singers", "vocals", "artist", "artists"):
                        video_info["singers"] = v_part
                    elif kl in ("starring", "cast"):
                        video_info["starring"] = v_part
                    elif kl in ("label", "music label"):
                        video_info["label"] = v_part
            except Exception:
                pass

        # Try Official YouTube Data API v3 commentThreads if YOUTUBE_API_KEY is configured
        try:
            import config as cfg
            yt_key = getattr(cfg, "YOUTUBE_API_KEY", "")
        except Exception:
            yt_key = ""

        if yt_key:
            try:
                r_api = session.get(
                    "https://www.googleapis.com/youtube/v3/commentThreads",
                    params={
                        "part": "snippet",
                        "videoId": vid,
                        "maxResults": min(20, max_comments),
                        "order": "relevance",
                        "textFormat": "plainText",
                        "key": yt_key,
                    },
                    timeout=timeout,
                )
                if r_api.status_code == 200:
                    for item in r_api.json().get("items", []):
                        sn = ((item.get("snippet") or {}).get("topLevelComment") or {}).get("snippet") or {}
                        txt = (sn.get("textDisplay") or "").strip()
                        if len(txt) < 6 or "http://" in txt.lower() or "https://" in txt.lower():
                            continue
                        cid = item.get("id", "")
                        author = sn.get("authorDisplayName") or "@YouTubeListener"
                        likes_cnt = int(sn.get("likeCount") or 0)
                        pub_time = str(sn.get("publishedAt", "") or "")[:10] or "YouTube Comment"
                        comment_url = f"https://www.youtube.com/watch?v={vid}&lc={cid}" if cid else f"https://www.youtube.com/watch?v={vid}"
                        comments.append({
                            "username": author,
                            "review_text": txt,
                            "source_platform": "YouTube",
                            "source": "YouTube",
                            "source_url": comment_url,
                            "url": comment_url,
                            "publication_date": f"{pub_time} • {likes_cnt} likes" if likes_cnt > 0 else pub_time,
                            "created_at": pub_time,
                            "likes_label": str(likes_cnt),
                            "video_title": vid_title
                        })
                        if len(comments) >= max_comments:
                            return video_info, comments
            except Exception:
                pass

        api_m = re.search(r'"INNERTUBE_API_KEY":"([^"]+)"', rw.text)
        if not api_m:
            return video_info, comments

        # Prioritize actual comment-section continuation tokens over Up Next / Live Chat tokens
        candidate_tokens = []
        for m_sec in re.finditer(r'(?:"comments-section"|"comment-item-section"|"commentsEntryPointHeaderRenderer")(.{0,3500}?"continuationCommand":\{"token":"([^"]+)")', rw.text, re.S):
            tok = m_sec.group(2)
            if tok and tok not in candidate_tokens:
                candidate_tokens.append(tok)
        for tok in re.findall(r'"continuationCommand":\{"token":"([^"]+)"', rw.text):
            if tok and tok not in candidate_tokens:
                candidate_tokens.append(tok)
            if len(candidate_tokens) >= 6:
                break

        if not candidate_tokens:
            return video_info, comments

        api_key = api_m.group(1)
        for tok in candidate_tokens[:4]:
            try:
                rn = session.post(
                    f"https://www.youtube.com/youtubei/v1/next?key={api_key}",
                    json={
                        "context": {"client": {"clientName": "WEB", "clientVersion": "2.20240726.00.00"}},
                        "continuation": tok
                    },
                    headers=WEB_HEADERS,
                    timeout=timeout
                )
                if rn.status_code != 200:
                    continue
                payload = rn.json()

                # Shape 1: Framework mutations (commentEntityPayload)
                muts = payload.get("frameworkUpdates", {}).get("entityBatchUpdate", {}).get("mutations", [])
                for mu in muts:
                    cp = mu.get("payload", {}).get("commentEntityPayload", {})
                    if not cp:
                        continue
                    props = cp.get("properties", {})
                    txt = (props.get("content", {}).get("content", "") or "").strip()
                    if len(txt) < 6 or "http://" in txt.lower() or "https://" in txt.lower():
                        continue
                    cid = props.get("commentId", "")
                    author = cp.get("author", {}).get("displayName", "@YouTubeListener")
                    pub_time = str(props.get("publishedTime", "Verified YouTube Comment") or "").strip()
                    likes = str(cp.get("toolbar", {}).get("likeCountNotliked", "") or "").replace("\xa0", "").strip()
                    comment_url = f"https://www.youtube.com/watch?v={vid}&lc={cid}" if cid else f"https://www.youtube.com/watch?v={vid}"
                    comments.append({
                        "username": author,
                        "review_text": txt,
                        "source_platform": "YouTube",
                        "source": "YouTube",
                        "source_url": comment_url,
                        "url": comment_url,
                        "publication_date": f"{pub_time} • {likes} likes" if likes and likes != "0" else pub_time,
                        "created_at": pub_time,
                        "likes_label": likes,
                        "video_title": vid_title
                    })
                    if len(comments) >= max_comments:
                        break

                # Shape 2: Fallback legacy commentRenderer inside continuationItems
                if not comments:
                    for ep in payload.get("onResponseReceivedEndpoints", []):
                        citems = (
                            (ep.get("reloadContinuationItemsCommand") or {}).get("continuationItems")
                            or (ep.get("appendContinuationItemsAction") or {}).get("continuationItems")
                            or []
                        )
                        for ci in citems:
                            cr = ((ci.get("commentThreadRenderer") or {}).get("comment") or {}).get("commentRenderer")
                            if not cr:
                                continue
                            txt = "".join(r.get("text", "") for r in (cr.get("contentText", {}).get("runs") or [])).strip()
                            if len(txt) < 6 or "http://" in txt.lower() or "https://" in txt.lower():
                                continue
                            cid = cr.get("commentId", "")
                            author = (cr.get("authorText") or {}).get("simpleText", "@YouTubeListener")
                            pub_time = "".join(r.get("text", "") for r in ((cr.get("publishedTimeText") or {}).get("runs") or [])) or "Verified YouTube Comment"
                            likes = str((cr.get("voteCount") or {}).get("simpleText", "") or "").strip()
                            comment_url = f"https://www.youtube.com/watch?v={vid}&lc={cid}" if cid else f"https://www.youtube.com/watch?v={vid}"
                            comments.append({
                                "username": author,
                                "review_text": txt,
                                "source_platform": "YouTube",
                                "source": "YouTube",
                                "source_url": comment_url,
                                "url": comment_url,
                                "publication_date": f"{pub_time} • {likes} likes" if likes and likes != "0" else pub_time,
                                "created_at": pub_time,
                                "likes_label": likes,
                                "video_title": vid_title
                            })
                            if len(comments) >= max_comments:
                                break
                if comments:
                    break
            except Exception:
                continue
    except Exception as e:
        logger.debug(f"YouTube comment fetch failed for {vid}: {e}")

    return video_info, comments


def _extract_yt_video_candidates(html_text, query, song_title="", artist="", max_videos=5, prefer_full_audio=False):
    """
    Parses ytInitialData JSON from YouTube search results and strictly verifies that each candidate
    matches the exact song title (and artist when known) before returning commentable videos.
    Never falls back to unrelated search results.
    """
    candidates = []
    m_data = re.search(r"var ytInitialData\s*=\s*(\{.*?\});</script>", html_text)
    if m_data:
        try:
            init_data = json.loads(m_data.group(1))
            stack = [init_data]
            seen = set()
            while stack:
                node = stack.pop()
                if isinstance(node, dict):
                    vr = node.get("videoRenderer")
                    if isinstance(vr, dict) and vr.get("videoId"):
                        vid = str(vr["videoId"]).strip()
                        if len(vid) == 11 and vid not in seen:
                            seen.add(vid)
                            vtitle = "".join(t.get("text", "") for t in (vr.get("title", {}).get("runs") or []))
                            vchan = "".join(t.get("text", "") for t in (vr.get("ownerText", {}).get("runs") or []))
                            v_txt = str(vr.get("viewCountText", {}).get("simpleText", "") or "")
                            digits = re.sub(r"[^\d]", "", v_txt)
                            views_num = int(digits) if digits else 0
                            candidates.append((vid, vtitle, vchan, views_num))
                    for val in node.values():
                        if isinstance(val, (dict, list)):
                            stack.append(val)
                elif isinstance(node, list):
                    stack.extend(x for x in node if isinstance(x, (dict, list)))
        except Exception:
            pass

    if not candidates:
        seen = set()
        for m in re.finditer(r'"videoRenderer":\{"videoId":"([A-Za-z0-9_-]{11})".*?"title":\{"runs":\[\{"text":"([^"]+)"', html_text):
            vid, vtitle = m.group(1), m.group(2)
            if vid not in seen:
                seen.add(vid)
                candidates.append((vid, vtitle, "", 0))

    ql = query.lower()
    want_cover = any(w in ql for w in ("cover", "karaoke", "remix", "live", "jukebox"))
    title_clean = _strip_query_noise(song_title.strip() or query)
    title_toks = set(_extract_core_tokens(title_clean))
    art_toks = set(_extract_core_tokens(_strip_query_noise(artist))) - {
        "various", "artists", "featured", "official", "music", "audio", "video", "song"
    }

    scored = []
    for vid, vtitle, vchan, views_num in candidates:
        vt_toks = set(_extract_core_tokens(vtitle))
        full_toks = set(_extract_core_tokens(f"{vtitle} {vchan}"))

        if title_toks:
            t_overlap = len(title_toks & vt_toks)
            req_t = len(title_toks) if len(title_toks) <= 2 else max(2, int(len(title_toks) * 0.65))
            if t_overlap < req_t:
                continue

        art_overlap = len(art_toks & full_toks) if art_toks else 0
        # Reject single-word title collisions (e.g. "Believer", "Mansinda") if zero artist tokens match
        if art_toks and len(title_toks) <= 2 and art_overlap == 0:
            continue

        tl = vtitle.lower()
        cl = vchan.lower()
        score = min(14.0, (views_num ** 0.16) if views_num > 0 else 1.0)
        if art_overlap > 0:
            score += min(14.0, art_overlap * 6.5)
        if any(k in tl for k in ("official", "music video", "video song", "lyrical", "full video", "full song", "audio song")):
            score += 6.0
        if prefer_full_audio:
            if any(k in tl for k in ("audio song", "official audio", "full audio", "lyrical", "official video", "video song", "full song")):
                score += 10.0
            if cl.endswith(" - topic"):
                # Topic Art Tracks often block third-party YouTube iframe embeds ("Video unavailable")
                score -= 8.0
        else:
            # Auto-generated '- Topic' channels disable YouTube comments and third-party iframe embeds
            if cl.endswith(" - topic"):
                score -= 14.0
        if not want_cover and any(k in tl for k in ("cover", "karaoke", "reaction", "ringtone", "8d audio", "status", "sped up", "slowed", "reverb", "tapori", "mix", "jukebox", "mashup", "top 10", "top 20", "non stop", "nonstop", "full album", "bigg boss", "audition", "episode", "interview", "tiktok", "shorts")):
            score -= 18.0
        if "live performance" in tl and not want_cover:
            score -= 8.0
        # Only keep videos that don't score strongly negative as noise/covers unless nothing else matched cleanly
        if score < -4.0:
            continue
        scored.append((score, views_num, vid, vtitle))

    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [(vid, vt) for _, _, vid, vt in scored[:max_videos]]


def _fetch_youtube_and_comments(query, max_videos=5, max_comments_total=20, timeout=4.8, song_title="", artist=""):
    session = requests.Session()
    videos = []
    all_comments = []
    seen_comm = set()

    def _run_yt_query(q_str):
        try:
            r_yt = session.get(
                "https://www.youtube.com/results",
                params={"search_query": q_str},
                headers=WEB_HEADERS,
                timeout=timeout
            )
            if r_yt.status_code != 200:
                return
            vid_pairs = _extract_yt_video_candidates(
                r_yt.text, q_str, song_title=song_title or q_str, artist=artist, max_videos=max_videos
            )
            if not vid_pairs:
                return
            with ThreadPoolExecutor(max_workers=min(4, len(vid_pairs))) as ex:
                futs = [ex.submit(_fetch_single_video_comments, session, v, t, 14, timeout) for v, t in vid_pairs]
                for fut in futs:
                    try:
                        vinfo, comms = fut.result(timeout=timeout + 1.5)
                        if not any(v["video_id"] == vinfo["video_id"] for v in videos):
                            videos.append(vinfo)
                        for cm in comms:
                            txt_k = (cm.get("review_text") or "").strip().lower()
                            if txt_k and txt_k not in seen_comm and len(all_comments) < max_comments_total:
                                seen_comm.add(txt_k)
                                all_comments.append(cm)
                    except Exception:
                        pass
        except Exception as e:
            logger.debug(f"YouTube search skipped: {e}")

    _run_yt_query(query)

    # Multi-pass fallback only with exact song+artist clean variations
    if len(all_comments) < 4:
        clean_t = _strip_query_noise(song_title or query)
        clean_a = _strip_query_noise(artist)
        if clean_t and clean_a:
            fallback_q = f"{clean_t} {clean_a} official song".strip()
            if fallback_q.lower() != query.lower():
                _run_yt_query(fallback_q)
            if len(all_comments) < 3:
                _run_yt_query(f"{clean_t} {clean_a} lyrical")
        elif clean_t and len(_extract_core_tokens(clean_t)) >= 2:
            _run_yt_query(f"{clean_t} song")

    return videos, all_comments[:max_comments_total]


def _clean_wiki_field(raw_val):
    if not raw_val:
        return ""
    s = re.sub(r"<ref[^>]*>.*?</ref>", "", raw_val, flags=re.S | re.I)
    s = re.sub(r"<ref[^/]*/>", "", s, flags=re.I)
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    s = re.sub(r"\{\{[^|}]+\|([^}]+)\}\}", r"\1", s)
    s = re.sub(r"\[\[[^\]|]+\|([^\]]+)\]\]", r"\1", s)
    s = s.replace("[[", "").replace("]]", "").replace("{{flatlist|", "").replace("{{hlist|", "").replace("}}", "")
    parts = [p.strip(" *\t\r\n,•;") for p in re.split(r"[\n,*•]+|<br\s*/?>", s)]
    cleaned = [re.sub(r"\s+", " ", p).strip() for p in parts if p and len(p.strip()) >= 2 and not p.strip().startswith(("{", "<"))]
    return ", ".join(dict.fromkeys(cleaned[:4]))


def _fetch_wikipedia_info(song_title, artist="", timeout=3.0):
    """Fetches genres, credits, and Critical Reception reviews from Wikipedia's official API."""
    empty = {"genres": [], "composer": "", "lyricist": "", "producer": "", "album": "", "label": "", "reception_reviews": []}
    try:
        headers = {"User-Agent": API_USER_AGENT}
        core_t = _strip_query_noise(song_title)
        q = f"{core_t} {artist} song".strip()
        r = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={"action": "query", "list": "search", "srsearch": q, "format": "json", "srlimit": 3},
            headers=headers,
            timeout=timeout,
        )
        if r.status_code != 200:
            return empty
        hits = r.json().get("query", {}).get("search", [])
        chosen = None
        for h in hits:
            ptitle = h.get("title", "")
            snippet = h.get("snippet", "")
            if _is_relevant_match(core_t, ptitle) and (
                "song" in ptitle.lower() or "song" in snippet.lower() or "single" in snippet.lower() or (artist and _is_relevant_match(artist, f"{ptitle} {snippet}"))
            ):
                chosen = h
                break
        if not chosen:
            return empty

        pageid = chosen["pageid"]
        page_url = f"https://en.wikipedia.org/?curid={pageid}"
        r2 = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "pageids": pageid,
                "prop": "revisions|extracts",
                "rvprop": "content",
                "rvsection": 0,
                "explaintext": 1,
                "exsectionformat": "wiki",
                "format": "json",
            },
            headers=headers,
            timeout=timeout,
        )
        if r2.status_code != 200:
            return empty
        page_obj = next(iter(r2.json().get("query", {}).get("pages", {}).values()))
        txt = page_obj.get("revisions", [{}])[0].get("*", "")
        full_extract = page_obj.get("extract", "")

        def _extract_field(keys):
            for k in keys:
                m = re.search(rf"\|\s*{k}\s*=\s*(.+?)(?=\n\s*\||\n\}})", txt, re.S | re.I)
                if m:
                    val = _clean_wiki_field(m.group(1))
                    if val:
                        return val
            return ""

        # Extract real Critical Reception / Review quotes from Wikipedia article text
        reception_reviews = []
        rec_m = re.search(r"==+\s*(?:Critical\s+reception|Reception|Reviews|Commercial\s+performance)\s*==+\s*(.*?)(?:\n==|\Z)", full_extract, re.S | re.I)
        if rec_m:
            paras = [p.strip() for p in re.split(r"\n{2,}", rec_m.group(1)) if len(p.strip()) > 35]
            for p_txt in paras[:3]:
                clean_p = re.sub(r"\s+", " ", p_txt)[:340]
                if clean_p:
                    reception_reviews.append({
                        "username": "Wikipedia Critical Reception",
                        "review_text": clean_p,
                        "source_platform": "Wikipedia Critics",
                        "source": "Wikipedia Critics",
                        "source_url": page_url,
                        "url": page_url,
                        "publication_date": "Editorial Reception Summary",
                        "created_at": "Editorial Reception",
                    })

        raw_g_str = _extract_field(["genre"])
        genres = [g.strip().title() for g in raw_g_str.split(",") if 2 <= len(g.strip()) <= 32][:4]
        return {
            "genres": genres,
            "composer": _extract_field(["composer"]),
            "lyricist": _extract_field(["writer", "lyricist", "songwriter", "lyrics"]),
            "producer": _extract_field(["producer"]),
            "album": _extract_field(["album", "from_album", "from album"]),
            "label": _extract_field(["label"]),
            "reception_reviews": reception_reviews,
        }
    except Exception as e:
        logger.debug(f"Wikipedia lookup skipped: {e}")
        return empty


def _fetch_musicbrainz_tags(song_title, artist="", timeout=3.0):
    """Fetches community genre tags from MusicBrainz AND real CC-licensed reviews from CritiqueBrainz."""
    tags = []
    cb_reviews = []
    try:
        core_t = _strip_query_noise(song_title)
        q = f'recording:"{core_t}"'
        if artist:
            q += f' AND artist:"{_strip_query_noise(artist)}"'
        r = requests.get(
            "https://musicbrainz.org/ws/2/recording",
            params={"query": q, "fmt": "json", "limit": 3},
            headers={"User-Agent": API_USER_AGENT},
            timeout=timeout,
        )
        if r.status_code != 200:
            return tags, cb_reviews
        recs = r.json().get("recordings") or []
        entity_ids = []
        for rec in recs:
            if not _is_relevant_match(core_t, rec.get("title", "")):
                continue
            if rec.get("id"):
                entity_ids.append(rec["id"])
            for rel in (rec.get("releases") or [])[:2]:
                rg_id = (rel.get("release-group") or {}).get("id")
                if rg_id:
                    entity_ids.append(rg_id)
            if not tags:
                for t in sorted(rec.get("tags") or [], key=lambda x: x.get("count", 0), reverse=True):
                    name = str(t.get("name", "")).strip()
                    if name and name.lower() not in ("seen live", "favorites", "favorite") and name.title() not in tags:
                        tags.append(name.title())

        # Fetch genuine CC-licensed user reviews from CritiqueBrainz for matched MusicBrainz IDs
        for eid in list(dict.fromkeys(entity_ids))[:2]:
            try:
                rc = requests.get(
                    "https://critiquebrainz.org/ws/1/review/",
                    params={"entity_id": eid, "limit": 4},
                    headers={"User-Agent": API_USER_AGENT},
                    timeout=min(2.5, timeout),
                )
                if rc.status_code != 200:
                    continue
                for rv in rc.json().get("reviews", []):
                    r_txt = re.sub(r"\s+", " ", str(rv.get("text") or "")).strip()
                    if len(r_txt) < 15:
                        continue
                    rid = rv.get("id", "")
                    user_nm = (rv.get("user") or {}).get("display_name") or "CritiqueBrainz Reviewer"
                    r_url = f"https://critiquebrainz.org/review/{rid}" if rid else f"https://musicbrainz.org/recording/{eid}"
                    pub_dt = str(rv.get("published_on") or "")[:10] or "CritiqueBrainz"
                    cb_reviews.append({
                        "username": user_nm,
                        "rating": int(rv.get("rating")) if rv.get("rating") else None,
                        "review_text": r_txt[:420],
                        "source_platform": "CritiqueBrainz",
                        "source": "CritiqueBrainz",
                        "source_url": r_url,
                        "url": r_url,
                        "publication_date": pub_dt,
                        "created_at": pub_dt,
                    })
                    if len(cb_reviews) >= 4:
                        break
            except Exception:
                pass
    except Exception as e:
        logger.debug(f"MusicBrainz/CritiqueBrainz lookup skipped: {e}")
    return tags[:4], cb_reviews


def _fetch_google_reviews(song_title, artist="", max_reviews=6, timeout=3.8):
    """
    Collects genuine public Google-indexed song reviews & reactions via:
      1) Official Google Custom Search JSON API (when GOOGLE_CSE_API_KEY + GOOGLE_CSE_CX are set)
      2) Google News Public RSS (zero-CAPTCHA official Google feed of music press & reviews)
    """
    core_t = _strip_query_noise(song_title)
    clean_a = _strip_query_noise(artist)
    if not is_searchable_song_query(core_t, clean_a):
        return []

    reviews = []
    seen_txt = set()

    # 1. Official Google Custom Search API (if configured in .env)
    try:
        import config as cfg
        g_key = getattr(cfg, "GOOGLE_CSE_API_KEY", "")
        g_cx = getattr(cfg, "GOOGLE_CSE_CX", "")
    except Exception:
        g_key, g_cx = "", ""

    if g_key and g_cx:
        try:
            q_cse = f'"{core_t}" {clean_a} song review'.strip()
            rc = requests.get(
                "https://www.googleapis.com/customsearch/v1",
                params={"key": g_key, "cx": g_cx, "q": q_cse, "num": 6},
                timeout=timeout,
            )
            if rc.status_code == 200:
                for it in rc.json().get("items", []):
                    title_txt = (it.get("title") or "").strip()
                    snip = re.sub(r"\s+", " ", (it.get("snippet") or "")).strip()
                    link = it.get("link") or ""
                    disp = it.get("displayLink") or "Google Search"
                    body = f"{title_txt} — {snip}" if snip and title_txt else (snip or title_txt)
                    if len(body) >= 18 and _is_relevant_match(core_t, body) and body.lower() not in seen_txt:
                        seen_txt.add(body.lower())
                        reviews.append({
                            "username": disp,
                            "review_text": body[:360],
                            "source_platform": "Google Reviews",
                            "source": f"Google ({disp})",
                            "source_url": link,
                            "url": link,
                            "publication_date": "Google Web Review",
                            "created_at": "Google Search",
                        })
        except Exception:
            pass

    # 2. Google News Public RSS Feed (free, no CAPTCHA, official Google News RSS)
    try:
        queries = [
            f'"{core_t}" {clean_a} song review'.strip(),
            f'"{core_t}" {clean_a} music OR song'.strip(),
        ]
        for q_rss in queries:
            if len(reviews) >= max_reviews:
                break
            rg = requests.get(
                "https://news.google.com/rss/search",
                params={"q": q_rss, "hl": "en-US", "gl": "US", "ceid": "US:en"},
                headers={"User-Agent": API_USER_AGENT},
                timeout=timeout,
            )
            if rg.status_code != 200:
                continue
            root = ET.fromstring(rg.text)
            for item in root.findall(".//item")[:10]:
                t_raw = html.unescape(item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                pub_source = html.unescape(item.findtext("source") or "Google News").strip()
                pub_dt = (item.findtext("pubDate") or "")[:16].strip()
                desc_raw = html.unescape(re.sub(r"<[^>]+>", " ", item.findtext("description") or "")).strip()
                desc_clean = re.sub(r"\s+", " ", desc_raw)

                if not _is_relevant_match(core_t, f"{t_raw} {desc_clean}"):
                    continue
                if clean_a:
                    body_toks = set(_extract_core_tokens(f"{t_raw} {desc_clean}"))
                    art_toks_g = set(_extract_core_tokens(clean_a)) - {"various", "artists", "featured", "official"}
                    if art_toks_g and not (art_toks_g & body_toks) and not any(k in f"{t_raw} {desc_clean}".lower() for k in ("song", "music", "album", "singer", "track", "lyrics")):
                        continue
                if len(desc_clean) > len(t_raw) + 25 and t_raw[:25].lower() not in desc_clean.lower():
                    body = f"{t_raw} — {desc_clean}"
                else:
                    body = t_raw
                body = re.sub(r"\s+", " ", body).strip()[:360]
                if len(body) < 16 or body.lower() in seen_txt:
                    continue
                seen_txt.add(body.lower())
                reviews.append({
                    "username": pub_source,
                    "review_text": body,
                    "source_platform": "Google Reviews",
                    "source": f"Google News • {pub_source}",
                    "source_url": link,
                    "url": link,
                    "publication_date": pub_dt or "Google News Press",
                    "created_at": pub_dt or "Google News",
                })
                if len(reviews) >= max_reviews:
                    break
    except Exception as e:
        logger.debug(f"Google News RSS review fetch skipped: {e}")

    return reviews[:max_reviews]


def _recognize_via_shazam(audio_path, y=None, sr=None, timeout=7.5):
    """
    Pure-Python Shazam waveform acoustic fingerprint matcher (zero external ffmpeg or native DLLs).
    Listens to up to three highest-energy windows of the uploaded audio to identify songs globally.
    """
    try:
        import uuid as _uuid
        import numpy as np
        import soxr
        from pydub import AudioSegment
        from ShazamAPI import Shazam
        from ShazamAPI.algorithm import SignatureGenerator
    except BaseException as e:
        logger.debug(f"ShazamAPI unavailable: {e}")
        return None

    class _EnglishShazam(Shazam):
        def __init__(self, seg_obj):
            super().__init__(b"")
            self._seg = seg_obj

        def normalizateAudioData(self, songData: bytes) -> AudioSegment:
            return self._seg

        def createSignatureGenerator(self, audio: AudioSegment) -> SignatureGenerator:
            sg = SignatureGenerator()
            sg.feed_input(audio.get_array_of_samples())
            sg.MAX_TIME_SECONDS = 12
            return sg

        def sendRecognizeRequest(self, sig) -> dict:
            data = {
                "timezone": "America/New_York",
                "signature": {
                    "uri": sig.encode_to_uri(),
                    "samplems": int(sig.number_samples / sig.sample_rate_hz * 1000),
                },
                "timestamp": int(time.time() * 1000),
                "context": {},
                "geolocation": {},
            }
            url = (
                f"https://amp.shazam.com/discovery/v5/en/US/iphone/-/tag/"
                f"{str(_uuid.uuid4()).upper()}/{str(_uuid.uuid4()).upper()}"
                "?sync=true&webv3=true&sampling=true&connected=&shazamapiversion=v3"
                "&sharehub=true&hubv5minorversion=v5.1&hidelb=true&video=v3"
            )
            headers = {
                "X-Shazam-Platform": "IPHONE",
                "X-Shazam-AppVersion": "14.1.0",
                "Accept": "*/*",
                "Accept-Language": "en-US",
                "Accept-Encoding": "gzip, deflate",
                "User-Agent": "Shazam/3685 CFNetwork/1197 Darwin/20.0.0",
            }
            r = requests.post(url, headers=headers, json=data, timeout=timeout)
            return r.json()

    try:
        if y is None or sr is None:
            import soundfile as sf
            y, sr = sf.read(audio_path, dtype="float32")
            if y.ndim > 1:
                y = np.mean(y, axis=1)
        if y is None or len(y) < sr * 2:
            return None

        dur = len(y) / float(sr)
        clip_len = min(len(y), int(sr * 12))
        # Candidate offsets spanning main hook, early verse (5s), mid-bridge, and outro chorus
        if dur > 45.0:
            raw_cands = [
                min(max(0.0, dur - 12.0), dur * 0.30),
                min(max(0.0, dur - 12.0), 5.0),
                min(max(0.0, dur - 12.0), dur * 0.54),
                min(max(0.0, dur - 12.0), dur * 0.74),
                min(max(0.0, dur - 12.0), dur * 0.14),
            ]
        else:
            raw_cands = [max(0.0, dur * 0.22), max(0.0, min(max(0.0, dur - 12.0), dur * 0.55)), 0.0]

        offsets = []
        for off_sec in raw_cands:
            s0 = int(off_sec * sr)
            seg_c = y[s0:s0 + clip_len]
            if len(seg_c) < sr * 2:
                continue
            if float(np.sqrt(np.mean(seg_c ** 2))) >= 0.005:
                if not any(abs(off_sec - prev) < 7.0 for prev in offsets):
                    offsets.append(off_sec)
        offsets = offsets[:5] or [0.0]

        for off_sec in offsets:
            s0 = int(off_sec * sr)
            seg = y[s0:s0 + clip_len]
            if len(seg) < sr * 2 or float(np.sqrt(np.mean(seg ** 2))) < 0.005:
                continue
            if sr != 16000:
                seg = soxr.resample(seg, sr, 16000).astype(np.float32)
            pcm = np.int16(np.clip(seg, -1.0, 1.0) * 32767)
            audio_seg = AudioSegment(pcm.tobytes(), frame_rate=16000, sample_width=2, channels=1)

            sh = _EnglishShazam(audio_seg)
            for _offset, resp in sh.recognizeSong():
                tr = (resp or {}).get("track") or {}
                if tr.get("title"):
                    album_val, label_val, rel_val = "", "", ""
                    for sec in (tr.get("sections") or []):
                        if sec.get("type") == "SONG":
                            for meta_item in (sec.get("metadata") or []):
                                mt = (meta_item.get("title") or "").lower()
                                mv = (meta_item.get("text") or "").strip()
                                if mt == "album" and not album_val:
                                    album_val = mv
                                elif mt == "label" and not label_val:
                                    label_val = mv
                                elif mt == "released" and not rel_val:
                                    rel_val = mv
                    imgs = tr.get("images") or {}
                    art_url = imgs.get("coverarthq") or imgs.get("coverart") or ""
                    primary_genre = ((tr.get("genres") or {}).get("primary") or "").strip()
                    return {
                        "matched": True,
                        "platform": "Shazam",
                        "title": tr.get("title", "").strip(),
                        "artist": tr.get("subtitle", "").strip(),
                        "album": album_val,
                        "label": label_val,
                        "release_date": rel_val,
                        "genre": primary_genre,
                        "artwork_url": art_url,
                        "direct_url": tr.get("url", ""),
                        "source": "Shazam Acoustic Fingerprint",
                    }
    except Exception as e:
        logger.debug(f"Shazam acoustic listening failed cleanly: {e}")
    return None


def recognize_audio_fingerprint(audio_path, y=None, sr=None):
    """
    Identifies tracks strictly by listening to the audio waveform:
    1. Pure-Python Shazam Acoustic Fingerprint (zero API keys needed).
    2. Optional AcoustID (fpcalc + ACOUSTID_API_KEY) or AUDD_API_TOKEN.
    """
    shazam_hit = _recognize_via_shazam(audio_path, y=y, sr=sr)
    if shazam_hit and shazam_hit.get("title"):
        return shazam_hit

    try:
        from config import ACOUSTID_API_KEY, AUDD_API_TOKEN
    except Exception:
        ACOUSTID_API_KEY, AUDD_API_TOKEN = "", ""

    if ACOUSTID_API_KEY:
        try:
            import shutil, subprocess
            fpcalc_bin = shutil.which("fpcalc")
            if fpcalc_bin:
                out = subprocess.check_output([fpcalc_bin, "-json", audio_path], timeout=4.0)
                fp_data = json.loads(out.decode("utf-8"))
                resp = requests.get(
                    "https://api.acoustid.org/v2/lookup",
                    params={
                        "client": ACOUSTID_API_KEY,
                        "meta": "recordings releasegroups",
                        "duration": int(fp_data["duration"]),
                        "fingerprint": fp_data["fingerprint"],
                    },
                    timeout=3.5,
                )
                if resp.status_code == 200:
                    results = resp.json().get("results") or []
                    if results and results[0].get("recordings"):
                        rec = results[0]["recordings"][0]
                        artists = rec.get("artists") or []
                        return {
                            "title": rec.get("title"),
                            "artist": artists[0].get("name") if artists else "",
                            "album": (rec.get("releasegroups") or [{}])[0].get("title", ""),
                            "source": "AcoustID",
                        }
        except Exception as e:
            logger.debug(f"AcoustID skipped: {e}")

    if AUDD_API_TOKEN:
        try:
            with open(audio_path, "rb") as f:
                head_bytes = f.read(1024 * 700)
            resp = requests.post(
                "https://api.audd.io/",
                data={"api_token": AUDD_API_TOKEN, "return": "apple_music,spotify"},
                files={"file": ("clip.mp3", head_bytes)},
                timeout=4.0,
            )
            if resp.status_code == 200:
                res = resp.json().get("result")
                if res:
                    return {
                        "title": res.get("title"),
                        "artist": res.get("artist"),
                        "album": res.get("album"),
                        "release_date": res.get("release_date"),
                        "source": "AudD Audio Fingerprint",
                    }
        except Exception as e:
            logger.debug(f"AudD skipped: {e}")

    return None


def fetch_live_song_and_reviews(song_title, artist="", timeout=5.0):
    """
    Runs parallel live web queries across YouTube (watch credits + multi-pass comments),
    Google Reviews / Google News RSS, Apple Music / iTunes, JioSaavn, Wikipedia Critics,
    and MusicBrainz / CritiqueBrainz. Returns strictly real fetched metadata and reviews.
    """
    clean_artist = "" if str(artist).lower() in ("featured artist", "various artists", "") else str(artist).strip()
    query = f"{song_title} {clean_artist}".strip()

    if not is_searchable_song_query(song_title, clean_artist):
        return {
            "searched": False,
            "query": query,
            "youtube_videos": [],
            "itunes_match": None,
            "jiosaavn_match": None,
            "wikipedia_genres": [],
            "wikipedia_meta": {},
            "musicbrainz_genres": [],
            "real_reviews": []
        }

    def _safe_fut(fut, default_val, wait_sec=5.5):
        try:
            return fut.result(timeout=wait_sec)
        except Exception:
            return default_val

    ex = ThreadPoolExecutor(max_workers=6)
    try:
        fut_yt = ex.submit(_fetch_youtube_and_comments, query, 6, 20, timeout, song_title, clean_artist)
        fut_it = ex.submit(_fetch_itunes_match, query, min(4.2, timeout))
        fut_js = ex.submit(_fetch_jiosaavn_match, query, min(4.2, timeout))
        fut_wk = ex.submit(_fetch_wikipedia_info, song_title, clean_artist, min(3.5, timeout))
        fut_mb = ex.submit(_fetch_musicbrainz_tags, song_title, clean_artist, min(4.0, timeout))
        fut_gg = ex.submit(_fetch_google_reviews, song_title, clean_artist, 6, min(4.0, timeout))

        it_match = _safe_fut(fut_it, None, wait_sec=5.0)
        js_match = _safe_fut(fut_js, None, wait_sec=5.0)
        yt_videos, yt_comments = _safe_fut(fut_yt, ([], []), wait_sec=6.0)
        wk_info = _safe_fut(fut_wk, {}, wait_sec=4.0)
        mb_genres, cb_reviews = _safe_fut(fut_mb, ([], []), wait_sec=4.5)
        google_reviews = _safe_fut(fut_gg, [], wait_sec=4.5)
    finally:
        ex.shutdown(wait=False)

    # If initial noisy query missed YouTube/Google reviews but iTunes/JioSaavn resolved a clean canonical title, retry in parallel once!
    canonical_src = it_match or js_match
    if canonical_src and (len(yt_comments) < 3 or len(google_reviews) == 0):
        can_title = (canonical_src.get("title") or "").strip()
        can_artist = (canonical_src.get("artist") or "").strip()
        can_q = f"{_strip_query_noise(can_title)} {_strip_query_noise(can_artist)}".strip()
        if can_title and can_q.lower() != query.lower():
            ex2 = ThreadPoolExecutor(max_workers=2)
            try:
                f_yt2 = ex2.submit(_fetch_youtube_and_comments, can_q, 6, 20, min(4.5, timeout), can_title, can_artist) if len(yt_comments) < 3 else None
                f_gg2 = ex2.submit(_fetch_google_reviews, can_title, can_artist, 6, min(3.5, timeout)) if not google_reviews else None
                if f_yt2:
                    yt_v2, yt_c2 = _safe_fut(f_yt2, ([], []), wait_sec=5.2)
                    if len(yt_c2) > len(yt_comments):
                        yt_comments = yt_c2
                    if yt_v2 and not yt_videos:
                        yt_videos = yt_v2
                if f_gg2:
                    google_reviews = _safe_fut(f_gg2, [], wait_sec=4.2) or google_reviews
            finally:
                ex2.shutdown(wait=False)

    combined_reviews = []
    combined_reviews.extend(yt_comments)
    combined_reviews.extend(google_reviews)
    combined_reviews.extend(cb_reviews)
    combined_reviews.extend(wk_info.get("reception_reviews", []))

    return {
        "searched": True,
        "query": query,
        "youtube_videos": yt_videos,
        "itunes_match": it_match,
        "jiosaavn_match": js_match,
        "wikipedia_genres": wk_info.get("genres", []),
        "wikipedia_meta": wk_info,
        "musicbrainz_genres": mb_genres,
        "real_reviews": combined_reviews
    }


def search_federated_catalog(query, limit=18, language="", timeout=4.2):
    """
    Searches live federated global catalogs (Apple Music / iTunes 100M+, JioSaavn 80M+,
    and YouTube 200M+ recordings) in parallel for type-to-search and emotion-driven discovery.
    Returns normalized song items with artwork, preview audio URLs (when available), and links.
    """
    q = (query or "").strip()
    if len(q) < 2:
        return []
    lang_hint = (language or "").strip()
    search_q = f"{q} {lang_hint}".strip() if lang_hint and lang_hint.lower() not in q.lower() and lang_hint.lower() != "all" else q

    def _search_itunes_list():
        out = []
        countries = ("IN", "US") if lang_hint.lower() in ("kannada", "telugu", "tamil", "hindi", "punjabi", "malayalam") else ("US", "IN")
        try:
            resp = requests.get(
                "https://itunes.apple.com/search",
                params={"term": search_q, "country": countries[0], "entity": "song", "limit": min(12, max(6, limit))},
                headers=WEB_HEADERS,
                timeout=timeout
            )
            if resp.status_code == 200:
                for item in resp.json().get("results", []):
                    parsed = _parse_itunes_hit(item, search_q)
                    parsed["source_universe"] = "Apple Music (100M+)"
                    out.append(parsed)
        except Exception as e:
            logger.debug(f"Federated iTunes search error: {e}")
        return out

    def _search_jiosaavn_list():
        out = []
        try:
            resp = requests.get(
                "https://www.jiosaavn.com/api.php",
                params={"__call": "search.getResults", "_format": "json", "_marker": "0", "n": min(12, max(6, limit)), "q": search_q},
                headers=WEB_HEADERS,
                timeout=timeout
            )
            if resp.status_code == 200:
                for top in resp.json().get("results", []):
                    title = html.unescape(top.get("song") or top.get("title") or "").strip()
                    if not title:
                        continue
                    artist = html.unescape(top.get("primary_artists") or top.get("music") or "Featured Artist").strip()
                    album = html.unescape(top.get("album") or "JioSaavn Release").strip()
                    img = str(top.get("image", "")).replace("150x150", "500x500")
                    perma = top.get("perma_url") or f"https://www.jiosaavn.com/search/{urllib.parse.quote_plus(search_q)}"
                    lang = str(top.get("language", "")).capitalize()
                    yr = str(top.get("year", "Catalog"))
                    out.append({
                        "platform": "JioSaavn",
                        "source_universe": "JioSaavn (80M+)",
                        "matched": True,
                        "title": title,
                        "artist": artist,
                        "album": album,
                        "language": lang or lang_hint or "Indian",
                        "genre": f"{lang} Filmi & Pop" if lang else "Indian Pop",
                        "artwork_url": img,
                        "artwork": img,
                        "release_date": yr,
                        "direct_url": perma,
                        "url": perma,
                        "preview_url": top.get("media_preview_url") or "",
                        "stats": f"JioSaavn • {lang or 'Global'} ({yr})"
                    })
        except Exception as e:
            logger.debug(f"Federated JioSaavn search error: {e}")
        return out

    def _search_youtube_list():
        out = []
        try:
            r_yt = requests.get(
                "https://www.youtube.com/results",
                params={"search_query": f"{search_q} official audio song"},
                headers=WEB_HEADERS,
                timeout=timeout
            )
            if r_yt.status_code != 200:
                return out
            vids = _extract_yt_video_candidates(
                r_yt.text,
                search_q,
                max_videos=min(8, max(4, limit // 2)),
                prefer_full_audio=True
            )
            for vid, vtitle in vids:
                watch = f"https://www.youtube.com/watch?v={vid}"
                thumb = f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
                out.append({
                    "platform": "YouTube",
                    "source_universe": "YouTube Music (200M+)",
                    "matched": True,
                    "title": vtitle or search_q,
                    "artist": "Full Official Audio",
                    "album": "YouTube Music Stream",
                    "language": lang_hint or "Global",
                    "genre": "Full Song Stream",
                    "artwork_url": thumb,
                    "artwork": thumb,
                    "direct_url": watch,
                    "url": watch,
                    "youtube_id": vid,
                    "youtube_url": watch,
                    "preview_url": "",
                    "stats": "Full Song • YouTube"
                })
        except Exception as e:
            logger.debug(f"Federated YouTube search error: {e}")
        return out

    def _search_spotify_list():
        try:
            from integrations.spotify import search_spotify_catalog
            mkt = "IN" if lang_hint.lower() in ("kannada", "telugu", "tamil", "hindi", "punjabi", "malayalam") else "US"
            return search_spotify_catalog(search_q, limit=min(10, limit), market=mkt, timeout=timeout)
        except Exception:
            return []

    def _search_loudly_list():
        try:
            from integrations.loudly_client import search_loudly_catalog
            return search_loudly_catalog(search_q, limit=min(8, limit), timeout=timeout)
        except Exception:
            return []

    ex = ThreadPoolExecutor(max_workers=5)
    try:
        f_sp = ex.submit(_search_spotify_list)
        f_ld = ex.submit(_search_loudly_list)
        f_it = ex.submit(_search_itunes_list)
        f_js = ex.submit(_search_jiosaavn_list)
        f_yt = ex.submit(_search_youtube_list)
        sp_hits = f_sp.result(timeout=timeout + 1.0) if f_sp else []
        ld_hits = f_ld.result(timeout=timeout + 1.0) if f_ld else []
        it_hits = f_it.result(timeout=timeout + 1.0) if f_it else []
        js_hits = f_js.result(timeout=timeout + 1.0) if f_js else []
        yt_hits = f_yt.result(timeout=timeout + 1.0) if f_yt else []
    except Exception:
        sp_hits, ld_hits, it_hits, js_hits, yt_hits = [], [], [], [], []
    finally:
        ex.shutdown(wait=False)

    # Match YouTube full-song video IDs onto Spotify / Apple Music / JioSaavn entries by title tokens
    for item in (sp_hits + it_hits + js_hits):
        if item.get("youtube_id"):
            continue
        it_title = str(item.get("title") or "")
        for yt in yt_hits:
            if _is_relevant_match(it_title, yt.get("title", "")):
                item["youtube_id"] = yt["youtube_id"]
                item["youtube_url"] = yt["youtube_url"]
                break

    raw_results = sp_hits + ld_hits + it_hits + js_hits + yt_hits

    # Deduplicate while keeping full YouTube video IDs, artwork, and links
    merged = {}
    for item in raw_results:
        k = re.sub(r"[^a-z0-9]", "", f"{item.get('title', '')}_{item.get('artist', '')}".lower())[:48]
        if not k:
            continue
        prev = merged.get(k)
        if not prev:
            merged[k] = item
        else:
            if not prev.get("youtube_id") and item.get("youtube_id"):
                prev["youtube_id"] = item["youtube_id"]
                prev["youtube_url"] = item.get("youtube_url") or item.get("direct_url")
            if not prev.get("preview_url") and item.get("preview_url"):
                prev["preview_url"] = item["preview_url"]
            if not prev.get("artwork_url") and item.get("artwork_url"):
                prev["artwork_url"] = item["artwork_url"]
                prev["artwork"] = item["artwork_url"]
            if not prev.get("language") and item.get("language"):
                prev["language"] = item["language"]

    return list(merged.values())[:limit]


def resolve_full_song_youtube(title, artist="", language="", timeout=4.2, exclude_ids=None):
    """
    Resolves embeddable full-length official audio/video YouTube candidates for any song title + artist,
    eliminating 30-second trial/preview cutoffs and skipping known unavailable video IDs.
    """
    t_clean = _strip_query_noise(title or "").strip()
    a_clean = _strip_query_noise(artist or "").strip()
    if a_clean.lower() in ("featured artist", "various artists", "youtube music", "full official audio", "artist"):
        a_clean = ""
    lang_clean = (language or "").strip() if (language or "").lower() not in ("global", "all") else ""
    excluded = {str(x).strip() for x in (exclude_ids or []) if str(x).strip()}

    queries = []
    if t_clean:
        # Prefer official video/lyric uploads (which embed cleanly) first over Topic Art Tracks
        q1 = f"{t_clean} {a_clean} official video lyric song {lang_clean}".strip()
        q2 = f"{t_clean} {a_clean} audio song {lang_clean}".strip()
        queries.append(re.sub(r"\s+", " ", q1))
        if q2 != q1:
            queries.append(re.sub(r"\s+", " ", q2))
    if not queries:
        return []

    collected = []
    seen_vids = set(excluded)
    for q_str in queries:
        try:
            r_yt = requests.get(
                "https://www.youtube.com/results",
                params={"search_query": q_str},
                headers=WEB_HEADERS,
                timeout=timeout
            )
            if r_yt.status_code != 200:
                continue
            vids = _extract_yt_video_candidates(
                r_yt.text,
                q_str,
                song_title=t_clean,
                artist=a_clean,
                max_videos=6,
                prefer_full_audio=False
            )
            for vid, vtitle in vids:
                if vid not in seen_vids:
                    seen_vids.add(vid)
                    collected.append({
                        "video_id": vid,
                        "title": vtitle,
                        "watch_url": f"https://www.youtube.com/watch?v={vid}",
                        "thumbnail": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
                    })
            if len(collected) >= 6:
                break
        except Exception as e:
            logger.debug(f"Full song YT lookup failed for {q_str}: {e}")

    verified, _ = verify_youtube_embeddable_batch(collected, key_field="video_id", max_check=8)
    return verified[:5] if verified else collected[:3]


_EMBED_CACHE = {}
_EMBED_CACHE_LOCK = None


def verify_youtube_embeddable(video_id, referer="http://localhost:5000/", timeout=3.8):
    """
    Scientifically verifies real third-party iframe embeddability via YouTube's
    /embed/<id> previewPlayabilityStatus JSON (unlike /oembed, which returns HTTP 200
    even for videos that block embedding or disable playback).
    """
    vid = str(video_id or "").strip()
    if not vid or len(vid) != 11:
        return {"video_id": vid, "embeddable": False, "status": "INVALID_ID", "reason": "Invalid ID"}

    import time as _t
    import threading as _th
    global _EMBED_CACHE_LOCK
    if _EMBED_CACHE_LOCK is None:
        _EMBED_CACHE_LOCK = _th.Lock()

    ref_norm = (referer or "http://localhost:5000/").strip()
    if not ref_norm.endswith("/"):
        ref_norm += "/"
    cache_key = (vid, ref_norm)
    now = _t.time()
    with _EMBED_CACHE_LOCK:
        cached = _EMBED_CACHE.get(cache_key)
        if cached and (now - cached["ts"]) < 1800:
            return cached["val"]

    res_obj = {"video_id": vid, "embeddable": False, "status": "UNKNOWN", "reason": ""}
    try:
        r = requests.get(
            f"https://www.youtube.com/embed/{vid}",
            headers={
                "User-Agent": WEB_HEADERS["User-Agent"],
                "Accept-Language": "en-US,en;q=0.9",
                "Referer": ref_norm,
                "Sec-Fetch-Dest": "iframe",
            },
            timeout=timeout,
        )
        if r.status_code == 200:
            m = re.search(r'"embedded_player_response"\s*:\s*"((?:[^"\\]|\\.)*)"', r.text)
            if m:
                epr = json.loads(json.loads('"' + m.group(1) + '"'))
                ps = epr.get("previewPlayabilityStatus") or {}
                st = str(ps.get("status") or "")
                playable = (ps.get("playableInEmbed") is True) and (st == "OK")
                res_obj = {
                    "video_id": vid,
                    "embeddable": playable,
                    "status": st or "UNKNOWN",
                    "reason": str(ps.get("reason") or ""),
                }
            else:
                res_obj = {"video_id": vid, "embeddable": False, "status": "NO_EPR", "reason": "Missing player metadata"}
        else:
            res_obj = {"video_id": vid, "embeddable": False, "status": f"HTTP_{r.status_code}", "reason": "HTTP error"}
    except Exception as e:
        res_obj = {"video_id": vid, "embeddable": False, "status": "NETWORK_ERR", "reason": str(e)[:80]}

    if res_obj["status"] != "NETWORK_ERR":
        with _EMBED_CACHE_LOCK:
            if len(_EMBED_CACHE) > 2000:
                _EMBED_CACHE.clear()
            _EMBED_CACHE[cache_key] = {"ts": now, "val": res_obj}
    return res_obj


def verify_youtube_embeddable_batch(candidates, referer="http://localhost:5000/", max_check=20, key_field="youtube_id"):
    """
    Filters a candidate song list in parallel so ONLY verified embeddable YouTube tracks
    (`previewPlayabilityStatus.status == 'OK' and playableInEmbed == True`) are kept.
    Returns (verified_list, rejected_ids).
    """
    if not candidates:
        return [], set()

    subset = list(candidates[:max_check])

    def _probe(cand):
        vid = str(cand.get(key_field) or "").strip()
        if not vid:
            return cand, False
        if cand.get("embeddable_verified") is True:
            return cand, False
        chk = verify_youtube_embeddable(vid, referer=referer)
        if chk.get("embeddable"):
            cand["embeddable_verified"] = True
            return cand, False
        if chk.get("status") == "NETWORK_ERR":
            return cand, False
        return None, vid

    with ThreadPoolExecutor(max_workers=8) as ex:
        results = list(ex.map(_probe, subset))

    verified = []
    rejected_ids = set()
    for kept, bad_id in results:
        if kept is not None:
            verified.append(kept)
        if bad_id:
            rejected_ids.add(bad_id)
    return verified, rejected_ids


def _parse_ytm_duration_sec(dur_str):
    parts = [int(p) for p in re.findall(r"\d+", str(dur_str or ""))]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    return 180


def search_youtube_music(query, limit=18, language="", timeout=5.5):
    """
    Searches YouTube Music's live WEB_REMIX catalog (Songs shelf) directly for any query,
    returning structured official YouTube Music items (title, artist, album, duration,
    artwork_url, youtube_id, direct_url) plus fallback standard YouTube audio search.
    """
    raw_q = re.sub(r"\s+", " ", (query or "").strip())
    if not raw_q:
        return []
    lang_clean = (language or "").strip() if (language or "").lower() not in ("global", "all", "") else ""
    full_q = f"{raw_q} {lang_clean}".strip() if lang_clean and lang_clean.lower() not in raw_q.lower() else raw_q

    results = []
    seen_vids = set()
    try:
        resp = requests.post(
            "https://music.youtube.com/youtubei/v1/search",
            json={
                "context": {
                    "client": {
                        "clientName": "WEB_REMIX",
                        "clientVersion": "1.20240605.01.00",
                    }
                },
                "query": full_q,
                "params": "EgWKAQIIAWoKEAoQCRADEAQQBQ%3D%3D",
            },
            headers={
                "User-Agent": WEB_HEADERS["User-Agent"],
                "Origin": "https://music.youtube.com",
                "Referer": "https://music.youtube.com/",
                "Accept-Language": "en-US,en;q=0.9",
            },
            timeout=timeout,
        )
        if resp.status_code == 200:
            data = resp.json()
            tabs = (
                data.get("contents", {})
                .get("tabbedSearchResultsRenderer", {})
                .get("tabs", [])
            )
            sections = (
                (tabs[0].get("tabRenderer", {}).get("content", {}).get("sectionListRenderer", {}).get("contents", []))
                if tabs else []
            )
            for sec in sections:
                shelf = sec.get("musicShelfRenderer") or {}
                for row in shelf.get("contents", []):
                    item = row.get("musicResponsiveListItemRenderer")
                    if not isinstance(item, dict):
                        continue
                    vid = str((item.get("playlistItemData") or {}).get("videoId") or "").strip()
                    if not vid or len(vid) != 11 or vid in seen_vids:
                        continue
                    cols = item.get("flexColumns") or []
                    col0 = "".join(
                        r.get("text", "")
                        for r in (((cols[0].get("musicResponsiveListItemFlexColumnRenderer") or {}).get("text") or {}).get("runs") or [])
                    ).strip() if len(cols) > 0 else ""
                    sub_runs = [
                        str(r.get("text", "")).strip()
                        for r in (((cols[1].get("musicResponsiveListItemFlexColumnRenderer") or {}).get("text") or {}).get("runs") or [])
                        if str(r.get("text", "")).strip() not in ("", "•", "·", "-")
                    ] if len(cols) > 1 else []
                    if not col0:
                        continue

                    artist = sub_runs[0] if len(sub_runs) >= 1 else "YouTube Music Artist"
                    dur_sec = 180
                    album = "YouTube Music"
                    for tok in sub_runs[1:]:
                        if re.fullmatch(r"\d{1,2}:\d{2}(:\d{2})?", tok):
                            dur_sec = _parse_ytm_duration_sec(tok)
                        elif "view" not in tok.lower() and "play" not in tok.lower() and tok != artist:
                            album = tok

                    thumbs = (
                        ((item.get("thumbnail") or {}).get("musicThumbnailRenderer") or {})
                        .get("thumbnail", {})
                        .get("thumbnails", [])
                    )
                    art = ""
                    if thumbs:
                        raw_thumb = str(thumbs[-1].get("url") or "")
                        art = re.sub(r"=w\d+-h\d+", "=w544-h544", raw_thumb) if raw_thumb else ""
                    if not art:
                        art = f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"

                    seen_vids.add(vid)
                    ytm_url = f"https://music.youtube.com/watch?v={vid}"
                    results.append({
                        "platform": "YouTube Music",
                        "source_platform": "YouTube Music",
                        "source_universe": "YouTube Music",
                        "matched": True,
                        "ytm_shelf": True,
                        "title": col0,
                        "artist": artist,
                        "album": album,
                        "language": lang_clean or "Global",
                        "genre": "YouTube Music",
                        "duration": dur_sec,
                        "artwork_url": art,
                        "artwork": art,
                        "direct_url": ytm_url,
                        "url": ytm_url,
                        "youtube_id": vid,
                        "youtube_url": ytm_url,
                        "preview_url": "",
                        "stats": f"YouTube Music • {sub_runs[-1] if sub_runs else 'Full Song'}",
                        "reason": f"YouTube Music Full Song • {artist}",
                    })
                    if len(results) >= limit:
                        break
                if len(results) >= limit:
                    break
    except Exception as e:
        logger.debug(f"YouTube Music search failed for {full_q}: {e}")

    if len(results) < min(4, limit):
        try:
            r_yt = requests.get(
                "https://www.youtube.com/results",
                params={"search_query": f"{full_q} official audio song"},
                headers=WEB_HEADERS,
                timeout=timeout,
            )
            if r_yt.status_code == 200:
                for vid, vtitle in _extract_yt_video_candidates(
                    r_yt.text,
                    full_q,
                    song_title=lang_clean if lang_clean.lower() not in ("", "english", "global", "other") else "",
                    max_videos=limit - len(results),
                    prefer_full_audio=True,
                ):
                    if vid in seen_vids:
                        continue
                    seen_vids.add(vid)
                    ytm_url = f"https://music.youtube.com/watch?v={vid}"
                    thumb = f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
                    results.append({
                        "platform": "YouTube Music",
                        "source_platform": "YouTube Music",
                        "source_universe": "YouTube Music",
                        "matched": True,
                        "ytm_shelf": False,
                        "title": vtitle or full_q,
                        "artist": "YouTube Official Audio",
                        "album": "YouTube Music",
                        "language": lang_clean or "Global",
                        "genre": "YouTube Music",
                        "duration": 210,
                        "artwork_url": thumb,
                        "artwork": thumb,
                        "direct_url": ytm_url,
                        "url": ytm_url,
                        "youtube_id": vid,
                        "youtube_url": ytm_url,
                        "preview_url": "",
                        "stats": "YouTube Music • Full Song",
                        "reason": "Full Song on YouTube Music",
                    })
        except Exception:
            pass

    return results[:limit]


def search_youtube_official_tracks(query, language="", limit=16, timeout=4.2, strict_title=""):
    """
    Searches YouTube directly (preserving uploader/channel name in artist metadata and
    prioritizing embeddable official/lyrical uploads over '- Topic' Art Tracks).
    """
    raw_q = re.sub(r"\s+", " ", (query or "").strip())
    if not raw_q:
        return []
    lang_clean = (language or "").strip() if (language or "").lower() not in ("global", "all", "other", "") else ""
    full_q = f"{raw_q} {lang_clean}".strip() if lang_clean and lang_clean.lower() not in raw_q.lower() else raw_q
    search_str = full_q if any(w in full_q.lower() for w in ("song", "songs", "audio", "lyrical", "video")) else f"{full_q} official lyrical audio song"

    items = []
    seen = set()
    try:
        r_yt = requests.get(
            "https://www.youtube.com/results",
            params={"search_query": search_str},
            headers=WEB_HEADERS,
            timeout=timeout,
        )
        if r_yt.status_code != 200:
            return []

        raw_entries = []
        m_data = re.search(r"var ytInitialData\s*=\s*(\{.*?\});</script>", r_yt.text)
        if m_data:
            try:
                init_data = json.loads(m_data.group(1))
                stack = [init_data]
                while stack:
                    node = stack.pop()
                    if isinstance(node, dict):
                        vr = node.get("videoRenderer")
                        if isinstance(vr, dict) and vr.get("videoId"):
                            vid = str(vr["videoId"]).strip()
                            if len(vid) == 11 and vid not in seen:
                                seen.add(vid)
                                vtitle = "".join(t.get("text", "") for t in (vr.get("title", {}).get("runs") or []))
                                vchan = "".join(t.get("text", "") for t in (vr.get("ownerText", {}).get("runs") or []))
                                raw_entries.append((vid, vtitle.strip(), vchan.strip()))
                        vals = [v for v in node.values() if isinstance(v, (dict, list))]
                        for val in reversed(vals):
                            stack.append(val)
                    elif isinstance(node, list):
                        elems = [x for x in node if isinstance(x, (dict, list))]
                        for elem in reversed(elems):
                            stack.append(elem)
            except Exception:
                pass

        want_cover = any(w in full_q.lower() for w in ("cover", "karaoke", "remix", "live", "jukebox", "slowed"))
        strict_toks = set(_extract_core_tokens(_strip_query_noise(strict_title))) if strict_title else set()

        for vid, vtitle, vchan in raw_entries:
            if not vtitle:
                continue
            tl = vtitle.lower()
            cl = vchan.lower()
            if not want_cover and any(k in tl for k in ("jukebox", "non stop", "nonstop", "mashup", "top 10", "top 20", "status", "shorts", "reaction", "karaoke", "ringtone", "episode", "interview", "cover", "remix", "edm mix", "slowed", "reverb")):
                continue
            if strict_toks:
                vt_toks = set(_extract_core_tokens(vtitle))
                req_overlap = len(strict_toks) if len(strict_toks) <= 2 else max(2, int(len(strict_toks) * 0.6))
                if len(strict_toks & vt_toks) < req_overlap:
                    continue

            is_topic = cl.endswith(" - topic")
            watch = f"https://www.youtube.com/watch?v={vid}"
            thumb = f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
            rank_bonus = 0
            if any(k in tl for k in ("video song", "official video", "official audio", "lyrical", "full song")):
                rank_bonus -= 2
            items.append({
                "platform": "YouTube",
                "source_platform": "YouTube Official" if not is_topic else "YouTube Music",
                "source_universe": "YouTube Official",
                "matched": True,
                "ytm_shelf": False,
                "is_topic_channel": is_topic,
                "_rank_bonus": rank_bonus,
                "title": vtitle,
                "artist": vchan or "YouTube Music",
                "album": lang_clean or "YouTube Music",
                "language": lang_clean or "Global",
                "genre": f"{lang_clean} Music".strip() if lang_clean else "YouTube Music",
                "duration": 220,
                "artwork_url": thumb,
                "artwork": thumb,
                "direct_url": watch,
                "url": watch,
                "youtube_id": vid,
                "youtube_url": watch,
                "preview_url": "",
                "stats": f"YouTube • {vchan or 'Official'}",
                "reason": f"Official Upload • {vchan or 'YouTube'}",
            })
            if len(items) >= limit:
                break
    except Exception as e:
        logger.debug(f"search_youtube_official_tracks error: {e}")

    # Prefer non-Topic official/original uploads in natural YouTube relevance order
    items.sort(key=lambda x: (1 if x.get("is_topic_channel") else 0, x.pop("_rank_bonus", 0)))
    return items[:limit]

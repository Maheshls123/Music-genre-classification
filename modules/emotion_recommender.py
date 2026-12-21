"""
Emotion AI Recommender & Unified Playable Song Catalog Engine.
Combines all playable music sources with zero playback dead-ends:
1. Local GTZAN Reference Archive (999 tracks under /dataset-audio/)
2. Internet Archive Creative Commons & Public Domain World Music MP3s
3. Analyzed Studio Uploads (/uploads/ verified on disk)
4. Loudly Music API (GET /api/songs catalog + POST /api/ai/prompt/songs direct MP3 compositions)
"""

import os
import re
import sqlite3
from datetime import datetime

from integrations.loudly_client import (
    generate_loudly_track,
    get_loudly_api_key,
    search_loudly_catalog,
)

DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "database", "emotion_catalog.db"))

EMOTION_PROFILES = {
    "stressed_calm": {
        "label": "Calm & Stress Relief",
        "mood_axis": "Calm",
        "target_bpm": "64–96 BPM",
        "keywords": ["stress", "stressed", "anxiety", "anxious", "overwhelmed", "panic", "tired", "exhausted", "sleep", "insomnia", "relax", "calm", "peace", "peaceful", "soothe", "breathe", "headache", "tension", "meditate", "heal"],
        "search_terms": ["ambient chill peaceful piano", "calm acoustic relaxation"],
        "reply_template": "Detected **Calm & Stress Relief** (**{bpm}**). Matched Loudly tracks tuned for warmth and relaxation{lang_note}."
    },
    "sad_heartbreak": {
        "label": "Heartbreak & Emotional Healing",
        "mood_axis": "Sad",
        "target_bpm": "62–92 BPM",
        "keywords": ["sad", "heartbroken", "heartbreak", "breakup", "broke up", "lonely", "alone", "cry", "crying", "tears", "hurt", "miss you", "missing", "depressed", "down", "low", "grief", "pain", "sorrow", "empty"],
        "search_terms": ["emotional melancholic ballad piano", "sad acoustic strings"],
        "reply_template": "Detected **Heartbreak & Healing** (**{bpm}**). Matched expressive Loudly arrangements for this mood{lang_note}."
    },
    "happy_party": {
        "label": "Happy, Party & Celebration",
        "mood_axis": "Happy",
        "target_bpm": "115–145 BPM",
        "keywords": ["happy", "joy", "joyful", "party", "celebrate", "celebration", "dance", "dancing", "excited", "fun", "good mood", "awesome", "amazing", "great day", "weekend", "club", "dj", "festive", "upbeat"],
        "search_terms": ["upbeat dance pop party groove", "happy electronic celebration"],
        "reply_template": "Detected **Happy & Party** (**{bpm}**). Loaded bright, upbeat Loudly tracks{lang_note}."
    },
    "romantic_love": {
        "label": "Romantic & Love",
        "mood_axis": "Romantic",
        "target_bpm": "76–112 BPM",
        "keywords": ["love", "romantic", "romance", "crush", "date", "girlfriend", "boyfriend", "wife", "husband", "sweet", "affection", "kiss", "soulmate", "heart", "duet", "falling in love", "cute"],
        "search_terms": ["romantic r&b acoustic warm", "soft love melody"],
        "reply_template": "Detected **Romantic & Love** (**{bpm}**). Loaded warm melodic Loudly tracks{lang_note}."
    },
    "hype_workout": {
        "label": "Gym, Power & High Motivation",
        "mood_axis": "Energetic",
        "target_bpm": "126–168 BPM",
        "keywords": ["gym", "workout", "run", "running", "cardio", "lift", "lifting", "beast", "hype", "pump", "pumped", "power", "motivation", "motivated", "energetic", "energy", "fast", "adrenaline", "mass", "swag", "boss"],
        "search_terms": ["high energy trap rock workout bass", "intense gym motivation"],
        "reply_template": "Detected **Gym & High Motivation** (**{bpm}**). Loaded high-impact Loudly tracks{lang_note}."
    },
    "focus_study": {
        "label": "Deep Focus, Study & Work",
        "mood_axis": "Calm",
        "target_bpm": "70–102 BPM",
        "keywords": ["focus", "study", "studying", "code", "coding", "programming", "work", "exam", "exams", "reading", "book", "concentrate", "concentration", "productive", "instrumental", "ambient", "lofi"],
        "search_terms": ["lofi chill focus beats", "deep concentration instrumental"],
        "reply_template": "Detected **Deep Focus & Study** (**{bpm}**). Loaded steady, low-distraction Loudly tracks{lang_note}."
    },
    "chill_drive": {
        "label": "Late Night Drive & Chill Vibe",
        "mood_axis": "Chill",
        "target_bpm": "88–118 BPM",
        "keywords": ["drive", "driving", "night", "late night", "road trip", "highway", "breeze", "sunset", "chill", "chilling", "aesthetic", "car", "vibe", "weekend ride", "rainy"],
        "search_terms": ["synthwave chill night drive", "atmospheric lofi groove"],
        "reply_template": "Detected **Night Drive & Chill** (**{bpm}**). Loaded smooth atmospheric Loudly grooves{lang_note}."
    },
    "angry_release": {
        "label": "Intense Catharsis & Rage Release",
        "mood_axis": "Dark",
        "target_bpm": "125–175 BPM",
        "keywords": ["angry", "mad", "furious", "frustrated", "rage", "annoyed", "pissed", "hate", "fuming", "intense", "heavy", "metal", "aggressive"],
        "search_terms": ["heavy rock industrial aggressive", "intense distorted bass"],
        "reply_template": "Detected **Intense Release** (**{bpm}**). Loaded high-intensity Loudly tracks{lang_note}."
    },
    "nostalgic_memories": {
        "label": "Nostalgic & Timeless Throwbacks",
        "mood_axis": "Romantic",
        "target_bpm": "80–116 BPM",
        "keywords": ["nostalgic", "nostalgia", "old", "retro", "memories", "memory", "childhood", "90s", "80s", "2000s", "classic", "throwback", "vintage", "evergreen", "school", "college"],
        "search_terms": ["retro 90s classic synth ballad", "warm vintage acoustic"],
        "reply_template": "Detected **Nostalgic Throwbacks** (**{bpm}**). Loaded timeless retro Loudly styles{lang_note}."
    },
    "devotional_peace": {
        "label": "Spiritual, Devotional & Inner Peace",
        "mood_axis": "Calm",
        "target_bpm": "64–100 BPM",
        "keywords": ["devotional", "spiritual", "god", "temple", "prayer", "morning", "blessed", "grateful", "bhajan", "krishna", "shiva", "hanuman", "divine", "soul"],
        "search_terms": ["serene meditative flute ambient", "calm spiritual pads"],
        "reply_template": "Detected **Spiritual & Inner Peace** (**{bpm}**). Loaded serene Loudly tracks{lang_note}."
    },
}


class EmotionRecommenderEngine:
    _instance = None

    def __init__(self):
        self._init_db()

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _conn(self):
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        conn = self._conn()
        with conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS global_catalog_cache (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    artist TEXT NOT NULL,
                    album TEXT DEFAULT '',
                    language TEXT DEFAULT 'Global',
                    genre TEXT DEFAULT '',
                    emotion_key TEXT DEFAULT 'chill_drive',
                    bpm REAL DEFAULT 110.0,
                    mood_reason TEXT DEFAULT '',
                    artwork_url TEXT DEFAULT '',
                    direct_url TEXT DEFAULT '',
                    preview_url TEXT DEFAULT '',
                    youtube_id TEXT DEFAULT '',
                    source_platform TEXT DEFAULT 'Loudly API',
                    search_blob TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(title, artist)
                )
            """)
            # Index genuine playable studio files from local analyzed history when available
            self._sync_analyzed_history(conn)
        conn.close()

    def _sync_analyzed_history(self, conn):
        intel_db = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "database", "music_intelligence.db"))
        root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        if not os.path.exists(intel_db):
            return
        try:
            ic = sqlite3.connect(intel_db)
            ic.row_factory = sqlite3.Row
            rows = ic.execute(
                "SELECT song_title, artist, album, genre, bpm, file_url FROM analyses "
                "WHERE file_url IS NOT NULL AND file_url != '' ORDER BY rowid DESC LIMIT 60"
            ).fetchall()
            ic.close()
            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            for r in rows:
                title = (r["song_title"] or "").strip()
                furl = (r["file_url"] or "").strip()
                if not title or len(title) < 3 or not furl.startswith("/uploads/"):
                    continue
                disk_path = os.path.join(root_dir, furl.lstrip("/").replace("/", os.sep))
                if not os.path.exists(disk_path):
                    continue
                artist = (r["artist"] or "").strip() or "AcousticAI Studio"
                genre = (r["genre"] or "Studio Recording").strip()
                blob = f"{title} {artist} {genre} studio upload local audio".lower()
                conn.execute("""
                    INSERT INTO global_catalog_cache
                    (title, artist, album, language, genre, emotion_key, bpm, mood_reason,
                     artwork_url, direct_url, preview_url, youtube_id, source_platform, search_blob, updated_at)
                    VALUES (?, ?, ?, 'Global', ?, 'chill_drive', ?, 'Analyzed Studio Upload', '', ?, ?, '', 'Studio Upload', ?, ?)
                    ON CONFLICT(title, artist) DO UPDATE SET preview_url=excluded.preview_url
                """, (title, artist, (r["album"] or "Studio Library").strip(), genre, float(r["bpm"] or 110.0), furl, furl, blob, now))
        except Exception:
            pass

    def _cache_federated_items(self, items, emotion_key="chill_drive"):
        if not items:
            return
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = self._conn()
        with conn:
            for it in items:
                src_plat = str(it.get("source_universe") or it.get("source_platform") or it.get("platform") or "YouTube Music")
                t = (it.get("title") or "").strip()
                a = (it.get("artist") or "Featured Artist").strip()
                yt_id = str(it.get("youtube_id") or "").strip()
                mp3 = it.get("local_audio_url") or it.get("audio_url") or it.get("preview_url") or ""
                d_url = it.get("direct_url") or it.get("youtube_url") or mp3 or (f"https://music.youtube.com/watch?v={yt_id}" if yt_id else "")
                if not t or (not mp3 and not yt_id and not d_url):
                    continue
                blob = f"{t} {a} {it.get('album', '')} {it.get('language', '')} {it.get('genre', '')} {it.get('reason', '')} {src_plat}".lower()
                conn.execute("""
                    INSERT INTO global_catalog_cache
                    (title, artist, album, language, genre, emotion_key, bpm, mood_reason, artwork_url, direct_url, preview_url, youtube_id, source_platform, search_blob, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(title, artist) DO UPDATE SET
                        artwork_url = CASE WHEN excluded.artwork_url != '' THEN excluded.artwork_url ELSE global_catalog_cache.artwork_url END,
                        preview_url = CASE WHEN excluded.preview_url != '' THEN excluded.preview_url ELSE global_catalog_cache.preview_url END,
                        direct_url = CASE WHEN excluded.direct_url != '' THEN excluded.direct_url ELSE global_catalog_cache.direct_url END,
                        youtube_id = CASE WHEN excluded.youtube_id != '' THEN excluded.youtube_id ELSE global_catalog_cache.youtube_id END,
                        source_platform = excluded.source_platform,
                        search_blob = excluded.search_blob,
                        updated_at = excluded.updated_at
                """, (
                    t,
                    a,
                    it.get("album", "YouTube Music"),
                    it.get("language", "Global"),
                    it.get("genre", "YouTube Music"),
                    emotion_key,
                    float(it.get("bpm") or 110.0),
                    it.get("stats") or it.get("reason") or "Full Song Stream",
                    it.get("artwork_url", ""),
                    d_url,
                    mp3,
                    yt_id,
                    src_plat or "YouTube Music",
                    blob,
                    now,
                ))
        conn.close()

    def detect_emotion_and_intent(self, user_message, explicit_lang=""):
        text = (user_message or "").strip().lower()
        scores = {}
        for ekey, prof in EMOTION_PROFILES.items():
            sc = sum(2 if " " in kw else 1 for kw in prof["keywords"] if re.search(rf"\b{re.escape(kw)}\b", text))
            if sc > 0:
                scores[ekey] = sc

        if not scores:
            if any(w in text for w in ("feel", "mood", "vibe", "recommend", "suggest", "song", "music")):
                best_key = "chill_drive"
            else:
                best_key = "happy_party" if any(w in text for w in ("good", "nice", "yes", "wow", "cool")) else "stressed_calm"
        else:
            best_key = max(scores, key=scores.get)

        detected_lang = explicit_lang.strip() if explicit_lang and explicit_lang.lower() != "all" else ""
        if not detected_lang:
            for l_name in ("Kannada", "Telugu", "Tamil", "Hindi", "Punjabi", "Malayalam", "English"):
                if re.search(rf"\b{l_name.lower()}\b", text):
                    detected_lang = l_name
                    break

        return best_key, detected_lang

    def _query_loudly_db(self, query="", emotion_key="", language="", limit=48):
        conn = self._conn()
        sql = "SELECT * FROM global_catalog_cache WHERE (preview_url != '' OR direct_url != '' OR youtube_id != '')"
        params = []
        if emotion_key and not query:
            sql += " AND emotion_key = ?"
            params.append(emotion_key)
        if language and language.lower() not in ("all", "global"):
            sql += " AND LOWER(language) LIKE ?"
            params.append(f"%{language.lower()}%")
        if query:
            for tok in [w for w in re.findall(r"[a-z0-9]+", query.lower()) if len(w) >= 2 and w not in ("song", "songs", "music", "play", "audio", "official")][:5]:
                sql += " AND search_blob LIKE ?"
                params.append(f"%{tok}%")
        sql += (
            " ORDER BY CASE "
            "WHEN LOWER(source_platform) LIKE '%youtube%' THEN 0 "
            "WHEN LOWER(source_platform) LIKE '%loudly%' THEN 1 "
            "WHEN LOWER(source_platform) LIKE '%internet archive%' THEN 2 "
            "WHEN LOWER(source_platform) LIKE '%studio%' THEN 3 "
            "ELSE 4 END, id DESC LIMIT ?"
        )
        params.append(limit)
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
        if not rows and emotion_key and not query and not language:
            fallback_sql = (
                "SELECT * FROM global_catalog_cache WHERE (preview_url != '' OR direct_url != '' OR youtube_id != '') "
                "ORDER BY CASE WHEN LOWER(source_platform) LIKE '%youtube%' THEN 0 "
                "WHEN LOWER(source_platform) LIKE '%loudly%' THEN 1 "
                "WHEN LOWER(source_platform) LIKE '%internet archive%' THEN 2 "
                "WHEN LOWER(source_platform) LIKE '%studio%' THEN 3 ELSE 4 END, id DESC LIMIT ?"
            )
            rows = [dict(r) for r in conn.execute(fallback_sql, (limit,)).fetchall()]
        total_indexed = conn.execute(
            "SELECT COUNT(*) FROM global_catalog_cache WHERE (preview_url != '' OR direct_url != '' OR youtube_id != '')"
        ).fetchone()[0]
        conn.close()
        return rows, total_indexed

    @staticmethod
    def _is_direct_audio_url(url):
        u = str(url or "").strip().lower()
        if not u:
            return False
        if "youtube.com/watch" in u or "youtu.be/" in u or "music.youtube.com/watch" in u:
            return False
        return (
            u.startswith("/uploads/")
            or u.startswith("/dataset-audio/")
            or u.endswith((".mp3", ".wav", ".ogg", ".m4a", ".flac"))
            or "archive.org/download/" in u
            or "loudly" in u
        )

    def _normalize_tracks(self, local_rows, live_items, emotion_prof=None, query="", limit=48):
        seen = {}
        unified = []

        for it in live_items:
            yt_id = str(it.get("youtube_id") or "").strip()
            raw_mp3 = it.get("local_audio_url") or it.get("audio_url") or it.get("preview_url") or ""
            d_url = it.get("direct_url") or it.get("youtube_url") or raw_mp3 or (f"https://music.youtube.com/watch?v={yt_id}" if yt_id else "")
            local_url = raw_mp3 if self._is_direct_audio_url(raw_mp3) else (d_url if self._is_direct_audio_url(d_url) else "")
            if not local_url and not yt_id:
                continue
            unified.append({
                "title": it.get("title") or "Track",
                "artist": it.get("artist") or "Artist",
                "album": it.get("album") or "YouTube Music",
                "language": it.get("language") or "Global",
                "genre": it.get("genre") or (emotion_prof["label"] if emotion_prof else "Music"),
                "duration": it.get("duration") or 180,
                "artwork_url": it.get("artwork_url") or "",
                "direct_url": d_url,
                "local_audio_url": local_url,
                "youtube_id": yt_id,
                "source_platform": it.get("source_universe") or it.get("source_platform") or "YouTube Music",
                "reason": it.get("stats") or it.get("reason") or "Full Song Stream",
                "is_live": True,
            })

        for r in local_rows:
            yt_id = str(r.get("youtube_id") or "").strip()
            prev = r.get("preview_url") or ""
            d_url = r.get("direct_url") or prev or (f"https://music.youtube.com/watch?v={yt_id}" if yt_id else "")
            local_url = prev if self._is_direct_audio_url(prev) else (d_url if self._is_direct_audio_url(d_url) else "")
            if not local_url and not yt_id:
                continue
            unified.append({
                "title": r["title"],
                "artist": r["artist"],
                "album": r.get("album") or "Music Catalog",
                "language": r.get("language") or "Global",
                "genre": r.get("genre") or (emotion_prof["label"] if emotion_prof else "Music"),
                "duration": 180,
                "artwork_url": r.get("artwork_url") or "",
                "direct_url": d_url,
                "local_audio_url": local_url,
                "youtube_id": yt_id,
                "source_platform": r.get("source_platform") or "Catalog",
                "reason": r.get("mood_reason") or "Full Song Stream",
                "is_live": False,
            })

        q_toks = set(re.findall(r"[a-z0-9]+", (query or "").lower())) - {"song", "songs", "music", "official", "audio", "video"}
        ql_clean = re.sub(r"\b(song|songs|music|official|audio|video)\b", " ", (query or "").lower()).strip()
        ql_clean = re.sub(r"\s+", " ", ql_clean)
        out = []
        for item in unified:
            k = re.sub(r"[^a-z0-9]", "", f"{item['title']}_{item['artist']}".lower())[:44]
            if not k or k in seen:
                continue
            score = 84.0 if item.get("is_live") else 78.0
            if q_toks:
                title_l = item["title"].lower()
                blob = f"{item['title']} {item['artist']} {item['genre']} {item['reason']}".lower()
                hits = sum(1 for tk in q_toks if tk in blob)
                overlap = hits / len(q_toks)
                if ql_clean and len(ql_clean) >= 3 and ql_clean in title_l:
                    score += 15.0
                elif overlap >= 0.7:
                    score += 12.0 * overlap
                elif overlap > 0:
                    score += 6.0 * overlap
                else:
                    score -= 22.0
            item["fit_pct"] = round(max(20.0, min(99.5, score)), 1)
            item["full_stream_type"] = "youtube" if (item.get("youtube_id") and not item.get("local_audio_url")) else "local"
            item.pop("is_live", None)
            seen[k] = item
            out.append(item)
        out.sort(key=lambda x: -x["fit_pct"])
        return out[:limit]

    @staticmethod
    def _detect_query_language(text, explicit_lang=""):
        if explicit_lang and explicit_lang.lower() not in ("all", "global", "other", ""):
            return explicit_lang.strip()
        tl = (text or "").lower()
        for lname in ("Kannada", "Hindi", "Tamil", "Telugu", "Malayalam", "Punjabi", "English"):
            if re.search(rf"\b{lname.lower()}\b", tl):
                return lname
        return ""

    @staticmethod
    def _filter_language_and_unavailable(items, target_lang="", verify_embeds=True):
        try:
            from modules.emotune_engine import EmotuneRecommendationEngine, REGIONAL_LANGUAGE_QUERIES
            from integrations.web_intel import verify_youtube_embeddable_batch
            eng = EmotuneRecommendationEngine.get_instance()
            unavail = eng.get_unavailable_video_ids()
        except Exception:
            eng = None
            unavail = set()
            REGIONAL_LANGUAGE_QUERIES = {}
            verify_youtube_embeddable_batch = None

        cleaned = [it for it in (items or []) if not (it.get("youtube_id") and it.get("youtube_id") in unavail)]
        if verify_embeds and verify_youtube_embeddable_batch is not None and cleaned:
            verified, bad_ids = verify_youtube_embeddable_batch(
                cleaned, referer="http://localhost:5000/", max_check=20, key_field="youtube_id"
            )
            if eng is not None:
                for bvid in bad_ids:
                    try:
                        eng.mark_video_unavailable(bvid, reason="preview_unplayable_in_embed")
                    except Exception:
                        pass
            if verified:
                cleaned = verified + [x for x in cleaned[20:] if x.get("youtube_id") not in bad_ids]

        if not target_lang or eng is None or target_lang not in REGIONAL_LANGUAGE_QUERIES:
            return cleaned

        matched = []
        non_mismatch = []
        for it in cleaned:
            st, _ = eng._evaluate_track_language(it, target_lang)
            if st == "match":
                it["language"] = target_lang
                matched.append(it)
            elif st != "mismatch":
                non_mismatch.append(it)
        return matched if matched else non_mismatch

    def chat_recommend(self, user_message, explicit_lang="", current_song_context=None, limit=16):
        from integrations.web_intel import search_youtube_official_tracks, search_youtube_music
        ekey, lang = self.detect_emotion_and_intent(user_message, explicit_lang=explicit_lang)
        prof = EMOTION_PROFILES[ekey]
        search_q = f"{lang} {prof['search_terms'][0]}".strip() if lang else prof["search_terms"][0]
        key, _ = get_loudly_api_key()

        live_yt = []
        try:
            live_yt.extend(search_youtube_official_tracks(search_q, language=lang, limit=min(16, limit), timeout=4.0))
            live_yt.extend(search_youtube_music(search_q, limit=min(12, limit), language=lang, timeout=4.0))
        except Exception:
            pass

        local_hits, total_indexed = self._query_loudly_db(emotion_key=ekey, language=lang, limit=limit)
        live_hits = live_yt + (search_loudly_catalog(search_q, limit=limit) if key else [])
        if live_hits:
            self._cache_federated_items(live_hits, emotion_key=ekey)

        combined = self._normalize_tracks(local_hits, live_hits, prof, query=user_message, limit=limit * 2)
        combined = self._filter_language_and_unavailable(combined, lang)[:limit]
        generated_now = False
        generation_error = ""
        if not combined and key:
            gen_res = generate_loudly_track(
                prompt=user_message,
                duration=60,
                genre=prof["label"],
                mood=ekey,
                language=lang,
            )
            if gen_res.get("success") and gen_res.get("track"):
                trk = gen_res["track"]
                trk["reason"] = f"{user_message} • {trk.get('reason') or prof['label']}"
                self._cache_federated_items([trk], emotion_key=ekey)
                local_hits, total_indexed = self._query_loudly_db(emotion_key=ekey, language=lang, limit=limit)
                combined = self._normalize_tracks(local_hits, [trk], prof, query=user_message, limit=limit)
                generated_now = True
            else:
                generation_error = str(gen_res.get("error") or "")

        lang_note = f" (language: **{lang}**)" if lang else ""
        if not key and not combined:
            ai_reply = (
                f"Detected **{prof['label']}** (**{prof['target_bpm']}**){lang_note}. "
                "Connect your **Loudly API Key** above or search YouTube Music directly."
            )
        else:
            ai_reply = f"Matched **{prof['label']}** (**{prof['target_bpm']}**){lang_note} from live YouTube & library tracks."
            if generated_now and combined:
                ai_reply += f" Composed fresh Loudly MP3 **{combined[0]['title']}** ready for playback."
            elif generation_error:
                ai_reply += f" Loudly API could not generate a new track: {generation_error}"

        return {
            "success": True,
            "detected_emotion": prof["label"],
            "emotion_key": ekey,
            "mood_axis": prof["mood_axis"],
            "target_bpm": prof["target_bpm"],
            "detected_language": lang or "Global",
            "ai_reply": ai_reply,
            "query_used": search_q,
            "loudly_configured": bool(key),
            "generated": generated_now,
            "generation_error": generation_error,
            "total_indexed": total_indexed,
            "catalog_scope": "YouTube Music + YouTube Official + Playable Library",
            "recommendations": combined,
        }

    @staticmethod
    def _extract_direct_youtube_id(query):
        q = (query or "").strip()
        if not q:
            return ""
        if re.fullmatch(r"[A-Za-z0-9_-]{11}", q):
            return q
        patterns = (
            r"(?:youtube\.com/watch\?[^ \n]*v=|music\.youtube\.com/watch\?[^ \n]*v=)([A-Za-z0-9_-]{11})",
            r"youtu\.be/([A-Za-z0-9_-]{11})",
            r"youtube\.com/embed/([A-Za-z0-9_-]{11})",
            r"youtube\.com/shorts/([A-Za-z0-9_-]{11})",
        )
        for pat in patterns:
            m = re.search(pat, q)
            if m:
                return m.group(1)
        return ""

    def search_songs(self, query="", emotion_key="", language="", limit=48, auto_generate=False, page=1):
        from integrations.web_intel import search_youtube_official_tracks, search_youtube_music
        import requests as _req
        q = (query or "").strip()
        direct_vid = self._extract_direct_youtube_id(q)
        target_lang = self._detect_query_language("" if direct_vid else q, explicit_lang=language)
        key, _ = get_loudly_api_key()
        prof = EMOTION_PROFILES.get(emotion_key) if emotion_key else None
        local_hits, total_indexed = self._query_loudly_db(
            query="" if direct_vid else q,
            emotion_key=emotion_key,
            language=target_lang,
            limit=limit,
        )

        live_hits = []
        if direct_vid:
            # Resolve pasted YouTube link or video ID via official oEmbed and verify embeddability
            v_title = f"YouTube Track ({direct_vid})"
            v_author = "YouTube"
            v_thumb = f"https://i.ytimg.com/vi/{direct_vid}/hqdefault.jpg"
            try:
                oe = _req.get(
                    "https://www.youtube.com/oembed",
                    params={"url": f"https://www.youtube.com/watch?v={direct_vid}", "format": "json"},
                    timeout=3.5,
                )
                if oe.status_code == 200:
                    oed = oe.json()
                    v_title = str(oed.get("title") or v_title).strip()
                    v_author = str(oed.get("author_name") or v_author).strip()
                    v_thumb = str(oed.get("thumbnail_url") or v_thumb).strip()
            except Exception:
                pass
            direct_item = {
                "platform": "YouTube",
                "source_platform": "YouTube Direct Embed",
                "source_universe": "YouTube Music (100M+)",
                "title": v_title,
                "artist": v_author,
                "album": "YouTube Direct",
                "language": target_lang or "Global",
                "genre": "YouTube Music",
                "duration": 210,
                "artwork_url": v_thumb,
                "direct_url": f"https://www.youtube.com/watch?v={direct_vid}",
                "youtube_id": direct_vid,
                "reason": "Direct YouTube Link / ID",
            }
            live_hits.append(direct_item)
            try:
                live_hits.extend(search_youtube_official_tracks(v_title, language=target_lang, limit=10, timeout=4.0))
            except Exception:
                pass
        elif q:
            try:
                live_hits.extend(search_youtube_official_tracks(q, language=target_lang, limit=min(20, limit), timeout=4.2))
                live_hits.extend(search_youtube_music(q, limit=min(16, limit), language=target_lang, timeout=4.0))
            except Exception:
                pass
            if key:
                live_hits.extend(search_loudly_catalog(q, limit=min(12, limit)))
        else:
            # Live rotating YouTube global browse shelves when exploring without a typed query
            browse_seeds = [
                f"{target_lang} trending hit songs official" if target_lang else "global top hits official music video",
                f"{target_lang} soothing melody songs" if target_lang else "acoustic pop chill hits official audio",
                f"{target_lang} blockbuster songs" if target_lang else "indie rock jazz hip hop official song",
                f"{target_lang} evergreen classic songs" if target_lang else "lofi chill beats classical symphony",
            ]
            seed_idx = max(0, (int(page or 1) - 1) % len(browse_seeds))
            browse_q = browse_seeds[seed_idx]
            try:
                live_hits.extend(search_youtube_official_tracks(browse_q, language=target_lang, limit=min(18, limit), timeout=4.2))
                live_hits.extend(search_youtube_music(browse_q, limit=min(14, limit), language=target_lang, timeout=4.0))
            except Exception:
                pass
            if key:
                live_hits.extend(search_loudly_catalog("", limit=min(16, limit)))

        if live_hits:
            self._cache_federated_items(live_hits, emotion_key=emotion_key or "chill_drive")
            local_hits, total_indexed = self._query_loudly_db(
                query="" if direct_vid else q,
                emotion_key=emotion_key,
                language=target_lang,
                limit=limit,
            )

        results = self._normalize_tracks(local_hits, live_hits, prof, query="" if direct_vid else q, limit=max(limit * 2, 48))
        results = self._filter_language_and_unavailable(results, target_lang, verify_embeds=True)
        if direct_vid:
            # Verify the pasted YouTube video ID and pin it first if embeddable (or mark notice)
            from integrations.web_intel import verify_youtube_embeddable
            chk = verify_youtube_embeddable(direct_vid, referer="http://localhost:5000/")
            for it in results:
                if it.get("youtube_id") == direct_vid:
                    it["embeddable_verified"] = bool(chk.get("embeddable"))
                    if not chk.get("embeddable"):
                        it["reason"] = f"Video owner/YouTube restricted direct embed ({chk.get('reason') or chk.get('status')}); alternatives included"
            results.sort(key=lambda x: (0 if (x.get("youtube_id") == direct_vid and x.get("embeddable_verified", True)) else 1, -x["fit_pct"]))
        results = results[:limit]

        generated_now = False
        generation_error = ""
        if auto_generate and q and key and not results:
            gen_res = generate_loudly_track(
                prompt=q,
                duration=60,
                mood=emotion_key or "chill_drive",
                language=target_lang,
            )
            if gen_res.get("success") and gen_res.get("track"):
                trk = gen_res["track"]
                trk["reason"] = f"Search match: {q} • {trk.get('reason') or 'Loudly AI'}"
                self._cache_federated_items([trk], emotion_key=emotion_key or "chill_drive")
                local_hits, total_indexed = self._query_loudly_db(query=q, emotion_key=emotion_key, language=target_lang, limit=limit)
                results = self._normalize_tracks(local_hits, [trk], prof, query=q, limit=limit)
                generated_now = True
            else:
                generation_error = str(gen_res.get("error") or "")

        return {
            "success": True,
            "query": q,
            "direct_video_id": direct_vid,
            "detected_language": target_lang or "Global",
            "loudly_configured": bool(key),
            "generated": generated_now,
            "generation_error": generation_error,
            "total_results": len(results),
            "total_indexed": total_indexed,
            "catalog_scope": "YouTube Live 100M+ Catalog + YouTube Music + Studio Library",
            "results": results,
        }

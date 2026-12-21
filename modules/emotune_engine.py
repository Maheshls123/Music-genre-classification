"""
EMOTUNE Multi-Factor Music Recommendation Engine & YouTube Data API Connector
------------------------------------------------------------------------------
Combines 7 weighted personalization signals:
1. Voice Speech Emotion Recognition (SER) probabilities
2. Textual sentiment polarity
3. Situation / lived experience context
4. Preferred music language
5. User-confirmed / edited emotional state
6. Desired emotional outcome (Relax, Feel happier, Feel motivated, Focus, Feel comforted, Process emotions)
7. Consent-gated historical listener feedback (likes, dislikes, play history)

Searches official YouTube Data API v3 (`YOUTUBE_API_KEY` kept strictly on backend) when
configured, or verified live YouTube Music + OEmbed embeddability check + local playable library.
Never fabricates video IDs or assumes sad users always want upbeat tracks.
"""

import os
import re
import random
import sqlite3
import logging
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
import requests

from config import YOUTUBE_API_KEY
from integrations.web_intel import (
    search_youtube_music,
    search_youtube_official_tracks,
    resolve_full_song_youtube,
    verify_youtube_embeddable_batch,
    _extract_core_tokens,
)
from modules.emotion_recommender import EmotionRecommenderEngine

logger = logging.getLogger("EmotuneEngine")

PREF_DB_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "database", "emotune_preferences.db")
)

OUTCOME_PROFILES = {
    "Feel comforted": {
        "mood_label": "Warm Comfort & Solace",
        "target_bpm": (66, 96),
        "target_energy": 0.35,
        "target_acousticness": 0.78,
        "genres": ["Acoustic", "Piano Ballad", "Soft Melody", "Lo-Fi Comfort", "Classical"],
        "search_modifiers": ["soft comforting acoustic melodic song", "warm soothing soulful melody"],
    },
    "Process emotions": {
        "mood_label": "Deep Emotional Resonance",
        "target_bpm": (62, 92),
        "target_energy": 0.38,
        "target_acousticness": 0.74,
        "genres": ["Indie Ballad", "Emotional Acoustic", "Strings", "Soul", "Slow Melody"],
        "search_modifiers": ["emotional heartfelt soulful song", "deep acoustic introspective melody"],
    },
    "Relax": {
        "mood_label": "Calm & Tension Relief",
        "target_bpm": (64, 94),
        "target_energy": 0.30,
        "target_acousticness": 0.80,
        "genres": ["Ambient", "Acoustic Chill", "Flute Instrumental", "Lo-Fi Calm", "Classical"],
        "search_modifiers": ["calm relaxing soothing music song", "peaceful evening chill melody"],
    },
    "Focus": {
        "mood_label": "Clear Steady Concentration",
        "target_bpm": (78, 108),
        "target_energy": 0.42,
        "target_acousticness": 0.72,
        "genres": ["Instrumental Focus", "Lo-Fi Study Beats", "Minimal Piano", "Ambient Synth"],
        "search_modifiers": ["instrumental focus study calm beats", "minimal ambient concentration music"],
    },
    "Feel happier": {
        "mood_label": "Gentle Uplift & Warm Positivity",
        "target_bpm": (102, 130),
        "target_energy": 0.72,
        "target_acousticness": 0.42,
        "genres": ["Feel-Good Pop", "Indie Pop", "Upbeat Acoustic", "Groove", "Dance Pop"],
        "search_modifiers": ["feel good uplifting happy melody song", "bright cheerful groove hit"],
    },
    "Feel motivated": {
        "mood_label": "Energized Momentum & Drive",
        "target_bpm": (118, 148),
        "target_energy": 0.84,
        "target_acousticness": 0.24,
        "genres": ["Anthemic Pop", "Motivational Rock", "Hip-Hop Beats", "Electronic Drive"],
        "search_modifiers": ["motivational energetic inspiring music song", "high energy uplifting anthem"],
    },
}

# Master Prompt 7-Class Facial Emotion -> Music Mood & Recommendation Profile
FACIAL_EMOTION_MUSIC_MAP = {
    "Happy": {
        "mood_label": "Energetic, Cheerful & Upbeat",
        "emotional_state": "Happy",
        "desired_outcome": "Feel happier",
        "search_cues": "cheerful upbeat feel good happy pop dance",
        "bpm_hint": (108, 134),
    },
    "Sad": {
        "mood_label": "Comforting, Mellow & Acoustic",
        "emotional_state": "Sad",
        "desired_outcome": "Feel comforted",
        "search_cues": "comforting mellow acoustic soothing ballad",
        "bpm_hint": (64, 94),
    },
    "Angry": {
        "mood_label": "Calming, Ambient & Soft Rock",
        "emotional_state": "Calm",
        "desired_outcome": "Relax",
        "search_cues": "calming ambient soft rock chill unwind",
        "bpm_hint": (72, 102),
    },
    "Fearful": {
        "mood_label": "Relaxing, Peaceful & Instrumental",
        "emotional_state": "Anxious",
        "desired_outcome": "Relax",
        "search_cues": "peaceful instrumental relaxing soothing ambient flute piano",
        "bpm_hint": (62, 90),
    },
    "Disgusted": {
        "mood_label": "Refreshing & Uplifting",
        "emotional_state": "Calm",
        "desired_outcome": "Feel happier",
        "search_cues": "refreshing clean indie acoustic feel good",
        "bpm_hint": (94, 120),
    },
    "Surprised": {
        "mood_label": "Exciting & Energetic",
        "emotional_state": "Excited",
        "desired_outcome": "Feel motivated",
        "search_cues": "exciting energetic electric vibrant groove",
        "bpm_hint": (116, 144),
    },
    "Neutral": {
        "mood_label": "Balanced, Chill & Lo-Fi",
        "emotional_state": "Calm",
        "desired_outcome": "Focus",
        "search_cues": "balanced chill lofi mellow groove",
        "bpm_hint": (82, 108),
    },
}

CHANGE_MOOD_TARGETS = {
    "Cheerful & Upbeat": {"emotional_state": "Happy", "desired_outcome": "Feel happier", "cues": "cheerful uplifting bright feel good"},
    "Calming & Peaceful": {"emotional_state": "Calm", "desired_outcome": "Relax", "cues": "peaceful ambient soothing acoustic"},
    "Energized & Motivated": {"emotional_state": "Motivated", "desired_outcome": "Feel motivated", "cues": "energetic motivational upbeat drive"},
    "Focused & Chill Lo-Fi": {"emotional_state": "Calm", "desired_outcome": "Focus", "cues": "lofi chill instrumental steady focus"},
    "Warm & Comforting": {"emotional_state": "Sad", "desired_outcome": "Feel comforted", "cues": "warm comforting soulful acoustic"},
}

CONTEXT_TUNERS = {
    "Academic pressure": {"bpm_shift": -6, "energy_shift": -0.10, "extra_kw": "study calm focus relief"},
    "Relationship difficulties": {"bpm_shift": -4, "energy_shift": -0.08, "extra_kw": "heartfelt soulful melodic"},
    "Loneliness": {"bpm_shift": -6, "energy_shift": -0.12, "extra_kw": "warm comforting companion acoustic"},
    "Work stress": {"bpm_shift": -8, "energy_shift": -0.12, "extra_kw": "unwind peaceful acoustic flute"},
    "Overthinking": {"bpm_shift": -10, "energy_shift": -0.15, "extra_kw": "gentle ambient soothing calming"},
    "Personal difficulties": {"bpm_shift": -5, "energy_shift": -0.10, "extra_kw": "comforting peaceful hopeful melody"},
    "Celebration": {"bpm_shift": 12, "energy_shift": 0.16, "extra_kw": "joyful celebration upbeat dance"},
    "General relaxation": {"bpm_shift": -4, "energy_shift": -0.08, "extra_kw": "chill smooth evening vibe"},
}

EMOTION_STATE_TUNERS = {
    "Happy": {"energy": 0.76, "bpm": 120, "avoid_upbeat_if_sad": False},
    "Excited": {"energy": 0.88, "bpm": 132, "avoid_upbeat_if_sad": False},
    "Motivated": {"energy": 0.82, "bpm": 128, "avoid_upbeat_if_sad": False},
    "Calm": {"energy": 0.34, "bpm": 82, "avoid_upbeat_if_sad": False},
    "Sad": {"energy": 0.34, "bpm": 76, "avoid_upbeat_if_sad": True},
    "Lonely": {"energy": 0.32, "bpm": 74, "avoid_upbeat_if_sad": True},
    "Anxious": {"energy": 0.28, "bpm": 72, "avoid_upbeat_if_sad": True},
    "Stressed": {"energy": 0.30, "bpm": 75, "avoid_upbeat_if_sad": True},
    "Angry": {"energy": 0.56, "bpm": 106, "avoid_upbeat_if_sad": False},
}

REGIONAL_LANGUAGE_QUERIES = {
    "Kannada": {
        "calm_comfort": [
            "Kannada soothing melody songs",
            "Kannada Sandalwood peaceful love hits",
            "Kannada evergreen melodies",
            "Kannada unplugged acoustic melody",
        ],
        "sad_process": [
            "Kannada sad heartbreak melody songs",
            "Kannada emotional patho melody songs",
            "Kannada soulful sad hit songs",
        ],
        "focus_instrumental": [
            "Kannada instrumental flute melody",
            "Kannada soothing bgm instrumental",
            "Kannada classical peaceful songs",
        ],
        "happy_uplift": [
            "Kannada feel good romantic love songs",
            "Sandalwood happy hit songs",
            "Kannada upbeat melody songs",
        ],
        "motivated_energy": [
            "Kannada mass energetic hit songs",
            "Sandalwood power workout songs",
            "Kannada blockbuster dance hits",
        ],
    },
    "Hindi": {
        "calm_comfort": [
            "Hindi soulful soothing Bollywood melody",
            "Hindi calming acoustic romantic song",
            "Hindi peaceful lofi Bollywood",
        ],
        "sad_process": [
            "Hindi sad heartbreak Bollywood melody",
            "Hindi emotional soulful sad songs",
            "Arijit Singh Hindi sad calm song",
        ],
        "focus_instrumental": [
            "Hindi instrumental flute bansuri calm",
            "Hindi bollywood instrumental soothing piano",
        ],
        "happy_uplift": [
            "Hindi feel good happy Bollywood songs",
            "Hindi uplifting Bollywood hits",
        ],
        "motivated_energy": [
            "Hindi motivational workout Bollywood hits",
            "Hindi energetic party dance songs",
        ],
    },
    "Tamil": {
        "calm_comfort": [
            "Tamil soothing Kollywood melody songs",
            "Tamil peaceful romantic melody hits",
            "Ilaiyaraaja A R Rahman Tamil calm melody",
        ],
        "sad_process": [
            "Tamil sad heartbreak melody songs",
            "Tamil emotional soulful patho songs",
        ],
        "focus_instrumental": [
            "Tamil instrumental flute BGM calm",
            "Tamil classical melody instrumental",
        ],
        "happy_uplift": [
            "Tamil feel good hit songs Kollywood",
            "Tamil happy love melody hits",
        ],
        "motivated_energy": [
            "Tamil Kollywood energetic mass hit songs",
            "Anirudh Tamil workout energetic songs",
        ],
    },
    "Telugu": {
        "calm_comfort": [
            "Telugu soothing Tollywood melody songs",
            "Telugu peaceful love melody hits",
        ],
        "sad_process": [
            "Telugu sad heartbreak melody songs",
            "Telugu emotional soulful sad songs",
        ],
        "focus_instrumental": [
            "Telugu instrumental soothing BGM melody",
        ],
        "happy_uplift": [
            "Telugu feel good melody hit songs",
            "Tollywood happy hit songs",
        ],
        "motivated_energy": [
            "Telugu mass energetic Tollywood hits",
        ],
    },
    "Malayalam": {
        "calm_comfort": [
            "Malayalam soothing Mollywood melody songs",
            "Malayalam peaceful romantic songs",
        ],
        "sad_process": [
            "Malayalam sad emotional melody songs",
        ],
        "focus_instrumental": [
            "Malayalam instrumental flute soothing melody",
        ],
        "happy_uplift": [
            "Malayalam feel good melody hit songs",
        ],
        "motivated_energy": [
            "Malayalam energetic hit songs",
        ],
    },
}

LANGUAGE_SCRIPT_REGEX = {
    "Kannada": r"[\u0C80-\u0CFF]",
    "Hindi": r"[\u0900-\u097F]",
    "Tamil": r"[\u0B80-\u0BFF]",
    "Telugu": r"[\u0C00-\u0C7F]",
    "Malayalam": r"[\u0D00-\u0D7F]",
}

LANGUAGE_ARTIST_HINTS = {
    "Kannada": {
        "kannada", "sandalwood", "kfi", "rajesh krishnan", "v. harikrishna", "v harikrishna", "vaani harikrishna",
        "raghu dixit", "sanjith hegde", "ananya bhat", "vijay prakash", "arjun janya", "mano murthy",
        "hamsalekha", "charan raj", "ajaneesh loknath", "b. ajaneesh", "vasuki vaibhav", "sonu nigam",
        "shreya ghoshal", "chandan shetty", "jhankar", "lahari", "anand audio", "prk audio", "dbeats",
        "paramvah", "zee music kannada", "t-series kannada", "saregama kannada", "sony music kannada",
        "kantara", "mungaru male", "trivikrama", "paravashanadenu", "ninnindale", "bisilu", "belageddu",
        "mussanje", "manase", "tanuvu", "rajkumar", "puneeth", "dr rajkumar", "s janaki", "c ashwath",
        "upendra", "sudeep", "darshan", "yash", "rakshit shetty", "rishab shetty", "ganesh", "pawan wodeyar",
        "jayanth kaikini", "yograj bhat", "bhat", "kirik party", "dia", "love mocktail", "milana", "gaalipata",
        "aptha", "hrudayave", "yenagali", "anisuthide", "ondonde", "kagadada", "neene bari neene",
    },
    "Hindi": {
        "hindi", "bollywood", "arijit singh", "shreya ghoshal", "atif aslam", "kk", "mohit chauhan",
        "pritam", "a. r. rahman", "t-series", "sonu nigam", "jubin nautiyal", "vishal-shekhar",
        "sony music india", "zee music", "saregama", "yrf", "tips official", "amit trivedi", "armaan malik",
        "darshan raval", "b praak", "neha kakkar", "shankar mahadevan", "udit narayan", "alka yagnik",
    },
    "Tamil": {
        "tamil", "kollywood", "anirudh", "ilaiyaraaja", "a.r. rahman", "a. r. rahman", "yuvan", "sid sriram",
        "karthik", "chinmayi", "sony music south", "think music", "sun tv", "wunderbar", "saregama tamil",
        "harris jayaraj", "g.v. prakash", "d. imman", "santhosh narayanan", "dhanush", "vijay", "pradeep kumar",
    },
    "Telugu": {
        "telugu", "tollywood", "devi sri prasad", "dsp", "thaman", "s. thaman", "sid sriram", "anurag kulkarni",
        "aditya music", "geetha arts", "lahari telugu", "mango music", "t-series telugu", "sony music south",
        "mm keeravani", "mickey j meyer", "s.p. balasubrahmanyam", "spb", "ram miriyala", "armann malik",
    },
    "Malayalam": {
        "malayalam", "mollywood", "k.j. yesudas", "yesudas", "vineeth sreenivasan", "sushin shyam",
        "hesam abdul wahab", "manorama music", "muzik247", "satyam audios", "goodwill entertainments",
        "shaan rahman", "gopi sundar", "bijibal", "ks chithra", "chithra", "sujatha", "mg sreekumar",
    },
}

GENERIC_ENGLISH_AMBIENT_NOISE = (
    "sunny mornings", "hours relaxing", "meditation music", "sleep music", "relaxing guitar",
    "piano music for", "study music", "deep focus music", "rain sounds", "lofi hip hop radio",
    "reference #", "gtzan archive", "acoustic soothing background",
)


def _parse_iso8601_duration(iso_str):
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", str(iso_str or ""))
    if not m:
        return 180
    h = int(m.group(1) or 0)
    mn = int(m.group(2) or 0)
    s = int(m.group(3) or 0)
    return max(30, h * 3600 + mn * 60 + s)


class EmotuneRecommendationEngine:
    _instance = None

    def __init__(self):
        self.youtube_api_key = (os.environ.get("YOUTUBE_API_KEY") or YOUTUBE_API_KEY or "").strip()
        self._init_pref_db()

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _conn(self):
        os.makedirs(os.path.dirname(PREF_DB_PATH), exist_ok=True)
        conn = sqlite3.connect(PREF_DB_PATH)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_pref_db(self):
        conn = self._conn()
        with conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS feedback_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    track_key TEXT NOT NULL,
                    youtube_id TEXT DEFAULT '',
                    title TEXT NOT NULL,
                    artist TEXT DEFAULT '',
                    genre TEXT DEFAULT '',
                    language TEXT DEFAULT 'Global',
                    emotion_state TEXT DEFAULT '',
                    desired_outcome TEXT DEFAULT '',
                    feedback_type TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS saved_playlists (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    description TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS playlist_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    playlist_id INTEGER NOT NULL REFERENCES saved_playlists(id) ON DELETE CASCADE,
                    track_key TEXT NOT NULL,
                    youtube_id TEXT DEFAULT '',
                    title TEXT NOT NULL,
                    artist TEXT DEFAULT '',
                    artwork_url TEXT DEFAULT '',
                    direct_url TEXT DEFAULT '',
                    local_audio_url TEXT DEFAULT '',
                    language TEXT DEFAULT 'Global',
                    genre TEXT DEFAULT '',
                    explanation TEXT DEFAULT '',
                    added_at TEXT NOT NULL,
                    UNIQUE(playlist_id, track_key)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS unavailable_videos (
                    youtube_id TEXT PRIMARY KEY,
                    reason TEXT DEFAULT '',
                    reported_at TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS favorites (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    track_key TEXT NOT NULL UNIQUE,
                    youtube_id TEXT DEFAULT '',
                    title TEXT NOT NULL,
                    artist TEXT DEFAULT '',
                    album TEXT DEFAULT '',
                    artwork_url TEXT DEFAULT '',
                    direct_url TEXT DEFAULT '',
                    local_audio_url TEXT DEFAULT '',
                    language TEXT DEFAULT 'Global',
                    genre TEXT DEFAULT '',
                    duration REAL DEFAULT 180.0,
                    created_at TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS listening_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    track_key TEXT NOT NULL,
                    youtube_id TEXT DEFAULT '',
                    title TEXT NOT NULL,
                    artist TEXT DEFAULT '',
                    artwork_url TEXT DEFAULT '',
                    direct_url TEXT DEFAULT '',
                    local_audio_url TEXT DEFAULT '',
                    language TEXT DEFAULT 'Global',
                    genre TEXT DEFAULT '',
                    emotion_context TEXT DEFAULT '',
                    played_at TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS emotion_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    detected_emotion TEXT NOT NULL,
                    confirmed_emotion TEXT DEFAULT '',
                    confidence_pct REAL DEFAULT 0.0,
                    recommendation_mode TEXT DEFAULT 'match',
                    target_mood TEXT DEFAULT '',
                    source_type TEXT DEFAULT 'facial',
                    created_at TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS user_preferences (
                    pref_key TEXT PRIMARY KEY,
                    pref_value TEXT DEFAULT '',
                    updated_at TEXT NOT NULL
                )
            """)
            conn.execute(
                "INSERT OR IGNORE INTO saved_playlists (id, name, description, created_at) "
                "VALUES (1, 'EMOTUNE Favorites', 'Saved songs curated through your emotional states.', ?)",
                (datetime.now().strftime("%Y-%m-%d %H:%M:%S"),),
            )
        conn.close()

    # ------------------------------------------------------------------
    # Favorites, Listening History, Opt-In Emotion Sessions & User Prefs
    # ------------------------------------------------------------------
    @staticmethod
    def _track_key(track):
        yt_id = str(track.get("youtube_id") or "").strip()
        title = str(track.get("title") or "").strip()
        artist = str(track.get("artist") or "").strip()
        return re.sub(r"[^a-z0-9]", "", f"{yt_id or title}_{artist}".lower())[:64]

    def list_favorites(self):
        conn = self._conn()
        rows = conn.execute("SELECT * FROM favorites ORDER BY id DESC LIMIT 200").fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def add_favorite(self, track):
        title = str((track or {}).get("title") or "").strip()
        if not title:
            raise ValueError("Track title is required.")
        tkey = self._track_key(track)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = self._conn()
        with conn:
            conn.execute(
                """INSERT OR REPLACE INTO favorites
                   (track_key, youtube_id, title, artist, album, artwork_url, direct_url, local_audio_url, language, genre, duration, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    tkey,
                    str(track.get("youtube_id") or "").strip(),
                    title,
                    str(track.get("artist") or "Artist").strip(),
                    str(track.get("album") or "").strip(),
                    str(track.get("artwork_url") or "").strip(),
                    str(track.get("direct_url") or "").strip(),
                    str(track.get("local_audio_url") or "").strip(),
                    str(track.get("language") or "Global").strip(),
                    str(track.get("genre") or "Music").strip(),
                    float(track.get("duration") or 180.0),
                    now,
                ),
            )
        conn.close()
        return self.list_favorites()

    def remove_favorite(self, track_key="", youtube_id="", fav_id=None):
        conn = self._conn()
        with conn:
            if fav_id is not None:
                conn.execute("DELETE FROM favorites WHERE id = ?", (int(fav_id),))
            elif youtube_id:
                conn.execute("DELETE FROM favorites WHERE youtube_id = ? OR track_key = ?", (str(youtube_id), str(track_key)))
            elif track_key:
                conn.execute("DELETE FROM favorites WHERE track_key = ?", (str(track_key),))
        conn.close()
        return self.list_favorites()

    def record_listening_event(self, track):
        title = str((track or {}).get("title") or "").strip()
        if not title:
            return []
        tkey = self._track_key(track)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = self._conn()
        with conn:
            conn.execute(
                "DELETE FROM listening_history WHERE track_key = ?",
                (tkey,),
            )
            conn.execute(
                """INSERT INTO listening_history
                   (track_key, youtube_id, title, artist, artwork_url, direct_url, local_audio_url, language, genre, emotion_context, played_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    tkey,
                    str(track.get("youtube_id") or "").strip(),
                    title,
                    str(track.get("artist") or "Artist").strip(),
                    str(track.get("artwork_url") or "").strip(),
                    str(track.get("direct_url") or "").strip(),
                    str(track.get("local_audio_url") or "").strip(),
                    str(track.get("language") or "Global").strip(),
                    str(track.get("genre") or "Music").strip(),
                    str(track.get("emotion_context") or "").strip(),
                    now,
                ),
            )
        conn.close()
        return self.get_listening_history(limit=40)

    def get_listening_history(self, limit=40):
        conn = self._conn()
        rows = conn.execute("SELECT * FROM listening_history ORDER BY id DESC LIMIT ?", (int(limit),)).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def save_emotion_session(self, payload):
        if not bool((payload or {}).get("consent_given")):
            return {"success": True, "saved": False, "sessions": self.get_emotion_sessions(limit=20)}
        det = str(payload.get("detected_emotion") or "Neutral").strip()
        conf_emo = str(payload.get("confirmed_emotion") or det).strip()
        try:
            conf_pct = round(float(payload.get("confidence_pct") or 0.0), 1)
        except Exception:
            conf_pct = 0.0
        conn = self._conn()
        with conn:
            conn.execute(
                """INSERT INTO emotion_sessions
                   (detected_emotion, confirmed_emotion, confidence_pct, recommendation_mode, target_mood, source_type, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    det,
                    conf_emo,
                    conf_pct,
                    str(payload.get("mode") or "match").strip(),
                    str(payload.get("target_mood") or "").strip(),
                    str(payload.get("source_type") or "facial").strip(),
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                ),
            )
        conn.close()
        return {"success": True, "saved": True, "sessions": self.get_emotion_sessions(limit=20)}

    def get_emotion_sessions(self, limit=20):
        conn = self._conn()
        rows = conn.execute("SELECT * FROM emotion_sessions ORDER BY id DESC LIMIT ?", (int(limit),)).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def get_user_preferences(self):
        defaults = {
            "theme": "dark",
            "preferred_language": "English",
            "default_mood_mode": "match",
            "preferred_genres": "",
            "save_emotion_consent": "0",
        }
        conn = self._conn()
        rows = conn.execute("SELECT pref_key, pref_value FROM user_preferences").fetchall()
        conn.close()
        for r in rows:
            defaults[r["pref_key"]] = r["pref_value"]
        return defaults

    def update_user_preferences(self, updates):
        allowed = {"theme", "preferred_language", "default_mood_mode", "preferred_genres", "save_emotion_consent"}
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn = self._conn()
        with conn:
            for k, v in (updates or {}).items():
                if k in allowed:
                    conn.execute(
                        "INSERT OR REPLACE INTO user_preferences (pref_key, pref_value, updated_at) VALUES (?, ?, ?)",
                        (str(k), str(v if v is not None else ""), now),
                    )
        conn.close()
        return self.get_user_preferences()

    def mark_video_unavailable(self, youtube_id, reason="embed_unavailable"):
        vid = str(youtube_id or "").strip()
        if not vid or len(vid) != 11:
            return False
        conn = self._conn()
        with conn:
            conn.execute(
                "INSERT OR REPLACE INTO unavailable_videos (youtube_id, reason, reported_at) VALUES (?, ?, ?)",
                (vid, str(reason or "unavailable")[:120], datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
            )
        conn.close()
        return True

    def get_unavailable_video_ids(self):
        conn = self._conn()
        rows = conn.execute("SELECT youtube_id FROM unavailable_videos").fetchall()
        conn.close()
        return {str(r["youtube_id"]) for r in rows if r["youtube_id"]}

    def get_youtube_status(self):
        yt_key = (os.environ.get("YOUTUBE_API_KEY") or self.youtube_api_key or "").strip()
        has_api = bool(yt_key and not yt_key.startswith("PASTE_"))
        return {
            "youtube_data_api_configured": has_api,
            "mode": "official_youtube_data_api_v3" if has_api else "youtube_music_oembed_fallback",
            "iframe_player_api": "https://www.youtube.com/iframe_api",
        }

    # ------------------------------------------------------------------
    # Consent-gated feedback & playlists
    # ------------------------------------------------------------------
    def record_feedback(self, payload):
        if not bool(payload.get("consent_given")):
            return {
                "success": True,
                "saved": False,
                "message": "Feedback applied to current session only (storage consent not enabled).",
            }
        title = str(payload.get("title") or "").strip()
        if not title:
            return {"success": False, "error": "Track title required."}
        ftype = str(payload.get("feedback_type") or "like").strip().lower()
        if ftype not in ("like", "dislike", "play"):
            ftype = "like"
        yt_id = str(payload.get("youtube_id") or "").strip()
        artist = str(payload.get("artist") or "").strip()
        tkey = re.sub(r"[^a-z0-9]", "", f"{yt_id or title}_{artist}".lower())[:64]

        conn = self._conn()
        with conn:
            conn.execute(
                """INSERT INTO feedback_events
                   (track_key, youtube_id, title, artist, genre, language, emotion_state, desired_outcome, feedback_type, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    tkey,
                    yt_id,
                    title,
                    artist,
                    str(payload.get("genre") or "").strip(),
                    str(payload.get("language") or "Global").strip(),
                    str(payload.get("emotion_state") or "").strip(),
                    str(payload.get("desired_outcome") or "").strip(),
                    ftype,
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                ),
            )
        conn.close()
        return {"success": True, "saved": True, "feedback_type": ftype, "title": title}

    def get_feedback_affinity(self):
        conn = self._conn()
        rows = conn.execute(
            "SELECT track_key, artist, genre, language, feedback_type FROM feedback_events ORDER BY id DESC LIMIT 200"
        ).fetchall()
        conn.close()
        liked_keys, disliked_keys = set(), set()
        genre_weights, lang_weights, artist_weights = {}, {}, {}
        for r in rows:
            delta = 1.0 if r["feedback_type"] == "like" else (0.45 if r["feedback_type"] == "play" else -1.5)
            tk = r["track_key"]
            if r["feedback_type"] == "like":
                liked_keys.add(tk)
            elif r["feedback_type"] == "dislike":
                disliked_keys.add(tk)
            g = (r["genre"] or "").lower()
            if g:
                genre_weights[g] = genre_weights.get(g, 0.0) + delta
            l = (r["language"] or "").lower()
            if l and l != "global":
                lang_weights[l] = lang_weights.get(l, 0.0) + delta
            a = (r["artist"] or "").lower()
            if a:
                artist_weights[a] = artist_weights.get(a, 0.0) + delta
        return {
            "total_events": len(rows),
            "liked_keys": liked_keys,
            "disliked_keys": disliked_keys,
            "genre_weights": genre_weights,
            "lang_weights": lang_weights,
            "artist_weights": artist_weights,
        }

    def recommend_for_facial_emotion(self, payload):
        """
        Maps 7-class facial expression predictions + Match/Change Mood + Genre Classification
        + User Preferences into non-repeating playable recommendations.
        """
        det_emo = str((payload or {}).get("detected_emotion") or "Neutral").strip().capitalize()
        manual_emo = str((payload or {}).get("manual_emotion") or "").strip().capitalize()
        active_emo = manual_emo or det_emo
        if active_emo not in FACIAL_EMOTION_MUSIC_MAP:
            active_emo = "Neutral"

        mode = str((payload or {}).get("mode") or "match").strip().lower()
        target_mood = str((payload or {}).get("target_mood") or "").strip()
        lang = str((payload or {}).get("preferred_language") or "English").strip()
        genre_hint = str((payload or {}).get("genre_hint") or "").strip()
        exclude_ids = {str(x).strip() for x in ((payload or {}).get("exclude_ids") or []) if str(x).strip()}
        try:
            limit = max(4, min(20, int((payload or {}).get("limit", 10))))
        except Exception:
            limit = 10

        fmap = FACIAL_EMOTION_MUSIC_MAP[active_emo]
        if mode == "change" and target_mood in CHANGE_MOOD_TARGETS:
            tprof = CHANGE_MOOD_TARGETS[target_mood]
            emo_state = tprof["emotional_state"]
            outcome = tprof["desired_outcome"]
            mood_desc = f"Transitioning from {active_emo} -> {target_mood}"
            cues = tprof["cues"]
        elif mode == "change":
            emo_state = "Happy" if active_emo in ("Sad", "Fearful", "Disgusted") else "Calm"
            outcome = "Feel happier" if active_emo in ("Sad", "Fearful", "Disgusted") else "Relax"
            mood_desc = f"Shift from {active_emo} -> {'Uplifting & Bright' if outcome == 'Feel happier' else 'Calming & Peaceful'}"
            cues = "refreshing uplifting melodic" if outcome == "Feel happier" else "calming ambient peaceful"
        else:
            emo_state = fmap["emotional_state"]
            outcome = fmap["desired_outcome"]
            mood_desc = fmap["mood_label"]
            cues = fmap["search_cues"]

        req_song = f"{genre_hint} {cues}".strip() if genre_hint else ""
        prefs = {
            "preferred_language": lang,
            "emotional_state": emo_state,
            "experience": "General relaxation" if outcome == "Relax" else "Personal difficulties",
            "desired_outcome": outcome,
            "requested_song": req_song,
        }
        rec_out = self.recommend_songs(preferences=prefs, voice_data=None, limit=limit + len(exclude_ids))
        items = [x for x in (rec_out.get("recommendations") or []) if str(x.get("youtube_id") or "") not in exclude_ids]
        if not items:
            items = rec_out.get("recommendations") or []
        items = items[:limit]

        return {
            "success": True,
            "facial_emotion": active_emo,
            "recommendation_mode": mode,
            "target_mood_label": mood_desc,
            "mapped_profile": rec_out.get("target_profile"),
            "genre_hint_applied": genre_hint,
            "auto_pick": items[0] if items else None,
            "recommendations": items,
        }

    def clear_privacy_data(self):
        conn = self._conn()
        with conn:
            conn.execute("DELETE FROM feedback_events")
            conn.execute("DELETE FROM playlist_items")
            conn.execute("DELETE FROM emotion_sessions")
            conn.execute("DELETE FROM listening_history")
            conn.execute("DELETE FROM favorites")
        conn.close()
        return {"success": True, "cleared": True}

    def list_playlists(self):
        conn = self._conn()
        pls = [dict(r) for r in conn.execute("SELECT * FROM saved_playlists ORDER BY id ASC").fetchall()]
        for p in pls:
            items = conn.execute(
                "SELECT * FROM playlist_items WHERE playlist_id = ? ORDER BY id DESC", (p["id"],)
            ).fetchall()
            p["tracks"] = [dict(it) for it in items]
        conn.close()
        return pls

    def create_playlist(self, name, description=""):
        clean = str(name or "").strip()
        if not clean:
            raise ValueError("Playlist name is required.")
        conn = self._conn()
        with conn:
            cur = conn.execute(
                "INSERT OR IGNORE INTO saved_playlists (name, description, created_at) VALUES (?, ?, ?)",
                (clean, str(description or "").strip(), datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
            )
            row = conn.execute("SELECT * FROM saved_playlists WHERE name = ?", (clean,)).fetchone()
        conn.close()
        return dict(row)

    def add_track_to_playlist(self, playlist_id, track):
        pid = int(playlist_id or 1)
        title = str(track.get("title") or "").strip()
        if not title:
            raise ValueError("Track title required.")
        yt_id = str(track.get("youtube_id") or "").strip()
        artist = str(track.get("artist") or "Artist").strip()
        tkey = re.sub(r"[^a-z0-9]", "", f"{yt_id or title}_{artist}".lower())[:64]
        conn = self._conn()
        with conn:
            conn.execute(
                """INSERT OR REPLACE INTO playlist_items
                   (playlist_id, track_key, youtube_id, title, artist, artwork_url, direct_url, local_audio_url, language, genre, explanation, added_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    pid,
                    tkey,
                    yt_id,
                    title,
                    artist,
                    str(track.get("artwork_url") or ""),
                    str(track.get("direct_url") or ""),
                    str(track.get("local_audio_url") or ""),
                    str(track.get("language") or "Global"),
                    str(track.get("genre") or "Music"),
                    str(track.get("explanation") or track.get("reason") or ""),
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                ),
            )
        conn.close()
        return self.list_playlists()

    def remove_playlist_item(self, playlist_id, item_id):
        conn = self._conn()
        with conn:
            conn.execute("DELETE FROM playlist_items WHERE id = ? AND playlist_id = ?", (int(item_id), int(playlist_id)))
        conn.close()
        return self.list_playlists()

    # ------------------------------------------------------------------
    # Official YouTube Data API v3 + OEmbed Validator
    # ------------------------------------------------------------------
    def _search_youtube_official_v3(self, query, max_results=12):
        yt_key = (os.environ.get("YOUTUBE_API_KEY") or self.youtube_api_key or "").strip()
        if not yt_key or yt_key.startswith("PASTE_"):
            return []
        try:
            sr = requests.get(
                "https://www.googleapis.com/youtube/v3/search",
                params={
                    "part": "snippet",
                    "q": query,
                    "type": "video",
                    "videoEmbeddable": "true",
                    "videoCategoryId": "10",
                    "maxResults": max(4, min(20, max_results)),
                    "key": yt_key,
                },
                timeout=6.0,
            )
            if sr.status_code != 200:
                logger.warning(f"YouTube Data API search HTTP {sr.status_code}: {sr.text[:160]}")
                return []
            items = sr.json().get("items") or []
            vid_ids = [str((it.get("id") or {}).get("videoId") or "") for it in items if (it.get("id") or {}).get("videoId")]
            if not vid_ids:
                return []

            vr = requests.get(
                "https://www.googleapis.com/youtube/v3/videos",
                params={
                    "part": "snippet,contentDetails,status,statistics",
                    "id": ",".join(vid_ids[:20]),
                    "key": yt_key,
                },
                timeout=6.0,
            )
            details_map = {}
            if vr.status_code == 200:
                for v in vr.json().get("items") or []:
                    details_map[v["id"]] = v

            out = []
            for vid in vid_ids:
                vobj = details_map.get(vid)
                if vobj:
                    st = vobj.get("status") or {}
                    if st.get("embeddable") is False or st.get("privacyStatus") != "public":
                        continue
                    snip = vobj.get("snippet") or {}
                    cdet = vobj.get("contentDetails") or {}
                    dur_sec = _parse_iso8601_duration(cdet.get("duration"))
                else:
                    match_it = next((x for x in items if (x.get("id") or {}).get("videoId") == vid), {})
                    snip = match_it.get("snippet") or {}
                    dur_sec = 210

                thumbs = snip.get("thumbnails") or {}
                thumb = (
                    (thumbs.get("high") or thumbs.get("medium") or thumbs.get("default") or {}).get("url")
                    or f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
                )
                title = str(snip.get("title") or "").strip()
                channel = str(snip.get("channelTitle") or "YouTube Channel").strip()
                if not title:
                    continue
                watch = f"https://www.youtube.com/watch?v={vid}"
                out.append({
                    "title": title,
                    "artist": channel,
                    "album": "YouTube Data API v3",
                    "genre": "YouTube Music",
                    "duration": dur_sec,
                    "artwork_url": thumb,
                    "direct_url": watch,
                    "youtube_id": vid,
                    "embeddable_verified": True,
                    "source_platform": "YouTube Data API v3",
                })
            return out
        except Exception as e:
            logger.warning(f"YouTube Data API v3 error: {e}")
            return []

    def _verify_oembed_batch(self, candidates):
        """
        Verifies actual YouTube third-party iframe embeddability in parallel via /embed/<id>
        previewPlayabilityStatus so unplayable / owner-restricted tracks never reach playback.
        """
        if not candidates:
            return []
        verified, rejected_ids = verify_youtube_embeddable_batch(
            candidates, referer="http://localhost:5000/", max_check=18, key_field="youtube_id"
        )
        for bad_vid in rejected_ids:
            try:
                self.mark_video_unavailable(bad_vid, reason="preview_unplayable_in_embed")
            except Exception:
                pass
        return verified

    # ------------------------------------------------------------------
    # Multi-Factor Target Synthesis & Relevance Scoring
    # ------------------------------------------------------------------
    @staticmethod
    def _extract_requested_song_query(prefs, voice_data=None):
        """
        Detects when the listener explicitly asked for a particular song or artist
        inside their speech transcript or preferences (e.g. 'play Belageddu',
        'I want to listen to Mungaru Male') instead of only describing an emotion.
        """
        explicit_req = str((prefs or {}).get("requested_song") or (prefs or {}).get("query") or "").strip()
        if explicit_req:
            return explicit_req

        transcript = str((voice_data or {}).get("transcript") or (prefs or {}).get("transcript") or "").strip()
        if not transcript:
            return ""
        tl = transcript.lower()

        # Check explicit play/song request patterns first
        m_play = re.search(
            r"(?:play|listen to|hear|put on|sing|search for|find)\s+(?:the song\s+)?[\"']?([^\"',.!?]{3,70})",
            tl,
        )
        if m_play:
            candidate = re.sub(r"\b(please|song|songs|music|track|for me|right now|on youtube)\b", " ", m_play.group(1)).strip()
            generic_mood_words = {
                "something", "anything", "random", "sad", "happy", "calm", "relaxing", "chill", "comforting",
                "kannada", "hindi", "tamil", "telugu", "malayalam", "english", "some", "good", "nice", "best",
            }
            toks = [t for t in re.findall(r"[a-z0-9\u0900-\u0DFF]+", candidate) if t not in generic_mood_words]
            if toks:
                return candidate

        return ""

    def _build_target_profile(self, prefs, voice_data=None):
        lang = str(prefs.get("preferred_language") or "English").strip()
        emo_state = str(prefs.get("emotional_state") or "Calm").strip()
        experience = str(prefs.get("experience") or "General relaxation").strip()
        outcome = str(prefs.get("desired_outcome") or "Relax").strip()

        out_prof = OUTCOME_PROFILES.get(outcome, OUTCOME_PROFILES["Relax"])
        ctx_tuner = CONTEXT_TUNERS.get(experience, CONTEXT_TUNERS["General relaxation"])
        emo_tuner = EMOTION_STATE_TUNERS.get(emo_state, EMOTION_STATE_TUNERS["Calm"])

        min_bpm = max(56, out_prof["target_bpm"][0] + ctx_tuner["bpm_shift"])
        max_bpm = min(168, out_prof["target_bpm"][1] + ctx_tuner["bpm_shift"])
        target_bpm = round((min_bpm + max_bpm) / 2.0)

        target_energy = round(max(0.15, min(0.95, (out_prof["target_energy"] + emo_tuner["energy"]) / 2.0 + ctx_tuner["energy_shift"])), 2)
        target_acoustic = out_prof["target_acousticness"]
        if emo_tuner.get("avoid_upbeat_if_sad") and outcome in ("Feel comforted", "Process emotions", "Relax"):
            target_energy = round(min(target_energy, 0.42), 2)
            target_acoustic = round(max(target_acoustic, 0.70), 2)

        lang_q = "" if lang.lower() in ("other", "global", "all") else lang
        sentiment_val = float(((voice_data or {}).get("textual_sentiment") or {}).get("score", 0.0))
        requested_song = self._extract_requested_song_query(prefs, voice_data=voice_data)

        # Regional languages use native YouTube Music industry/mood query pools so generic English descriptors never drown them out
        if lang in REGIONAL_LANGUAGE_QUERIES:
            rpool = REGIONAL_LANGUAGE_QUERIES[lang]
            if outcome == "Focus":
                bucket_key = "focus_instrumental"
            elif emo_state in ("Sad", "Lonely") or outcome == "Process emotions":
                bucket_key = "sad_process"
            elif outcome == "Feel motivated" or emo_state in ("Excited", "Motivated", "Angry"):
                bucket_key = "motivated_energy"
            elif outcome == "Feel happier" or emo_state == "Happy" or sentiment_val >= 0.35:
                bucket_key = "happy_uplift"
            else:
                bucket_key = "calm_comfort"
            candidates_q = list(rpool.get(bucket_key) or rpool.get("calm_comfort") or [])
            random.shuffle(candidates_q)
            queries = candidates_q[:3]
        else:
            sentiment_cue = "soothing warm" if sentiment_val <= -0.15 else ("uplifting feel good" if sentiment_val >= 0.2 else "melodic acoustic")
            pool = list(out_prof["search_modifiers"]) + [
                f"{ctx_tuner['extra_kw']} {sentiment_cue}",
                f"{emo_state.lower()} {outcome.lower()} full song",
                f"{sentiment_cue} hits playlist track",
            ]
            random.shuffle(pool)
            picked_mods = pool[:2]
            queries = [
                re.sub(r"\s+", " ", f"{lang_q} {picked_mods[0]} song".strip()),
                re.sub(r"\s+", " ", f"{lang_q} {ctx_tuner['extra_kw']} {picked_mods[1]}".strip()),
            ]
            if len(queries) > 1 and queries[1].lower() == queries[0].lower():
                queries = queries[:1]

        if requested_song:
            exact_q = re.sub(r"\s+", " ", f"{requested_song} {lang_q}".strip())
            queries = [exact_q] + [q for q in queries if q.lower() != exact_q.lower()]

        return {
            "preferred_language": lang,
            "emotional_state": emo_state,
            "experience": experience,
            "desired_outcome": outcome,
            "mood_label": out_prof["mood_label"],
            "target_bpm_range": (min_bpm, max_bpm),
            "target_bpm": target_bpm,
            "target_energy": target_energy,
            "target_acousticness": target_acoustic,
            "target_genres": out_prof["genres"],
            "queries": queries,
            "requested_song": requested_song,
            "voice_emotion": (voice_data or {}).get("vocal_emotion") or emo_state,
            "sentiment_score": float(((voice_data or {}).get("textual_sentiment") or {}).get("score", 0.0)),
        }

    def _estimate_candidate_attributes(self, track):
        blob = f"{track.get('title', '')} {track.get('genre', '')} {track.get('album', '')} {track.get('reason', '')}".lower()
        bpm = float(track.get("bpm") or 0.0)
        energy = 0.52
        acousticness = 0.48
        if any(w in blob for w in ("acoustic", "piano", "flute", "unplugged", "ambient", "classical", "lofi", "lo-fi", "sleep", "calm", "soft", "ballad", "melody")):
            energy = 0.34
            acousticness = 0.80
            if bpm <= 0:
                bpm = 82.0
        elif any(w in blob for w in ("workout", "gym", "hype", "edm", "dance", "rock", "metal", "trap", "party", "bass", "hiphop", "hip-hop")):
            energy = 0.84
            acousticness = 0.20
            if bpm <= 0:
                bpm = 132.0
        elif any(w in blob for w in ("uplift", "happy", "feel good", "pop", "indie", "cheerful")):
            energy = 0.68
            acousticness = 0.44
            if bpm <= 0:
                bpm = 114.0
        else:
            if bpm <= 0:
                bpm = 98.0
        return bpm, energy, acousticness

    @staticmethod
    def _evaluate_track_language(track, preferred_language):
        """
        Inspects raw title, artist, album, script, and provenance (never blind stamped fields).
        Returns ('match'|'neutral'|'mismatch', lang_score).
        """
        pref = str(preferred_language or "English").strip()
        pref_lower = pref.lower()
        if pref_lower in ("other", "global", "all"):
            return "neutral", 18.0

        title = str(track.get("title") or "")
        artist = str(track.get("artist") or "")
        album = str(track.get("album") or "")
        raw_text = f"{title} {artist} {album} {track.get('reason', '')}"
        rl = raw_text.lower()
        explicit_lang = str(track.get("language") or "").strip().lower()

        if pref == "English":
            # Reject other-script / explicitly non-English regional songs unless mixed
            for other_lang, pat in LANGUAGE_SCRIPT_REGEX.items():
                if re.search(pat, raw_text):
                    return "mismatch", 2.0
            if any(f"({ol.lower()}" in rl or f" {ol.lower()} song" in rl for ol in REGIONAL_LANGUAGE_QUERIES):
                return "mismatch", 4.0
            if explicit_lang in ("english", "global", "") or re.search(r"[a-z]{3,}", title.lower()):
                return "match", 24.0
            return "neutral", 14.0

        # Regional language requested (Kannada, Hindi, Tamil, Telugu, Malayalam)
        other_langs = [ol.lower() for ol in REGIONAL_LANGUAGE_QUERIES if ol.lower() != pref_lower]
        for ol in other_langs:
            other_pat = LANGUAGE_SCRIPT_REGEX.get(ol.capitalize())
            if other_pat and re.search(other_pat, raw_text):
                return "mismatch", 0.0
            if f"({ol})" in rl or f"from \"{ol}" in rl or f" {ol} song" in rl or f"{ol} music" in rl or explicit_lang == ol:
                if pref_lower not in rl:
                    return "mismatch", 0.0
            other_hints = LANGUAGE_ARTIST_HINTS.get(ol.capitalize(), set())
            if any(h in rl for h in (other_hints - LANGUAGE_ARTIST_HINTS.get(pref, set())) - {ol}) and pref_lower not in rl:
                # Explicitly belongs to another regional industry (e.g. Telugu/Tamil/Hindi label)
                if f"aditya music" in rl or "think music" in rl or "t-series" in rl or "manorama music" in rl or "muzik247" in rl:
                    return "mismatch", 0.0
        if explicit_lang and explicit_lang not in ("global", pref_lower):
            if pref_lower not in rl:
                return "mismatch", 0.0

        # Drop generic English ambient / study / GTZAN reference tracks from regional queries
        if any(noise in rl for noise in GENERIC_ENGLISH_AMBIENT_NOISE) and pref_lower not in rl:
            return "mismatch", 0.0

        pat = LANGUAGE_SCRIPT_REGEX.get(pref)
        if pat and re.search(pat, raw_text):
            return "match", 26.0
        hints = LANGUAGE_ARTIST_HINTS.get(pref, {pref_lower})
        if pref_lower in rl or any(h in rl for h in hints):
            return "match", 25.0
        if explicit_lang == pref_lower and not track.get("ytm_shelf"):
            return "match", 23.0
        # Do NOT blindly trust ytm_shelf when it lacks any regional verification token
        if track.get("ytm_shelf"):
            return "neutral", 11.0
        return "mismatch", 2.0

    def _score_candidate(self, track, target, affinity):
        title = str(track.get("title") or "")
        artist = str(track.get("artist") or "")
        genre = str(track.get("genre") or "")
        blob = f"{title} {artist} {genre} {track.get('reason', '')}".lower()

        lang_status, lang_score = self._evaluate_track_language(track, target["preferred_language"])

        # 2. Mood & outcome semantic fit (0..26)
        outcome_toks = set(re.findall(r"[a-z]{3,}", f"{target['desired_outcome']} {target['mood_label']} {' '.join(target['queries'])}".lower())) - {"music", "song", "songs"}
        hits = sum(1 for tk in outcome_toks if tk in blob)
        mood_goal_score = min(26.0, 12.0 + hits * 4.5)

        # Penalize jarring high-energy club hits if sad/lonely user seeks comfort/calm
        if target["emotional_state"] in ("Sad", "Lonely", "Anxious", "Stressed") and target["desired_outcome"] in ("Feel comforted", "Relax", "Process emotions"):
            if any(w in blob for w in ("party remix", "club banger", "dj nonstop", "hardcore", "metal scream")):
                mood_goal_score -= 12.0

        # 3. Tempo / Energy / Acousticness fit (0..20)
        est_bpm, est_energy, est_acoustic = self._estimate_candidate_attributes(track)
        bpm_diff = abs(est_bpm - target["target_bpm"])
        bpm_part = max(0.0, 8.0 - (bpm_diff / 10.0))
        energy_part = max(0.0, 6.0 - abs(est_energy - target["target_energy"]) * 10.0)
        acoust_part = max(0.0, 6.0 - abs(est_acoustic - target["target_acousticness"]) * 8.0)
        tempo_energy_score = round(bpm_part + energy_part + acoust_part, 1)

        # 4. Genre fit (0..15)
        genre_hits = sum(1 for g in target["target_genres"] if any(w in blob for w in g.lower().split()))
        genre_score = min(15.0, 7.0 + genre_hits * 3.0)

        # 5. Playability bonus (0..10)
        yt_id = str(track.get("youtube_id") or "").strip()
        is_verified = bool(track.get("embeddable_verified") or track.get("local_audio_url"))
        playability_score = 10.0 if (yt_id and is_verified) or track.get("local_audio_url") else 5.0
        # Non-Topic official label/lyric uploads embed cleanly far more reliably than Topic Art Tracks
        if yt_id and not track.get("is_topic_channel"):
            playability_score += 4.0

        # 6. Historical Feedback Affinity (-15..+15) & Direct Requested Song Boost
        req_song = str(target.get("requested_song") or "").strip()
        direct_req_bonus = 0.0
        if req_song:
            req_toks = set(_extract_core_tokens(req_song))
            cand_toks = set(_extract_core_tokens(f"{title} {artist}"))
            if req_toks:
                overlap = len(req_toks & cand_toks) / len(req_toks)
                if req_song.lower() in f"{title} {artist}".lower():
                    direct_req_bonus = 28.0
                elif overlap >= 0.6:
                    direct_req_bonus = round(20.0 * overlap, 1)
                elif overlap == 0.0:
                    direct_req_bonus = -18.0

        tkey = re.sub(r"[^a-z0-9]", "", f"{yt_id or title}_{artist}".lower())[:64]
        fb_score = 0.0
        if tkey in affinity["liked_keys"]:
            fb_score += 8.0
        if tkey in affinity["disliked_keys"]:
            fb_score -= 22.0
        fb_score += max(-5.0, min(6.0, affinity["artist_weights"].get(artist.lower(), 0.0) * 2.5))
        fb_score += max(-4.0, min(5.0, affinity["genre_weights"].get(genre.lower(), 0.0) * 1.5))

        raw_total = max(25.0, min(99.5, lang_score + mood_goal_score + tempo_energy_score + genre_score + playability_score + fb_score + direct_req_bonus))

        # Construct genuine human-readable explanation
        reasons = [
            f"Aligned with {target['emotional_state']} → {target['desired_outcome']} ({target['mood_label']})",
            f"{target['preferred_language']} match" if lang_score >= 19.0 else f"Cross-language vibe fit",
            f"Est. {int(est_bpm)} BPM • Energy {int(est_energy * 100)}% • Acousticness {int(est_acoustic * 100)}%",
        ]
        if fb_score > 1.5:
            reasons.append("Boosted from your saved listening preferences")

        return {
            "relevance_score": round(raw_total, 1),
            "language_match_status": lang_status,
            "estimated_bpm": int(est_bpm),
            "estimated_energy": round(est_energy, 2),
            "estimated_acousticness": round(est_acoustic, 2),
            "explanation": " • ".join(reasons),
            "score_breakdown": {
                "language_fit": round(lang_score, 1),
                "mood_goal_fit": round(mood_goal_score, 1),
                "tempo_energy_fit": round(tempo_energy_score, 1),
                "genre_fit": round(genre_score, 1),
                "feedback_affinity": round(fb_score, 1),
            },
        }

    def recommend_songs(self, preferences, voice_data=None, limit=12, exclude_video_id=""):
        target = self._build_target_profile(preferences, voice_data=voice_data)
        affinity = self.get_feedback_affinity()
        yt_status = self.get_youtube_status()
        unavailable_ids = self.get_unavailable_video_ids()

        candidates = []
        seen_vids = set(unavailable_ids)

        # 1. Official YouTube Data API v3 when YOUTUBE_API_KEY configured, else parallel YouTube Official + YouTube Music
        is_regional = target["preferred_language"] in REGIONAL_LANGUAGE_QUERIES
        req_song = target.get("requested_song") or ""
        matched_count = 0
        for idx_q, q in enumerate(target["queries"]):
            if idx_q > 0 and matched_count >= limit:
                break
            yt_hits = self._search_youtube_official_v3(q, max_results=14) if yt_status["youtube_data_api_configured"] else []
            if not yt_hits:
                raw_off = search_youtube_official_tracks(
                    q,
                    language=target["preferred_language"],
                    limit=14,
                    timeout=4.2,
                    strict_title=req_song if (idx_q == 0 and req_song) else "",
                )
                raw_ytm = search_youtube_music(q, limit=12, language=target["preferred_language"], timeout=4.0)
                combined_q = []
                for src_list in (raw_off, raw_ytm):
                    for x in src_list:
                        vid_x = str(x.get("youtube_id") or "").strip()
                        if vid_x and vid_x not in seen_vids:
                            combined_q.append(x)
                yt_hits = self._verify_oembed_batch(combined_q[:16])
            for item in yt_hits:
                vid = str(item.get("youtube_id") or "").strip()
                if vid and vid in seen_vids:
                    continue
                if vid:
                    seen_vids.add(vid)
                candidates.append(item)
                st_lang, _ = self._evaluate_track_language(item, target["preferred_language"])
                if st_lang == "match":
                    matched_count += 1

        # 1b. Supplement with directly embeddable official lyric/video uploads (non-Topic) so playback succeeds immediately
        if not yt_status["youtube_data_api_configured"] and len([c for c in candidates if not c.get("is_topic_channel")]) < 6:
            try:
                fb_vids = resolve_full_song_youtube(
                    req_song or target["queries"][0],
                    artist="",
                    language=target["preferred_language"],
                    timeout=3.5,
                    exclude_ids=seen_vids,
                )
                for fv in fb_vids:
                    vid = fv.get("video_id")
                    if vid and vid not in seen_vids:
                        seen_vids.add(vid)
                        candidates.append({
                            "title": fv.get("title") or target["queries"][0],
                            "artist": f"{target['preferred_language']} Official YouTube" if is_regional else "Official YouTube Music",
                            "album": "YouTube Music",
                            "genre": "YouTube Music",
                            "language": target["preferred_language"],
                            "duration": 210,
                            "artwork_url": fv.get("thumbnail") or "",
                            "direct_url": fv.get("watch_url") or f"https://www.youtube.com/watch?v={vid}",
                            "youtube_id": vid,
                            "ytm_shelf": False,
                            "embeddable_verified": True,
                            "is_topic_channel": False,
                            "source_platform": "YouTube Official",
                        })
            except Exception as e:
                logger.debug(f"Official fallback search skip: {e}")

        # 2. Include local/open-archive library tracks ONLY when they explicitly verify target language
        try:
            open_eng = EmotionRecommenderEngine.get_instance()
            pref_l = target["preferred_language"]
            local_lang_filter = pref_l if pref_l not in ("English", "Other") else ""
            local_rows, _ = open_eng._query_loudly_db(
                query=f"{req_song} {pref_l}".strip() if req_song else f"{target['desired_outcome']} {pref_l}".strip(),
                language=local_lang_filter,
                limit=6,
            )
            for it in open_eng._normalize_tracks(local_rows, [], query=req_song or target["desired_outcome"], limit=6):
                vid = str(it.get("youtube_id") or "").strip()
                if vid and vid in seen_vids:
                    continue
                if is_regional:
                    st_l, _ = self._evaluate_track_language(it, pref_l)
                    if st_l != "match":
                        continue
                if vid:
                    seen_vids.add(vid)
                candidates.append(it)
        except Exception as e:
            logger.debug(f"Open library complement skip: {e}")

        scored = []
        seen_titles = set()
        for c in candidates:
            tk = re.sub(r"[^a-z0-9]", "", f"{c.get('title', '')}_{c.get('artist', '')}".lower())[:44]
            if not tk or tk in seen_titles:
                continue
            seen_titles.add(tk)
            scoring = self._score_candidate(c, target, affinity)
            if scoring["relevance_score"] < 30.0:
                continue
            merged = dict(c)
            merged.update(scoring)
            if merged["language_match_status"] != "mismatch":
                merged["language"] = target["preferred_language"]
            scored.append(merged)

        # Strict regional language protection: NEVER mix in other-language 'neutral' tracks if verified language matches exist
        matched_only = [x for x in scored if x.get("language_match_status") == "match"]
        non_mismatch = [x for x in scored if x.get("language_match_status") != "mismatch"]
        if is_regional and matched_only:
            scored = matched_only
        elif non_mismatch:
            scored = non_mismatch

        scored.sort(key=lambda x: (
            0 if x.get("language_match_status") == "match" else 1,
            -x["relevance_score"],
            0 if x.get("youtube_id") else 1,
        ))
        final_list = scored[:limit]

        # Select track: if user asked for a specific song, play top match immediately; otherwise pick varied top mood fit
        yt_indices = [
            i for i, item in enumerate(final_list)
            if item.get("youtube_id") and item.get("youtube_id") != exclude_video_id
        ]
        if not yt_indices:
            yt_indices = [i for i, item in enumerate(final_list) if item.get("youtube_id")]
        auto_pick_index = None
        if yt_indices:
            matched_yt = [i for i in yt_indices if final_list[i].get("language_match_status") == "match"]
            pool_idx = matched_yt if matched_yt else yt_indices
            if req_song:
                auto_pick_index = pool_idx[0]
            else:
                best_score = final_list[pool_idx[0]]["relevance_score"]
                top_tier = [i for i in pool_idx if (best_score - final_list[i]["relevance_score"]) <= 9.0][:5]
                auto_pick_index = random.choice(top_tier or pool_idx[:3])

        return {
            "success": True,
            "target_profile": target,
            "youtube_status": yt_status,
            "consent_feedback_count": affinity["total_events"],
            "total_recommendations": len(final_list),
            "auto_pick_index": auto_pick_index,
            "auto_pick": final_list[auto_pick_index] if auto_pick_index is not None else (final_list[0] if final_list else None),
            "recommendations": final_list,
        }

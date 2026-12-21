"""
Loudly Music API Client (https://soundtracks.loudly.com)
Supports:
- API Key management (reads LOUDLY_API_KEY from .env / environment / SQLite settings)
- Account genre discovery (GET /api/ai/genres)
- Catalog search (GET /api/songs) when available on plan
- Text-to-Music Full-Song AI Generation (POST /api/ai/prompt/songs) returning direct MP3 streams
"""

import os
import re
import sqlite3
import logging
import requests

import config

logger = logging.getLogger("LoudlyClient")

BASE_URL = getattr(config, "LOUDLY_API_BASE", "https://soundtracks.loudly.com").rstrip("/")
DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "database", "emotion_catalog.db"))
ENV_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".env"))


def _ensure_settings_table():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    with conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)
    conn.close()


def get_loudly_api_key():
    """Returns configured Loudly API key from env/config or SQLite settings (never logs the key)."""
    env_key = (os.environ.get("LOUDLY_API_KEY") or getattr(config, "LOUDLY_API_KEY", "") or "").strip()
    if env_key:
        return env_key, "env"
    try:
        _ensure_settings_table()
        conn = sqlite3.connect(DB_PATH)
        row = conn.execute("SELECT value FROM app_settings WHERE key='LOUDLY_API_KEY' LIMIT 1").fetchone()
        conn.close()
        if row and (row[0] or "").strip():
            return row[0].strip(), "saved"
    except Exception:
        pass
    return "", "none"


def save_loudly_api_key(api_key):
    """Persists Loudly API key cleanly in process env and local SQLite app_settings (and .env if writable)."""
    clean = (api_key or "").strip()
    if not clean:
        raise ValueError("Loudly API key cannot be empty.")

    os.environ["LOUDLY_API_KEY"] = clean
    config.LOUDLY_API_KEY = clean

    _ensure_settings_table()
    conn = sqlite3.connect(DB_PATH)
    with conn:
        conn.execute(
            "INSERT INTO app_settings (key, value) VALUES ('LOUDLY_API_KEY', ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (clean,)
        )
    conn.close()

    # Also update .env cleanly for convenience across local restarts
    try:
        lines = []
        if os.path.exists(ENV_PATH):
            with open(ENV_PATH, "r", encoding="utf-8") as f:
                lines = [ln for ln in f.read().splitlines() if not ln.startswith("LOUDLY_API_KEY=")]
        lines.append(f"LOUDLY_API_KEY={clean}")
        with open(ENV_PATH, "w", encoding="utf-8") as f:
            f.write("\n".join(lines).rstrip() + "\n")
    except Exception:
        pass


def verify_loudly_key(api_key=None, timeout=8.0):
    """Validates key against GET /api/ai/genres and returns supported genres."""
    key = (api_key or get_loudly_api_key()[0]).strip()
    if not key:
        return {"success": False, "error": "No Loudly API key configured."}
    try:
        resp = requests.get(
            f"{BASE_URL}/api/ai/genres",
            headers={"API-KEY": key, "Accept": "application/json"},
            timeout=timeout,
        )
        if resp.status_code in (401, 403):
            return {"success": False, "error": f"Loudly rejected API key (HTTP {resp.status_code})."}
        if resp.status_code != 200:
            return {"success": False, "error": f"Loudly API error (HTTP {resp.status_code}): {resp.text[:160]}"}
        data = resp.json()
        genres = data if isinstance(data, list) else (data.get("genres") or data.get("data") or [])
        names = [str(g.get("name") or g.get("slug") or g) for g in genres if g]
        return {"success": True, "genres": names, "genres_count": len(names)}
    except Exception as e:
        return {"success": False, "error": f"Connection error reaching Loudly API: {e}"}


def search_loudly_catalog(query="", limit=24, timeout=8.0):
    """
    Searches pre-existing tracks from Loudly GET /api/songs if permitted on the key's plan.
    Handles all common Loudly list/paginated JSON shapes cleanly. Never raises.
    """
    key, _ = get_loudly_api_key()
    if not key:
        return []
    try:
        params = {"limit": limit}
        if (query or "").strip():
            params["search"] = query.strip()
        resp = requests.get(
            f"{BASE_URL}/api/songs",
            params=params,
            headers={"API-KEY": key, "Accept": "application/json"},
            timeout=timeout,
        )
        if resp.status_code != 200:
            logger.debug(f"Loudly /api/songs returned HTTP {resp.status_code}: {resp.text[:160]}")
            return []
        payload = resp.json()
        items = (
            payload
            if isinstance(payload, list)
            else (
                payload.get("data")
                or payload.get("songs")
                or payload.get("results")
                or payload.get("content")
                or payload.get("items")
                or []
            )
        )
        out = []
        for it in items[:limit]:
            if not isinstance(it, dict):
                continue
            mp3_url = (
                it.get("music_file_path")
                or it.get("audio_url")
                or it.get("file_url")
                or it.get("mp3_url")
                or ""
            )
            if not mp3_url:
                continue
            title = str(it.get("title") or it.get("name") or "Loudly Track").strip()
            genre_val = it.get("genre")
            if isinstance(genre_val, dict):
                genre_str = genre_val.get("name") or "Loudly AI"
            elif isinstance(genre_val, list):
                genre_str = ", ".join(str(g.get("name") if isinstance(g, dict) else g) for g in genre_val if g)
            else:
                genre_str = str(genre_val or "Loudly Studio")
            dur = it.get("duration") or 120
            bpm = it.get("bpm") or 110
            out.append({
                "id": str(it.get("id") or ""),
                "platform": "Loudly",
                "source_universe": "Loudly API",
                "matched": True,
                "title": title,
                "artist": str(it.get("artist") or "Loudly AI Studio"),
                "album": str(it.get("album") or "Loudly Royalty-Free Catalog"),
                "language": "Global",
                "genre": genre_str,
                "bpm": bpm,
                "duration": dur,
                "artwork_url": str(it.get("cover_image_path") or it.get("image") or it.get("artwork_url") or ""),
                "direct_url": mp3_url,
                "local_audio_url": mp3_url,
                "audio_url": mp3_url,
                "stats": f"Loudly MP3 • {round(float(bpm))} BPM • {dur}s",
            })
        return out
    except Exception as e:
        logger.debug(f"Loudly catalog lookup skipped: {e}")
        return []


def build_musical_style_prompt(query, genre="", mood="", language=""):
    """
    Translates any searched song name, artist, mood, or vibe into a rich royalty-free
    musical style prompt (tempo, rhythm, genre, instrumentation) for Loudly AI generation.
    Uses Groq LLM when configured; falls back deterministically to acoustic rules.
    """
    q = re.sub(r"\s+", " ", (query or "").strip())
    if not q:
        return "Warm uplifting acoustic melodic arrangement with expressive rhythm, 110 BPM"

    groq_key = (os.environ.get("GROQ_API_KEY") or getattr(config, "GROQ_API_KEY", "") or "").strip()
    if groq_key and not groq_key.startswith("gsk_your_"):
        try:
            r = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                json={
                    "model": getattr(config, "GROQ_MODEL", "openai/gpt-oss-120b"),
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "Convert the user's song or mood query into ONE concise text-to-music generation prompt "
                                "(max 28 words) specifying musical genre, tempo BPM, mood, drums/percussion, and instruments. "
                                "Do not mention copyrighted artist names or trademarked song titles; describe the musical vibe only."
                            ),
                        },
                        {
                            "role": "user",
                            "content": f"Query: {q} | Genre hint: {genre or 'auto'} | Mood: {mood or 'auto'} | Language: {language or 'Global'}",
                        },
                    ],
                    "max_tokens": 70,
                    "temperature": 0.4,
                },
                timeout=4.5,
            )
            if r.status_code == 200:
                txt = (
                    ((r.json().get("choices") or [{}])[0].get("message") or {}).get("content") or ""
                ).strip()
                if len(txt) >= 12:
                    return txt[:240]
        except Exception:
            pass

    ql = f"{q} {genre} {mood} {language}".lower()
    bpm = "122 BPM"
    feel = "melodic expressive pop"
    inst = "layered synths, warm bass, and crisp drums"
    if any(w in ql for w in ("calm", "sleep", "stress", "relax", "focus", "piano", "flute", "meditate")):
        bpm = "78 BPM"
        feel = "calming ambient acoustic"
        inst = "solo piano, soft strings, and gentle flute pads"
    elif any(w in ql for w in ("mass", "gym", "hype", "workout", "power", "believe", "rock", "metal")):
        bpm = "142 BPM"
        feel = "high-energy anthemic bass & rock"
        inst = "punchy heavy percussion, sub-bass, and driving guitars"
    elif any(w in ql for w in ("hindi", "kannada", "telugu", "tamil", "jai ho", "seetharama", "filmi", "bollywood")):
        bpm = "116 BPM"
        feel = "cinematic South Asian orchestral fusion"
        inst = "bansuri flute, tabla percussion, sweeping strings, and warm bass"
    elif any(w in ql for w in ("sad", "heartbreak", "lonely", "cry", "pain")):
        bpm = "74 BPM"
        feel = "emotional minor-key acoustic ballad"
        inst = "fingerstyle acoustic guitar, cello, and warm piano"

    return f"{feel} composition inspired by '{q}', {bpm}, featuring {inst}"


def generate_loudly_track(prompt, duration=120, genre="", timeout=45.0, mood="", language=""):
    """
    Generates a full-length AI song via Loudly POST /api/ai/prompt/songs (multipart/form-data)
    with fallback across common plan duration limits (120s -> 60s -> 30s) if rejected for length.
    Returns direct full MP3 URI (`music_file_path`) for instant HTML5 <audio> playback.
    """
    key, _ = get_loudly_api_key()
    if not key:
        return {"success": False, "error": "Please connect your Loudly API key first."}

    raw_q = re.sub(r"\s+", " ", (prompt or "").strip())
    if not raw_q:
        return {"success": False, "error": "Please describe the mood, genre, or song vibe to generate."}
    clean_prompt = build_musical_style_prompt(raw_q, genre=genre, mood=mood, language=language)

    try_durations = []
    req_d = int(duration or 120)
    for d_cand in (req_d, 90, 60, 30):
        if d_cand not in try_durations and d_cand <= req_d:
            try_durations.append(d_cand)

    last_err = "Loudly generation failed."
    for dur in try_durations:
        try:
            # Loudly multipart/form-data expects (None, value) tuples cleanly
            form_payload = {
                "prompt": (None, clean_prompt),
                "duration": (None, str(dur)),
            }
            resp = requests.post(
                f"{BASE_URL}/api/ai/prompt/songs",
                headers={"API-KEY": key, "Accept": "application/json"},
                files=form_payload,
                timeout=timeout,
            )
            if resp.status_code in (401, 403):
                return {"success": False, "error": f"Loudly auth failed (HTTP {resp.status_code}). Check your API key."}
            if resp.status_code in (400, 422) and dur > 30:
                last_err = resp.text[:200]
                continue
            if resp.status_code not in (200, 201):
                return {"success": False, "error": f"Loudly API error (HTTP {resp.status_code}): {resp.text[:200]}"}

            data = resp.json()
            mp3_url = data.get("music_file_path") or data.get("audio_url") or ""
            if not mp3_url:
                return {"success": False, "error": f"Loudly responded without music_file_path: {str(data)[:180]}"}

            track = {
                "id": str(data.get("id") or ""),
                "title": str(data.get("title") or clean_prompt[:42].title()),
                "artist": "Loudly AI Studio",
                "album": "Loudly Generated Music",
                "language": "Global",
                "genre": genre or "AI Generated",
                "bpm": data.get("bpm") or 110,
                "duration": data.get("duration") or dur,
                "artwork_url": str(data.get("cover_image_path") or ""),
                "direct_url": mp3_url,
                "local_audio_url": mp3_url,
                "source_platform": "Loudly AI Music",
                "reason": f"Generated for prompt: {clean_prompt[:90]}",
                "fit_pct": 99.0,
                "full_stream_type": "local",
                "wave_form_file_path": data.get("wave_form_file_path") or "",
            }
            return {"success": True, "track": track}
        except Exception as e:
            last_err = str(e)

    return {"success": False, "error": last_err}

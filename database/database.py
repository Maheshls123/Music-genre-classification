"""
SQLite Relational Database Manager for Music Intelligence System
Stores full analyses, musical notes, chords, instruments, platform matches,
reviews, sentiment summaries, and extra visualization payloads with SHA-256 deduplication.
"""

import os
import sqlite3
import json
from datetime import datetime
import logging

logger = logging.getLogger("MusicIntelligenceDB")

DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "music_intelligence.db"))
CURRENT_MODEL_VERSION = "v12g_shazam_12s"


def _clean_num(val, default=0.0):
    if val is None:
        return default
    if isinstance(val, (bytes, bytearray)):
        import struct
        try:
            if len(val) == 4:
                return round(float(struct.unpack('f', val)[0]), 2)
            elif len(val) == 8:
                return round(float(struct.unpack('d', val)[0]), 2)
        except Exception:
            return default
    try:
        return float(val)
    except Exception:
        return default


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_intelligence_db():
    conn = get_connection()
    with conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS analyses (
                id TEXT PRIMARY KEY,
                filename TEXT NOT NULL,
                file_hash TEXT NOT NULL,
                file_url TEXT,
                duration REAL,
                sample_rate INTEGER,
                bpm REAL,
                key_signature TEXT,
                scale TEXT,
                genre TEXT,
                genre_confidence REAL,
                probabilities_json TEXT,
                song_title TEXT,
                artist TEXT,
                album TEXT,
                version_type TEXT,
                match_confidence REAL,
                is_commercial INTEGER,
                spectrogram_url TEXT,
                disclaimer TEXT,
                extra_json TEXT,
                model_version TEXT,
                created_at TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_analyses_hash ON analyses(file_hash);

            CREATE TABLE IF NOT EXISTS music_notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                analysis_id TEXT NOT NULL,
                note TEXT,
                frequency_hz REAL,
                start_time REAL,
                duration REAL,
                confidence REAL,
                FOREIGN KEY(analysis_id) REFERENCES analyses(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS chords (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                analysis_id TEXT NOT NULL,
                chord TEXT,
                start_time REAL,
                end_time REAL,
                duration REAL,
                confidence REAL,
                FOREIGN KEY(analysis_id) REFERENCES analyses(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS detected_instruments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                analysis_id TEXT NOT NULL,
                name TEXT,
                category TEXT,
                confidence REAL,
                frequency_range TEXT,
                role TEXT,
                intervals_json TEXT,
                status TEXT,
                FOREIGN KEY(analysis_id) REFERENCES analyses(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS platform_matches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                analysis_id TEXT NOT NULL,
                platform TEXT,
                title TEXT,
                artist TEXT,
                album TEXT,
                direct_url TEXT,
                artwork_url TEXT,
                match_confidence REAL,
                version_type TEXT,
                details_json TEXT,
                FOREIGN KEY(analysis_id) REFERENCES analyses(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS collected_reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                analysis_id TEXT NOT NULL,
                platform TEXT,
                username TEXT,
                rating INTEGER,
                review_text TEXT,
                source_url TEXT,
                sentiment_label TEXT,
                publication_date TEXT,
                FOREIGN KEY(analysis_id) REFERENCES analyses(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS sentiment_summaries (
                analysis_id TEXT PRIMARY KEY,
                total_reviews INTEGER,
                average_rating REAL,
                positive_pct REAL,
                neutral_pct REAL,
                negative_pct REAL,
                overall_sentiment TEXT,
                star_counts_json TEXT,
                instruments_mentioned_json TEXT,
                elements_mentioned_json TEXT,
                audience_summary TEXT,
                FOREIGN KEY(analysis_id) REFERENCES analyses(id) ON DELETE CASCADE
            );
        """)

        # Safe column migration for pre-existing DB files
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(analyses)").fetchall()}
        if "extra_json" not in cols:
            conn.execute("ALTER TABLE analyses ADD COLUMN extra_json TEXT")
        if "model_version" not in cols:
            conn.execute("ALTER TABLE analyses ADD COLUMN model_version TEXT")

    conn.close()
    logger.info("Music Intelligence relational database initialized.")


def get_cached_analysis_by_hash(file_hash):
    """
    Checks if identical audio file hash has already been analyzed with the current model version.
    """
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id FROM analyses WHERE file_hash = ? AND model_version = ? ORDER BY created_at DESC LIMIT 1",
        (file_hash, CURRENT_MODEL_VERSION)
    )
    row = cursor.fetchone()
    conn.close()
    if row:
        return row["id"]
    return None


def save_full_analysis(data):
    """
    Persists full multi-domain analysis record and child relations.
    """
    analysis_id = data["id"]
    extra_payload = {
        "timeline": data.get("timeline", []),
        "pitch_contour_samples": data.get("pitch_contour_samples", []),
        "polyphonic_pitch_profile": data.get("polyphonic_pitch_profile", []),
        "frequency_bands": data.get("frequency_bands", {}),
        "acoustic_dna": data.get("acoustic_dna", {}),
        "rms_energy": data.get("rms_energy", 0.14),
        "fingerprint": data.get("fingerprint", "AFP-CUSTOM"),
        "engine_used": data.get("engine_used", "AI Music Intelligence Engine"),
        "song_description": data.get("song_description", ""),
        "audio_type": data.get("audio_type", "Musical Recording"),
        "ai_insights": data.get("ai_insights", {}),
        "platform_counts": data.get("platform_counts", {}),
        "sentiment_summary_full": data.get("sentiment_summary", {}),
        "artwork_url": data.get("artwork_url", ""),
        "artwork_source": data.get("artwork_source", "Acoustic Cover"),
        "release_date": data.get("release_date", "Digital Master"),
        "subgenre": data.get("subgenre", ""),
        "youtube_url": data.get("youtube_url", ""),
        "film_movie": data.get("film_movie", ""),
        "composer": data.get("composer", ""),
        "lyricist": data.get("lyricist", ""),
        "starring": data.get("starring", ""),
        "producer_label": data.get("producer_label", ""),
        "language": data.get("language", ""),
        "primary_artist": data.get("primary_artist", ""),
        "featured_artists": data.get("featured_artists", ""),
        "provider_comparison": data.get("provider_comparison", []),
        "provider_agreement": data.get("provider_agreement", ""),
        "secondary_genres": data.get("secondary_genres", []),
        "genre_explanation": data.get("genre_explanation", ""),
        "segment_label": data.get("segment_label", "Full Track (100%)"),
        "beat_count": data.get("beat_count", 0),
        "beat_times": data.get("beat_times", []),
        "rhythm_stability_pct": data.get("rhythm_stability_pct", 65.0),
        "meter_estimate": data.get("meter_estimate", "4/4 Standard Time"),
        "audio_lab": data.get("audio_lab", {}),
        "structure_and_mood": data.get("structure_and_mood", {}),
        "instrument_sections": data.get("instrument_sections", []),
        "num_slices_evaluated": data.get("num_slices_evaluated", 1),
        "taxonomy_14k": data.get("taxonomy_14k", {}),
        "notes_list_full": data.get("notes_list", []),
        "chords_timeline_full": data.get("chords_timeline", [])
    }

    conn = get_connection()
    with conn:
        cursor = conn.cursor()

        cursor.execute("""
            INSERT OR REPLACE INTO analyses (
                id, filename, file_hash, file_url, duration, sample_rate, bpm,
                key_signature, scale, genre, genre_confidence, probabilities_json,
                song_title, artist, album, version_type, match_confidence, is_commercial,
                spectrogram_url, disclaimer, extra_json, model_version, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            analysis_id,
            data.get("filename", "audio.mp3"),
            data.get("file_hash", ""),
            data.get("file_url", ""),
            data.get("duration", 0.0),
            data.get("sample_rate", 22050),
            data.get("bpm", 120.0),
            data.get("key_signature", "Unknown"),
            data.get("scale", "Unknown"),
            data.get("genre", "Unknown"),
            data.get("genre_confidence", 0.0),
            json.dumps(data.get("probabilities", {})),
            data.get("song_title", ""),
            data.get("artist", ""),
            data.get("album", ""),
            data.get("version_type", "Original Recording"),
            data.get("match_confidence", 0.0),
            1 if data.get("is_commercial", True) else 0,
            data.get("spectrogram_url", ""),
            data.get("disclaimer", ""),
            json.dumps(extra_payload),
            CURRENT_MODEL_VERSION,
            datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ))

        cursor.execute("DELETE FROM music_notes WHERE analysis_id = ?", (analysis_id,))
        cursor.execute("DELETE FROM chords WHERE analysis_id = ?", (analysis_id,))
        cursor.execute("DELETE FROM detected_instruments WHERE analysis_id = ?", (analysis_id,))
        cursor.execute("DELETE FROM platform_matches WHERE analysis_id = ?", (analysis_id,))
        cursor.execute("DELETE FROM collected_reviews WHERE analysis_id = ?", (analysis_id,))
        cursor.execute("DELETE FROM sentiment_summaries WHERE analysis_id = ?", (analysis_id,))

        for n in data.get("notes_list", []):
            cursor.execute("""
                INSERT INTO music_notes (analysis_id, note, frequency_hz, start_time, duration, confidence)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                analysis_id,
                str(n.get("note", "")),
                float(n.get("frequency_hz")) if n.get("frequency_hz") is not None else None,
                float(n.get("start_time", 0.0)),
                float(n.get("duration", 0.0)),
                float(n.get("confidence", 0.0))
            ))

        for c in data.get("chords_timeline", []):
            cursor.execute("""
                INSERT INTO chords (analysis_id, chord, start_time, end_time, duration, confidence)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                analysis_id,
                str(c.get("chord", "")),
                float(c.get("start_time", 0.0)),
                float(c.get("end_time", 0.0)),
                float(c.get("duration", 0.0)),
                float(c.get("confidence", 0.0))
            ))

        for inst in data.get("detected_instruments", []):
            cursor.execute("""
                INSERT INTO detected_instruments (analysis_id, name, category, confidence, frequency_range, role, intervals_json, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                analysis_id,
                inst.get("name"),
                inst.get("category"),
                inst.get("confidence"),
                inst.get("frequency_range"),
                inst.get("role"),
                json.dumps(inst.get("active_time_intervals", [])),
                inst.get("status")
            ))

        for pm in data.get("platform_matches", []):
            cursor.execute("""
                INSERT INTO platform_matches (analysis_id, platform, title, artist, album, direct_url, artwork_url, match_confidence, version_type, details_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                analysis_id,
                pm.get("platform"),
                pm.get("title"),
                pm.get("artist"),
                pm.get("album"),
                pm.get("direct_url"),
                pm.get("artwork_url"),
                pm.get("match_confidence"),
                pm.get("version_type"),
                json.dumps(pm.get("popularity_stats", {}))
            ))

        for rev in data.get("all_reviews", []):
            cursor.execute("""
                INSERT INTO collected_reviews (analysis_id, platform, username, rating, review_text, source_url, sentiment_label, publication_date)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                analysis_id,
                rev.get("source_platform") or rev.get("platform"),
                rev.get("username"),
                rev.get("rating"),
                rev.get("review_text"),
                rev.get("source_url"),
                rev.get("sentiment_label"),
                rev.get("publication_date")
            ))

        sent = data.get("sentiment_summary", {})
        if sent:
            cursor.execute("""
                INSERT INTO sentiment_summaries (
                    analysis_id, total_reviews, average_rating, positive_pct, neutral_pct,
                    negative_pct, overall_sentiment, star_counts_json, instruments_mentioned_json,
                    elements_mentioned_json, audience_summary
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                analysis_id,
                sent.get("total_reviews_analyzed", sent.get("total_reviews", 0)),
                sent.get("average_rating", 0.0),
                sent.get("positive_pct", 0.0),
                sent.get("neutral_pct", 0.0),
                sent.get("negative_pct", 0.0),
                sent.get("overall_sentiment", "Unrated"),
                json.dumps(sent.get("star_counts", {})),
                json.dumps(sent.get("most_mentioned_instruments", [])),
                json.dumps(sent.get("most_mentioned_elements", [])),
                sent.get("audience_summary", "")
            ))

    conn.close()


def get_full_analysis(analysis_id):
    """
    Retrieves full analysis record and all relational + cached visualization components.
    """
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM analyses WHERE id = ?", (analysis_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        return None

    cursor.execute("SELECT * FROM music_notes WHERE analysis_id = ? ORDER BY start_time ASC", (analysis_id,))
    notes = []
    for r in cursor.fetchall():
        d = dict(r)
        d["frequency_hz"] = _clean_num(d.get("frequency_hz"), 0.0)
        d["start_time"] = _clean_num(d.get("start_time"), 0.0)
        d["duration"] = _clean_num(d.get("duration"), 0.0)
        d["confidence"] = _clean_num(d.get("confidence"), 75.0)
        notes.append(d)

    cursor.execute("SELECT * FROM chords WHERE analysis_id = ? ORDER BY start_time ASC", (analysis_id,))
    chords = []
    for r in cursor.fetchall():
        d = dict(r)
        d["start_time"] = _clean_num(d.get("start_time"), 0.0)
        d["end_time"] = _clean_num(d.get("end_time"), 0.0)
        d["duration"] = _clean_num(d.get("duration"), 0.0)
        d["confidence"] = _clean_num(d.get("confidence"), 80.0)
        m, s = divmod(int(d["start_time"]), 60)
        d["timestamp"] = f"{m}:{s:02d}"
        chords.append(d)

    cursor.execute("SELECT * FROM detected_instruments WHERE analysis_id = ? ORDER BY confidence DESC", (analysis_id,))
    instruments = []
    for r in cursor.fetchall():
        d = dict(r)
        intervals = json.loads(d.get("intervals_json") or "[]")
        d["active_time_intervals"] = intervals
        d["active_intervals"] = intervals
        d["presence_pct"] = _clean_num(d.get("confidence"), 85.0)
        d["confidence"] = d["presence_pct"]
        d["frequency_band"] = d.get("frequency_range")
        instruments.append(d)

    cursor.execute("SELECT * FROM platform_matches WHERE analysis_id = ?", (analysis_id,))
    platforms = []
    for r in cursor.fetchall():
        d = dict(r)
        d["popularity_stats"] = json.loads(d.get("details_json") or "{}")
        d["url"] = d.get("direct_url")
        d["confidence"] = _clean_num(d.get("match_confidence"), 95.0)
        d["artwork"] = d.get("artwork_url")
        platforms.append(d)

    cursor.execute("SELECT * FROM collected_reviews WHERE analysis_id = ? ORDER BY id DESC", (analysis_id,))
    reviews = []
    for r in cursor.fetchall():
        d = dict(r)
        d["url"] = d.get("source_url")
        d["source"] = d.get("platform")
        d["source_platform"] = d.get("platform")
        d["created_at"] = d.get("publication_date")
        reviews.append(d)

    cursor.execute("SELECT * FROM sentiment_summaries WHERE analysis_id = ?", (analysis_id,))
    sent_row = cursor.fetchone()
    sent_summary = {}
    if sent_row:
        sent_summary = dict(sent_row)
        sent_summary["star_counts"] = {int(k): v for k, v in json.loads(sent_summary.get("star_counts_json") or "{}").items()}
        sent_summary["most_mentioned_instruments"] = json.loads(sent_summary.get("instruments_mentioned_json") or "[]")
        sent_summary["most_mentioned_elements"] = json.loads(sent_summary.get("elements_mentioned_json") or "[]")
        sent_summary["total_reviews_analyzed"] = sent_summary.get("total_reviews", 0)
        sent_summary["summary"] = sent_summary.get("audience_summary", "")

    extra = {}
    if row["extra_json"]:
        try:
            extra = json.loads(row["extra_json"])
        except Exception:
            extra = {}

    if extra.get("sentiment_summary_full"):
        sent_summary = extra["sentiment_summary_full"]

    res = dict(row)
    res.pop("extra_json", None)
    res["probabilities"] = json.loads(res.get("probabilities_json") or "{}")
    res["music_notes"] = extra.get("notes_list_full") or notes
    res["notes_list"] = res["music_notes"]
    res["chords"] = extra.get("chords_timeline_full") or chords
    res["chords_timeline"] = res["chords"]
    res["instruments"] = instruments
    res["detected_instruments"] = instruments
    res["platform_matches"] = platforms
    res["reviews"] = reviews
    res["all_reviews"] = reviews
    res["sentiment_summary"] = sent_summary
    res["timeline"] = extra.get("timeline", [])
    res["pitch_contour_samples"] = extra.get("pitch_contour_samples", [])
    res["polyphonic_pitch_profile"] = extra.get("polyphonic_pitch_profile", [])
    res["frequency_bands"] = extra.get("frequency_bands", {})
    res["acoustic_dna"] = extra.get("acoustic_dna", {})
    res["rms_energy"] = extra.get("rms_energy", 0.14)
    res["fingerprint"] = extra.get("fingerprint", "AFP-CUSTOM")
    res["engine_used"] = extra.get("engine_used", "AI Music Intelligence Engine")
    res["song_description"] = extra.get("song_description", "")
    res["audio_type"] = extra.get("audio_type", "Musical Recording")
    res["ai_insights"] = extra.get("ai_insights", {})
    res["platform_counts"] = extra.get("platform_counts", {})
    res["artwork_url"] = extra.get("artwork_url", "")
    res["artwork_source"] = extra.get("artwork_source", "Acoustic Cover")
    res["release_date"] = extra.get("release_date", "Digital Master")
    res["subgenre"] = extra.get("subgenre", "")
    res["youtube_url"] = extra.get("youtube_url", "")
    res["film_movie"] = extra.get("film_movie", "")
    res["composer"] = extra.get("composer", "")
    res["lyricist"] = extra.get("lyricist", "")
    res["starring"] = extra.get("starring", "")
    res["producer_label"] = extra.get("producer_label", "")
    res["language"] = extra.get("language", "")
    res["primary_artist"] = extra.get("primary_artist", res.get("artist", ""))
    res["featured_artists"] = extra.get("featured_artists", "")
    res["provider_comparison"] = extra.get("provider_comparison", [])
    res["provider_agreement"] = extra.get("provider_agreement", "")
    res["secondary_genres"] = extra.get("secondary_genres", [])
    res["genre_explanation"] = extra.get("genre_explanation", "")
    res["segment_label"] = extra.get("segment_label", "Full Track (100%)")
    res["beat_count"] = extra.get("beat_count", 0)
    res["beat_times"] = extra.get("beat_times", [])
    res["rhythm_stability_pct"] = extra.get("rhythm_stability_pct", 65.0)
    res["meter_estimate"] = extra.get("meter_estimate", "4/4 Standard Time")
    res["audio_lab"] = extra.get("audio_lab", {})
    sm = extra.get("structure_and_mood", {})
    if sm and sm.get("mood_version") != 2 and res["audio_lab"]:
        try:
            import numpy as _np
            from modules.music_analysis import MusicAnalysisModule
            lab = res["audio_lab"]
            rms_arr = _np.asarray(lab.get("rms_series") or [res.get("rms_energy", 0.14)], dtype=float)
            max_r = float(_np.max(rms_arr)) if len(rms_arr) > 0 and _np.max(rms_arr) > 0 else 1.0
            rel_r = rms_arr / max_r
            spread = float(_np.percentile(rel_r, 85) - _np.percentile(rel_r, 25)) if len(rel_r) >= 4 else 0.35
            p_samples = res.get("pitch_contour_samples") or []
            p_freqs = [float(p.get("frequency_hz", 0.0) or 0.0) for p in p_samples if (p.get("frequency_hz", 0.0) or 0.0) > 20.0]
            silent_cnt = sum(1 for p in p_samples if p.get("is_silent"))
            silent_ratio = silent_cnt / max(1, len(p_samples)) if p_samples else 0.0
            mood_upd = MusicAnalysisModule.get_instance().compute_mood_profile(
                bpm=float(res.get("bpm") or 120.0),
                rhythm_stab=float(res.get("rhythm_stability_pct") or 65.0) / 100.0,
                hpr=1.6,
                flatness=0.14,
                cent_mean=float(lab.get("centroid_mean_hz") or 1800.0),
                zcr_mean=float(lab.get("zcr_mean") or 0.075),
                crest_db=12.0,
                rms_mean=float(res.get("rms_energy") or float(_np.mean(rms_arr))),
                dynamic_spread=spread,
                silent_ratio=silent_ratio,
                pitch_std_hz=float(_np.std(p_freqs)) if len(p_freqs) > 2 else 110.0,
                is_major=("major" in str(res.get("key_signature") or "").lower()),
                genre_hint=f"{res.get('genre', '')} {res.get('subgenre', '')}"
            )
            sm["mood_version"] = 2
            sm["attributes"] = mood_upd["attributes"]
            sm["primary_mood"] = mood_upd["primary_mood"]
            sm["mood_scores"] = mood_upd["mood_scores"]
        except Exception:
            pass
    res["structure_and_mood"] = sm
    res["taxonomy_14k"] = extra.get("taxonomy_14k", {})
    res["instrument_sections"] = extra.get("instrument_sections", [])
    res["num_slices_evaluated"] = extra.get("num_slices_evaluated", len(extra.get("timeline", [])) or 1)

    conn.close()
    return res


def get_platform_matches_by_id(analysis_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM platform_matches WHERE analysis_id = ?", (analysis_id,))
    rows = cursor.fetchall()
    conn.close()
    res = []
    for r in rows:
        d = dict(r)
        d["popularity_stats"] = json.loads(d.get("details_json") or "{}")
        d["url"] = d.get("direct_url")
        d["confidence"] = _clean_num(d.get("match_confidence"), 95.0)
        d["artwork"] = d.get("artwork_url")
        res.append(d)
    return res


def get_reviews_by_id(analysis_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM collected_reviews WHERE analysis_id = ? ORDER BY id DESC", (analysis_id,))
    rows = cursor.fetchall()
    cursor.execute("SELECT * FROM sentiment_summaries WHERE analysis_id = ?", (analysis_id,))
    sent_row = cursor.fetchone()
    conn.close()

    reviews = []
    by_platform = {}
    counts = {}
    for r in rows:
        d = dict(r)
        d["url"] = d.get("source_url")
        d["source"] = d.get("platform")
        d["source_platform"] = d.get("platform")
        d["created_at"] = d.get("publication_date")
        p = d.get("platform") or "General"
        if p not in by_platform:
            by_platform[p] = []
            counts[p] = 0
        by_platform[p].append(d)
        counts[p] += 1
        reviews.append(d)

    summary = {}
    if sent_row:
        summary = dict(sent_row)
        summary["star_counts"] = {int(k): v for k, v in json.loads(summary.get("star_counts_json") or "{}").items()}
        summary["most_mentioned_instruments"] = json.loads(summary.get("instruments_mentioned_json") or "[]")
        summary["most_mentioned_elements"] = json.loads(summary.get("elements_mentioned_json") or "[]")

    return {
        "analysis_id": analysis_id,
        "total_reviews": len(reviews),
        "platform_counts": counts,
        "reviews_by_platform": by_platform,
        "all_reviews": reviews,
        "summary": summary
    }


def get_instruments_by_id(analysis_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM detected_instruments WHERE analysis_id = ? ORDER BY confidence DESC", (analysis_id,))
    rows = cursor.fetchall()
    conn.close()
    instruments = []
    for r in rows:
        d = dict(r)
        intervals = json.loads(d.get("intervals_json") or "[]")
        d["active_time_intervals"] = intervals
        d["active_intervals"] = intervals
        d["presence_pct"] = _clean_num(d.get("confidence"), 85.0)
        d["frequency_band"] = d.get("frequency_range")
        instruments.append(d)
    return {
        "analysis_id": analysis_id,
        "total_instruments": len(instruments),
        "instruments": instruments
    }


def get_music_notes_by_id(analysis_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM music_notes WHERE analysis_id = ? ORDER BY start_time ASC", (analysis_id,))
    notes = []
    for r in cursor.fetchall():
        d = dict(r)
        d["frequency_hz"] = _clean_num(d.get("frequency_hz"), 0.0)
        d["start_time"] = _clean_num(d.get("start_time"), 0.0)
        d["duration"] = _clean_num(d.get("duration"), 0.0)
        d["confidence"] = _clean_num(d.get("confidence"), 75.0)
        notes.append(d)

    cursor.execute("SELECT * FROM chords WHERE analysis_id = ? ORDER BY start_time ASC", (analysis_id,))
    chords = []
    for r in cursor.fetchall():
        d = dict(r)
        d["start_time"] = _clean_num(d.get("start_time"), 0.0)
        d["end_time"] = _clean_num(d.get("end_time"), 0.0)
        d["duration"] = _clean_num(d.get("duration"), 0.0)
        d["confidence"] = _clean_num(d.get("confidence"), 80.0)
        chords.append(d)
    cursor.execute("SELECT key_signature, scale, bpm FROM analyses WHERE id = ?", (analysis_id,))
    row = cursor.fetchone()
    conn.close()

    return {
        "analysis_id": analysis_id,
        "key_signature": row["key_signature"] if row else "Unknown",
        "scale": row["scale"] if row else "Unknown",
        "bpm": row["bpm"] if row else 120.0,
        "total_notes": len(notes),
        "notes": notes,
        "chord_progression": chords
    }

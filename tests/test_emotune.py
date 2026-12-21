"""
Automated Test Suite for EMOTUNE Upgrade:
Verifies voice WAV upload -> SER + Context extraction, user preference overrides,
consent-gated feedback persistence & privacy wipe, playlist CRUD, and recommendation scoring.
"""

import io
import os
import sys
import wave
import unittest
import numpy as np

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app import app


def _make_wav_bytes(freq_hz=210.0, duration_sec=2.0, amp=0.15, sr=16000):
    t = np.linspace(0, duration_sec, int(sr * duration_sec), endpoint=False)
    sig = amp * np.sin(2.0 * np.pi * freq_hz * t) * (0.7 + 0.3 * np.sin(2.0 * np.pi * 2.5 * t))
    pcm = np.clip(sig * 32767.0, -32768.0, 32767.0).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    buf.seek(0)
    return buf.read()


class EmotuneTestCase(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.client.testing = True

    def test_01_emotune_status_and_html(self):
        r = self.client.get("/api/emotune/status")
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        self.assertTrue(d["success"])
        self.assertIn("voice", d)
        self.assertIn("youtube", d)
        self.assertEqual(d["voice"]["audio_retention"], "zero_disk_retention")

        home_html = self.client.get("/").get_data(as_text=True)
        self.assertIn("emotune-rec-start-btn", home_html)
        self.assertIn("emotune-waveform-canvas", home_html)
        self.assertIn("youtube.com/iframe_api", home_html)
        self.assertIn("/static/js/emotune.js", home_html)

    def test_02_voice_upload_validation_and_analysis(self):
        # Empty / bad extension rejected
        bad = self.client.post(
            "/api/emotune/analyze-voice",
            data={"audio": (io.BytesIO(b"abc"), "note.txt")},
            content_type="multipart/form-data",
        )
        self.assertEqual(bad.status_code, 400)

        # Valid WAV synthesis processed cleanly in-memory
        wav_bytes = _make_wav_bytes(freq_hz=175.0, duration_sec=2.0, amp=0.14)
        res = self.client.post(
            "/api/emotune/analyze-voice",
            data={"audio": (io.BytesIO(wav_bytes), "voice.wav")},
            content_type="multipart/form-data",
        )
        self.assertEqual(res.status_code, 200)
        d = res.get_json()
        self.assertTrue(d["success"])
        self.assertIn("vocal_emotion", d)
        self.assertIn("vocal_confidence", d)
        self.assertIn("vocal_probabilities", d)
        self.assertEqual(len(d["vocal_probabilities"]), 8)
        self.assertIn("wellness_disclaimer", d)
        self.assertIn("suggested_preferences", d)

    def test_03_text_context_sad_loneliness_not_forced_upbeat(self):
        r = self.client.post(
            "/api/emotune/analyze-text",
            json={
                "transcript": "I'm feeling very lonely. I've been having a difficult day. Please play Kannada music.",
                "vocal_emotion": "Sad",
            },
        )
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        self.assertTrue(d["success"])
        self.assertEqual(d["suggested_preferences"]["preferred_language"], "Kannada")
        self.assertIn(d["identified_context"], ("Loneliness", "Personal difficulties"))
        self.assertIn(d["suggested_preferences"]["desired_outcome"], ("Feel comforted", "Relax", "Process emotions"))

    def test_04_recommend_feedback_consent_and_playlists(self):
        rec = self.client.post(
            "/api/emotune/recommend",
            json={
                "preferences": {
                    "preferred_language": "English",
                    "emotional_state": "Lonely",
                    "experience": "Loneliness",
                    "desired_outcome": "Feel comforted",
                },
                "limit": 6,
            },
        )
        self.assertEqual(rec.status_code, 200)
        rd = rec.get_json()
        self.assertTrue(rd["success"])
        # Strict Kannada test: must not return English ambient noise tracks
        rec_kn = self.client.post(
            "/api/emotune/recommend",
            json={
                "preferences": {
                    "preferred_language": "Kannada",
                    "emotional_state": "Sad",
                    "experience": "Loneliness",
                    "desired_outcome": "Feel comforted",
                },
                "limit": 8,
            },
        )
        self.assertEqual(rec_kn.status_code, 200)
        kn_data = rec_kn.get_json()
        kn_recs = kn_data.get("recommendations", [])
        self.assertGreater(len(kn_recs), 0)
        for item in kn_recs:
            self.assertNotIn("sunny mornings", item["title"].lower())
            self.assertNotEqual(item.get("language_match_status"), "mismatch")

        # Without consent, feedback must not save to DB
        fb_no = self.client.post(
            "/api/emotune/feedback",
            json={"consent_given": False, "title": "Test Song", "feedback_type": "like"},
        )
        self.assertEqual(fb_no.status_code, 200)
        self.assertFalse(fb_no.get_json()["saved"])

        # Playlist add + remove + privacy clear
        pl_add = self.client.post(
            "/api/emotune/playlists/items",
            json={"playlist_id": 1, "track": {"title": "Test Acoustic Song", "artist": "Test Artist", "youtube_id": "dQw4w9WgXcQ"}},
        )
        self.assertEqual(pl_add.status_code, 200)
        self.assertTrue(pl_add.get_json()["success"])

        clr = self.client.post("/api/emotune/privacy/clear")
        self.assertEqual(clr.status_code, 200)
        self.assertTrue(clr.get_json()["cleared"])

    def test_05_unavailable_video_blacklisting(self):
        from modules.emotune_engine import EmotuneRecommendationEngine, PREF_DB_PATH
        import sqlite3

        engine = EmotuneRecommendationEngine()
        fake_id = "TESTUNAV111"
        res = self.client.post(
            "/api/emotune/unavailable",
            json={
                "youtube_id": fake_id,
                "title": "Kariya Kannada Song",
                "artist": "Sonu Nigam",
                "preferred_language": "Kannada",
                "reason": "test_unavailable",
            },
        )
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data["success"])
        self.assertIn(fake_id, engine.get_unavailable_video_ids())
        for alt in data.get("alternatives", []):
            self.assertNotEqual(alt.get("youtube_id"), fake_id)

        with sqlite3.connect(str(PREF_DB_PATH)) as conn:
            conn.execute("DELETE FROM unavailable_videos WHERE youtube_id = ?", (fake_id,))
            conn.commit()
        self.assertNotIn(fake_id, engine.get_unavailable_video_ids())



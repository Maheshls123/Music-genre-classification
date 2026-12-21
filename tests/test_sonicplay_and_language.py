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


def make_harmonic_music_wav(duration_sec=3.0, sr=16000, freq=220.0):
    t = np.linspace(0, duration_sec, int(sr * duration_sec), endpoint=False)
    sig = (
        0.35 * np.sin(2 * np.pi * freq * t)
        + 0.22 * np.sin(2 * np.pi * freq * 1.25 * t)
        + 0.18 * np.sin(2 * np.pi * freq * 1.5 * t)
    )
    # Add rhythmic pulse at 120 BPM (2 Hz)
    env = 0.55 + 0.45 * np.maximum(0.0, np.sin(2 * np.pi * 2.0 * t))
    pcm = np.clip(sig * env * 22000.0, -32768.0, 32767.0).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


def make_silent_wav(duration_sec=1.5, sr=16000):
    pcm = np.zeros(int(sr * duration_sec), dtype=np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


class SonicPlayAndLanguageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.config["TESTING"] = True
        cls.client = app.test_client()

    def test_01_sonicplay_status_and_html(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        html = r.get_data(as_text=True)
        self.assertIn("page-sonicplay", html)
        self.assertIn("HEY SONICPLAY", html)
        self.assertIn("/static/js/sonicplay.js", html)

        st = self.client.get("/api/sonicplay/status")
        self.assertEqual(st.status_code, 200)
        d = st.get_json()
        self.assertTrue(d["success"])
        self.assertEqual(d["capabilities"]["wake_word"]["phrase"], "HEY SONICPLAY")

    def test_02_sonicplay_rejects_empty_and_analyzes_music(self):
        silent_wav = make_silent_wav()
        bad = self.client.post(
            "/api/sonicplay/analyze",
            data={"audio": (io.BytesIO(silent_wav), "silent.wav")},
            content_type="multipart/form-data",
        )
        self.assertEqual(bad.status_code, 400)

        gtzan_sample = os.path.join(PROJECT_ROOT, "dataset", "GTZAN", "genres_original", "classical", "classical.00085.wav")
        if os.path.isfile(gtzan_sample):
            with open(gtzan_sample, "rb") as f:
                wav_bytes = f.read()
            fname = "classical.00085.wav"
        else:
            wav_bytes = make_harmonic_music_wav()
            fname = "harmonic.wav"

        ok = self.client.post(
            "/api/sonicplay/analyze",
            data={"audio": (io.BytesIO(wav_bytes), fname), "trigger_source": "wake_word"},
            content_type="multipart/form-data",
        )
        self.assertEqual(ok.status_code, 200)
        res = ok.get_json()
        self.assertTrue(res["success"])
        self.assertIn("genre", res)
        self.assertIn("mood", res)
        self.assertIn("tempo_rhythm", res)
        self.assertIn("instruments", res)
        self.assertIn("vocals", res)
        self.assertGreater(len(res["instruments"]), 0)

    def test_03_all_requested_language_and_specific_song_accuracy(self):
        # Requesting Kannada must NOT mix 2 Kannada tracks with 10 other-language tracks
        rec_kn = self.client.post(
            "/api/emotune/recommend",
            json={
                "preferences": {
                    "preferred_language": "Kannada",
                    "emotional_state": "Happy",
                    "experience": "General relaxation",
                    "desired_outcome": "Feel happier",
                },
                "limit": 10,
            },
        )
        self.assertEqual(rec_kn.status_code, 200)
        kn_items = rec_kn.get_json().get("recommendations", [])
        self.assertGreaterEqual(len(kn_items), 4)
        for item in kn_items:
            self.assertEqual(
                item.get("language_match_status"),
                "match",
                f"Expected strict Kannada match, got {item.get('language_match_status')} for {item.get('title')}",
            )

        # Asking for a specific song via voice transcript must return that exact song first
        rec_specific = self.client.post(
            "/api/emotune/recommend",
            json={
                "preferences": {
                    "preferred_language": "Kannada",
                    "emotional_state": "Calm",
                    "experience": "General relaxation",
                    "desired_outcome": "Relax",
                },
                "voice_analysis": {"transcript": "play Belageddu Kannada song"},
                "limit": 8,
            },
        )
        self.assertEqual(rec_specific.status_code, 200)
        sd = rec_specific.get_json()
        pick = sd.get("auto_pick") or {}
        self.assertIn("belageddu", f"{pick.get('title', '')} {pick.get('artist', '')}".lower())

        # Direct song search endpoint must find exact YouTube/JioSaavn match cleanly
        sr = self.client.get("/api/songs/search?q=Belageddu+Kannada&limit=10")
        self.assertEqual(sr.status_code, 200)
        s_items = sr.get_json().get("results", [])
        self.assertGreater(len(s_items), 0)
        self.assertIn("belageddu", f"{s_items[0].get('title', '')}".lower())

    def test_04_direct_youtube_url_embed_and_live_browse(self):
        html = self.client.get("/").get_data(as_text=True)
        self.assertIn("yt-universal-theater", html)
        self.assertIn("header-yt-search-input", html)

        # Direct YouTube link resolution
        url_res = self.client.get("/api/songs/search?q=https://www.youtube.com/watch?v=M7lc1UVf-VE&limit=6")
        self.assertEqual(url_res.status_code, 200)
        ud = url_res.get_json()
        self.assertEqual(ud.get("direct_video_id"), "M7lc1UVf-VE")
        self.assertEqual(ud["results"][0]["youtube_id"], "M7lc1UVf-VE")

        # Empty browse mode fetches live YouTube shelves for target language
        br = self.client.get("/api/songs/search?q=&language=Kannada&page=2&limit=10")
        self.assertEqual(br.status_code, 200)
        bd = br.get_json()
        self.assertTrue(bd["success"])
        self.assertGreaterEqual(len(bd.get("results", [])), 3)

    def test_05_embeddable_youtube_verification(self):
        from integrations.web_intel import verify_youtube_embeddable, verify_youtube_embeddable_batch
        ok_chk = verify_youtube_embeddable("M7lc1UVf-VE", referer="http://localhost:5000/")
        self.assertTrue(ok_chk["embeddable"])
        self.assertEqual(ok_chk["status"], "OK")

        bad_chk = verify_youtube_embeddable("0bapipMS7hg", referer="http://localhost:5000/")
        self.assertFalse(bad_chk["embeddable"])

        kept, rejected = verify_youtube_embeddable_batch([
            {"youtube_id": "M7lc1UVf-VE", "title": "Embeddable Test"},
            {"youtube_id": "0bapipMS7hg", "title": "Restricted Video"},
        ], referer="http://localhost:5000/")
        self.assertEqual([k["youtube_id"] for k in kept], ["M7lc1UVf-VE"])
        self.assertIn("0bapipMS7hg", rejected)


if __name__ == "__main__":
    unittest.main()

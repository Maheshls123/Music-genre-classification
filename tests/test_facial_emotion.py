import base64
import io
import os
import sys
import unittest
import numpy as np
from PIL import Image

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app import app


def make_test_png_b64(w=160, h=160):
    arr = np.full((h, w, 3), 140, dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


class FacialEmotionAndStudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.config["TESTING"] = True
        cls.client = app.test_client()

    def test_01_html_and_facial_status(self):
        html = self.client.get("/").get_data(as_text=True)
        for token in (
            "page-emotion-studio",
            "page-settings",
            "player-shuffle-btn",
            "player-repeat-btn",
            "player-fav-btn",
            "/static/js/emotion_studio.js",
        ):
            self.assertIn(token, html)

        st = self.client.get("/api/facial/status")
        self.assertEqual(st.status_code, 200)
        caps = st.get_json()["capabilities"]
        self.assertTrue(caps["fer_model_ready"])
        self.assertIn("MediaPipe BlazeFace", caps["face_detector"])
        self.assertIn("OpenCV Haar Cascade", caps["face_detector"])
        self.assertEqual(
            caps["supported_emotions"],
            ["Happy", "Sad", "Angry", "Fearful", "Disgusted", "Surprised", "Neutral"],
        )

    def test_02_facial_analyze_honest_no_face_and_fer_forward(self):
        bad = self.client.post("/api/facial/analyze", json={})
        self.assertEqual(bad.status_code, 400)

        blank_b64 = make_test_png_b64()
        res = self.client.post("/api/facial/analyze", json={"image": blank_b64})
        self.assertEqual(res.status_code, 200)
        d = res.get_json()
        self.assertTrue(d["success"])
        self.assertFalse(d["face_detected"])

        # Direct FER-2013 model forward pass verification on fallback mode
        from services.facial_emotion_service import FacialEmotionService
        fwd = FacialEmotionService.get_instance().analyze_frame(
            image_b64=blank_b64, allow_full_frame_fallback=True
        )
        self.assertIn(fwd["detected_emotion"], ["Happy", "Sad", "Angry", "Fearful", "Disgusted", "Surprised", "Neutral"])
        self.assertAlmostEqual(sum(fwd["probabilities"].values()), 100.0, delta=1.5)

    def test_03_match_vs_change_mood_and_non_repeating(self):
        r_match = self.client.post(
            "/api/facial/recommend",
            json={
                "detected_emotion": "Sad",
                "mode": "match",
                "preferred_language": "English",
                "genre_hint": "Acoustic",
                "limit": 6,
            },
        )
        self.assertEqual(r_match.status_code, 200)
        dm = r_match.get_json()
        self.assertTrue(dm["success"])
        self.assertEqual(dm["facial_emotion"], "Sad")
        self.assertLessEqual(dm["mapped_profile"]["target_energy"], 0.45)

        first_vid = (dm["recommendations"][0] or {}).get("youtube_id") if dm.get("recommendations") else ""
        r_change = self.client.post(
            "/api/facial/recommend",
            json={
                "detected_emotion": "Sad",
                "mode": "change",
                "target_mood": "Cheerful & Upbeat",
                "preferred_language": "English",
                "exclude_ids": [first_vid] if first_vid else [],
                "limit": 6,
            },
        )
        self.assertEqual(r_change.status_code, 200)
        dc = r_change.get_json()
        self.assertGreater(dc["mapped_profile"]["target_energy"], 0.60)
        if first_vid:
            for item in dc.get("recommendations", []):
                self.assertNotEqual(item.get("youtube_id"), first_vid)

    def test_04_favorites_history_consent_sessions_and_preferences(self):
        # Consent-gated facial session
        s_no = self.client.post(
            "/api/facial/sessions",
            json={"consent_given": False, "detected_emotion": "Happy", "confidence_pct": 88.2},
        )
        self.assertFalse(s_no.get_json()["saved"])

        # Favorites add + list + remove
        fav_add = self.client.post(
            "/api/favorites",
            json={"track": {"title": "Test Favorite Song", "artist": "Test Artist", "youtube_id": "M7lc1UVf-VE"}},
        )
        self.assertEqual(fav_add.status_code, 200)
        self.assertTrue(any(f["title"] == "Test Favorite Song" for f in fav_add.get_json()["favorites"]))

        fav_del = self.client.delete("/api/favorites", json={"youtube_id": "M7lc1UVf-VE"})
        self.assertEqual(fav_del.status_code, 200)
        self.assertFalse(any(f.get("youtube_id") == "M7lc1UVf-VE" for f in fav_del.get_json()["favorites"]))

        # Listening history
        lh = self.client.post(
            "/api/listening-history",
            json={"track": {"title": "Test History Track", "artist": "Artist", "emotion_context": "Happy"}},
        )
        self.assertEqual(lh.status_code, 200)
        self.assertTrue(any(h["title"] == "Test History Track" for h in lh.get_json()["history"]))

        # Preferences round-trip (theme)
        pr = self.client.post("/api/preferences", json={"theme": "light", "preferred_language": "Kannada"})
        self.assertEqual(pr.status_code, 200)
        self.assertEqual(pr.get_json()["preferences"]["theme"], "light")
        self.client.post("/api/preferences", json={"theme": "dark"})

        # Clean test listening history row via privacy clear
        self.client.post("/api/emotune/privacy/clear")


if __name__ == "__main__":
    unittest.main()

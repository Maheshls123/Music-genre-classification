"""
Multi-Platform Review & Public Audience Discussion Collection Module
Fetches REAL listener comments from live websites (YouTube comments via web_intel)
and combines them with real user-submitted reviews stored in reviews.db.
Zero predefined, hardcoded, or LLM-invented reviews are ever used.
"""

import logging
from modules.sentiment_analysis import SentimentAnalysisModule
from database.reviews_manager import get_song_reviews

logger = logging.getLogger("ReviewCollection")


class ReviewCollectionModule:
    _instance = None

    def __init__(self):
        self.sentiment_mod = SentimentAnalysisModule.get_instance()

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def collect_reviews_for_song(
        self,
        song_title,
        artist="Featured Artist",
        genre="Music",
        is_commercial=True,
        web_intel=None,
        song_id=None
    ):
        """
        Collects strictly real reviews:
        1. Real public listener comments fetched live from matching YouTube videos.
        2. Real user reviews submitted on this website (stored in reviews.db).
        Never creates predefined/template reviews.
        """
        if not is_commercial or "spoken voice" in str(artist).lower() or "ambient" in str(artist).lower():
            return {
                "total_reviews": 0,
                "is_commercial": False,
                "status_message": "Non-commercial / spoken recording; commercial listener reviews omitted.",
                "reviews_by_platform": {},
                "all_reviews": [],
                "platform_counts": {}
            }

        collected = []

        # 1. Real live reviews & comments fetched from YouTube, Google News/Search, CritiqueBrainz & Wikipedia Critics
        real_web_reviews = (web_intel or {}).get("real_reviews", [])
        for r in real_web_reviews:
            txt = (r.get("review_text") or "").strip()
            if not txt:
                continue
            explicit_rating = r.get("rating")
            sent = self.sentiment_mod.analyze_review_sentiment(txt, star_rating=explicit_rating)
            src_plat = r.get("source_platform", "YouTube")
            collected.append({
                "username": r.get("username") or "@Listener",
                "rating": int(explicit_rating) if explicit_rating is not None else sent["estimated_rating"],
                "review_text": txt,
                "source_platform": src_plat,
                "source": r.get("source", src_plat),
                "source_url": r.get("source_url") or r.get("url") or "",
                "url": r.get("url") or r.get("source_url") or "",
                "sentiment_label": sent["label"],
                "publication_date": r.get("publication_date") or f"{src_plat} Review",
                "created_at": r.get("created_at") or f"{src_plat} Review"
            })

        # 2. Real user-submitted reviews on this website
        try:
            db_reviews = get_song_reviews(song_id or song_title, song_title=song_title)
            for dr in db_reviews:
                collected.append({
                    "username": dr.get("username", "Verified Listener"),
                    "rating": int(dr.get("rating", 5)),
                    "review_text": dr.get("review_text", "").strip(),
                    "source_platform": dr.get("source", "Verified Listener"),
                    "source": dr.get("source", "Verified Listener"),
                    "source_url": "",
                    "url": "",
                    "sentiment_label": dr.get("sentiment_label", "positive"),
                    "publication_date": dr.get("created_at", ""),
                    "created_at": dr.get("created_at", "")
                })
        except Exception as e:
            logger.warning(f"Failed loading DB user reviews: {e}")

        # Deduplicate strictly by normalized review text
        seen_texts = set()
        unique_reviews = []
        for r in collected:
            clean_txt = r["review_text"].strip().lower()
            if clean_txt and clean_txt not in seen_texts:
                seen_texts.add(clean_txt)
                unique_reviews.append(r)

        reviews_by_platform = {}
        platform_counts = {}
        for r in unique_reviews:
            plat = r["source_platform"]
            if plat not in reviews_by_platform:
                reviews_by_platform[plat] = []
                platform_counts[plat] = 0
            reviews_by_platform[plat].append(r)
            platform_counts[plat] += 1

        if unique_reviews:
            status_msg = f"Fetched {len(unique_reviews)} real listener reviews across {len(platform_counts)} source(s)."
        else:
            status_msg = "No real public listener reviews found online for this track yet. Submit a review below!"

        return {
            "total_reviews": len(unique_reviews),
            "is_commercial": True,
            "status_message": status_msg,
            "platform_counts": platform_counts,
            "reviews_by_platform": reviews_by_platform,
            "all_reviews": unique_reviews
        }

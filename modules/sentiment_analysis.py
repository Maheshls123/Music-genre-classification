"""
Natural Language Processing (NLP) & Social Sentiment Analysis Module
Computes genuine sentiment polarity from real listener review text,
extracts mentioned instruments and musical elements, and builds
ratings histograms and platform comparisons.
"""

import re
from collections import Counter
import logging

logger = logging.getLogger("SentimentAnalysis")

INSTRUMENT_KEYWORDS = [
    "guitar", "bass", "piano", "keyboard", "synthesizer", "synth", "violin", "cello",
    "flute", "saxophone", "sax", "trumpet", "brass", "drums", "snare", "kick", "808",
    "percussion", "tabla", "mridangam", "dhol", "sitar", "veena", "strings", "woodwinds",
    "timpani", "vocals", "voice", "bassoon", "orchestra"
]

ELEMENT_KEYWORDS = [
    "tempo", "melody", "harmony", "rhythm", "crescendo", "accelerando", "drop",
    "chorus", "verse", "vocals", "arrangement", "production", "mix", "mastering",
    "dynamics", "beat", "bassline", "riff", "solo", "climax", "groove", "vibe",
    "phrasing", "tone", "timbre", "instrumental", "soundtrack", "soothing"
]

POSITIVE_LEXICON = {
    "masterpiece", "perfection", "perfect", "love", "loved", "loving", "amazing", "great",
    "chill", "fire", "electrifying", "obsessed", "epic", "brilliant", "soothing", "ethereal",
    "phenomenal", "banger", "legendary", "underrated", "flawless", "classic", "soars",
    "standout", "clean", "effortlessly", "crisp", "warmth", "solid", "strong", "unmistakable",
    "awesome", "beautiful", "wow", "super", "superb", "best", "good", "nice", "cool",
    "favorite", "favourite", "goosebumps", "chills", "genius", "peaceful", "relaxing",
    "thank", "thanks", "thankyou", "goat", "incredible", "fantastic", "wonderful", "happy",
    "enjoy", "enjoyed", "timeless", "iconic", "better", "melodious", "divine", "heavenly"
}

NEGATIVE_LEXICON = {
    "flat", "muffled", "repetitive", "cheap", "drags", "abrupt", "poor", "bored",
    "boring", "overrated", "annoying", "muddy", "harsh", "disappointing", "bad", "worst",
    "hate", "hated", "trash", "garbage", "awful", "terrible", "sadly", "strike",
    "copyright", "ruined", "cringe", "skip", "mid", "mediocre", "noise", "noisy",
    "weak", "terribly", "uninspired", "painful", "dislike"
}

NEGATIONS = {"not", "never", "no", "dont", "don't", "doesnt", "doesn't", "didnt", "didn't", "isnt", "isn't", "cant", "can't"}


class SentimentAnalysisModule:
    _instance = None

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def analyze_review_sentiment(self, text, star_rating=None):
        """
        Scores real text polarity (with emoji & negation support).
        When star_rating is None (e.g. live YouTube comments), derives both sentiment label and
        an estimated 1-5 star rating strictly from the review content.
        """
        if not text:
            return {"label": "neutral", "score": 0.0, "estimated_rating": 3}

        words = re.findall(r"[a-z']+", text.lower())
        pos_hits = 0.0
        neg_hits = 0.0

        for i, w in enumerate(words):
            is_negated = any(words[j] in NEGATIONS for j in range(max(0, i - 2), i))
            if w in POSITIVE_LEXICON:
                if is_negated:
                    neg_hits += 1.0
                else:
                    pos_hits += 1.0
            elif w in NEGATIVE_LEXICON:
                if is_negated:
                    pos_hits += 0.6
                else:
                    neg_hits += 1.1

        # Emoji signals
        for ch in ("❤️", "❤", "🔥", "👏", "😍", "🎵", "🎶", "👍", "✨", "🙌", "💯"):
            if ch in text:
                pos_hits += 0.8
        for ch in ("👎", "💩", "😡", "🤮"):
            if ch in text:
                neg_hits += 1.0

        if pos_hits + neg_hits > 0:
            text_score = (pos_hits - neg_hits) / (pos_hits + neg_hits)
        else:
            text_score = 0.0

        if star_rating is not None:
            rating_score = (float(star_rating) - 3.0) / 2.0
            composite = 0.55 * text_score + 0.45 * rating_score
        else:
            composite = text_score

        if composite >= 0.15:
            label = "positive"
        elif composite <= -0.15:
            label = "negative"
        else:
            label = "neutral"

        if composite >= 0.50:
            est_rating = 5
        elif composite >= 0.15:
            est_rating = 4
        elif composite > -0.15:
            est_rating = 3
        elif composite > -0.55:
            est_rating = 2
        else:
            est_rating = 1

        return {
            "label": label,
            "score": round(float(composite), 2),
            "estimated_rating": est_rating
        }

    def compute_aggregate_sentiment(self, reviews, song_title="This Song"):
        if not reviews or len(reviews) == 0:
            return {
                "total_reviews": 0,
                "total_reviews_analyzed": 0,
                "average_rating": 0.0,
                "positive_pct": 0.0,
                "neutral_pct": 0.0,
                "negative_pct": 0.0,
                "overall_sentiment": "No Public Reviews Found",
                "star_counts": {5: 0, 4: 0, 3: 0, 2: 0, 1: 0},
                "platform_ratings": {},
                "emotional_breakdown": {},
                "mentioned_instruments": [],
                "mentioned_elements": [],
                "most_mentioned_instruments": [],
                "most_mentioned_elements": [],
                "positive_highlights": [],
                "common_criticisms": [],
                "summary": f"No live public reviews were found online for '{song_title}'. Submit a real listener review below!",
                "audience_summary": f"No live public reviews were found online for '{song_title}'. Submit a real listener review below!"
            }

        total = len(reviews)
        star_counts = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
        label_counts = {"positive": 0, "neutral": 0, "negative": 0}
        ratings_sum = 0.0
        platform_groups = {}

        all_words = []
        positive_quotes = []
        criticism_quotes = []

        for r in reviews:
            txt = r.get("review_text", "")
            raw_rating = r.get("rating")
            sent = self.analyze_review_sentiment(txt, star_rating=raw_rating)

            r_rating = max(1, min(5, int(raw_rating if raw_rating is not None else sent["estimated_rating"])))
            r["rating"] = r_rating
            star_counts[r_rating] += 1
            ratings_sum += r_rating

            label = sent["label"]
            label_counts[label] += 1
            r["sentiment_label"] = label

            plat = r.get("source_platform") or r.get("source") or "YouTube"
            if plat not in platform_groups:
                platform_groups[plat] = {"ratings": [], "count": 0}
            platform_groups[plat]["ratings"].append(r_rating)
            platform_groups[plat]["count"] += 1

            words = re.findall(r'\b[a-z0-9_]+\b', txt.lower())
            all_words.extend(words)

            if label == "positive" and len(positive_quotes) < 3:
                positive_quotes.append(txt)
            elif label == "negative" and len(criticism_quotes) < 3:
                criticism_quotes.append(txt)

        avg_rating = round(ratings_sum / total, 1)
        pos_pct = round((label_counts["positive"] / total) * 100.0, 1)
        neu_pct = round((label_counts["neutral"] / total) * 100.0, 1)
        neg_pct = round((label_counts["negative"] / total) * 100.0, 1)

        platform_ratings = {
            plat: {
                "avg_rating": round(sum(vals["ratings"]) / len(vals["ratings"]), 2),
                "count": vals["count"]
            }
            for plat, vals in platform_groups.items()
        }

        word_counter = Counter(all_words)
        inst_mentions = [
            {"instrument": inst.capitalize(), "count": word_counter[inst]}
            for inst in INSTRUMENT_KEYWORDS if word_counter[inst] > 0
        ]
        inst_mentions.sort(key=lambda x: x["count"], reverse=True)

        elem_mentions = [
            {"element": elem.capitalize(), "count": word_counter[elem]}
            for elem in ELEMENT_KEYWORDS if word_counter[elem] > 0
        ]
        elem_mentions.sort(key=lambda x: x["count"], reverse=True)

        emotional_breakdown = {
            "Positive Listener Reaction": int(round(pos_pct)),
            "Neutral / Commentary": int(round(neu_pct)),
            "Critical / Mixed": int(round(neg_pct))
        }

        if pos_pct >= 70.0:
            overall_sentiment = "Overwhelmingly Positive & Enthusiastic"
        elif pos_pct >= 50.0:
            overall_sentiment = "Predominantly Favorable & Appreciative"
        elif neg_pct >= 40.0:
            overall_sentiment = "Critical / Polarized Reception"
        else:
            overall_sentiment = "Balanced & Mixed Listener Discussion"

        summary = (
            f"Aggregated {total} real listener comments and reviews for '{song_title}': "
            f"{overall_sentiment.lower()} with an estimated {avg_rating} / 5.0 stars "
            f"({pos_pct}% positive, {neu_pct}% neutral, {neg_pct}% negative)."
        )

        return {
            "total_reviews": total,
            "total_reviews_analyzed": total,
            "average_rating": avg_rating,
            "positive_pct": pos_pct,
            "neutral_pct": neu_pct,
            "negative_pct": neg_pct,
            "overall_sentiment": overall_sentiment,
            "star_counts": star_counts,
            "platform_ratings": platform_ratings,
            "emotional_breakdown": emotional_breakdown,
            "mentioned_instruments": [m["instrument"] for m in inst_mentions[:6]],
            "mentioned_elements": [m["element"] for m in elem_mentions[:6]],
            "most_mentioned_instruments": inst_mentions[:5],
            "most_mentioned_elements": elem_mentions[:5],
            "positive_highlights": positive_quotes,
            "common_criticisms": criticism_quotes,
            "summary": summary,
            "audience_summary": summary
        }

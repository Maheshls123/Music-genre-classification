"""
SQLite Reviews Database Manager
Stores ONLY real user-submitted reviews submitted through the website.
Zero predefined or hardcoded template reviews are seeded or generated.
"""

import os
import sqlite3
from datetime import datetime

DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "reviews.db"))


def get_connection():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_reviews_db():
    conn = get_connection()
    with conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS song_reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                song_id TEXT NOT NULL,
                song_title TEXT NOT NULL,
                username TEXT NOT NULL,
                rating INTEGER NOT NULL,
                review_text TEXT NOT NULL,
                sentiment_label TEXT NOT NULL,
                sentiment_score REAL NOT NULL,
                source TEXT DEFAULT 'Verified Listener',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        # Purge any previously seeded / hardcoded non-user template rows
        conn.execute("""
            DELETE FROM song_reviews
            WHERE source NOT IN ('User Submission', 'Verified Listener')
        """)
    conn.close()


def add_user_review(song_id, song_title, username, rating, review_text, source="Verified Listener"):
    from services.sentiment_service import SentimentService
    sent_svc = SentimentService.get_instance()
    sent = sent_svc.analyze_sentiment(review_text, rating=rating)

    conn = get_connection()
    with conn:
        cursor = conn.execute("""
            INSERT INTO song_reviews (
                song_id, song_title, username, rating, review_text,
                sentiment_label, sentiment_score, source, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            song_id,
            song_title,
            username,
            rating,
            review_text,
            sent["label"],
            sent["score"],
            source,
            datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ))
        entry_id = cursor.lastrowid
    conn.close()
    return entry_id, sent


def get_song_reviews(song_id_or_title, song_title=None, artist=None, genre=None):
    """
    Returns ONLY real user-submitted reviews stored in SQLite for this song.
    """
    conn = get_connection()
    cursor = conn.cursor()

    query_key = str(song_id_or_title).strip()
    title_key = str(song_title or song_id_or_title).strip()

    cursor.execute("""
        SELECT * FROM song_reviews
        WHERE (song_id = ? OR LOWER(song_title) = LOWER(?))
          AND source IN ('User Submission', 'Verified Listener')
        ORDER BY id DESC
    """, (query_key, title_key))
    rows = cursor.fetchall()

    results = []
    for r in rows:
        results.append({
            "id": r["id"],
            "song_id": r["song_id"],
            "song_title": r["song_title"],
            "username": r["username"],
            "rating": r["rating"],
            "review_text": r["review_text"],
            "sentiment_label": r["sentiment_label"],
            "sentiment_score": round(r["sentiment_score"], 2),
            "source": r["source"],
            "source_platform": r["source"],
            "created_at": r["created_at"],
            "publication_date": r["created_at"]
        })
    conn.close()
    return results


if __name__ == "__main__":
    init_reviews_db()
    print("Reviews database initialized cleanly (zero predefined templates).")

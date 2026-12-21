"""
SQLite Database Manager for Music Genre Classification Analysis History
Tracks uploaded songs, predicted genres, confidence scores, and timestamps.
"""

import os
import sqlite3
import json
from datetime import datetime

DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "history.db"))

def get_connection():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_connection()
    with conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS analysis_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                file_url TEXT NOT NULL,
                predicted_genre TEXT NOT NULL,
                confidence REAL NOT NULL,
                probabilities TEXT NOT NULL,
                spectrogram_url TEXT NOT NULL,
                duration REAL NOT NULL,
                sample_rate INTEGER NOT NULL,
                bpm REAL DEFAULT 120.0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
    conn.close()

def add_history(filename, file_url, predicted_genre, confidence, probabilities,
                spectrogram_url, duration, sample_rate, bpm=120.0):
    conn = get_connection()
    with conn:
        cursor = conn.execute("""
            INSERT INTO analysis_history (
                filename, file_url, predicted_genre, confidence, probabilities,
                spectrogram_url, duration, sample_rate, bpm, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            filename,
            file_url,
            predicted_genre,
            confidence,
            json.dumps(probabilities),
            spectrogram_url,
            duration,
            sample_rate,
            bpm,
            datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ))
        entry_id = cursor.lastrowid
    conn.close()
    return entry_id

def get_all_history(limit=50):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT * FROM analysis_history ORDER BY id DESC LIMIT ?
    """, (limit,))
    rows = cursor.fetchall()
    results = []
    for r in rows:
        results.append({
            "id": r["id"],
            "filename": r["filename"],
            "file_url": r["file_url"],
            "predicted_genre": r["predicted_genre"],
            "confidence": round(r["confidence"], 2),
            "probabilities": json.loads(r["probabilities"]) if r["probabilities"] else {},
            "spectrogram_url": r["spectrogram_url"],
            "duration": round(r["duration"], 2),
            "sample_rate": r["sample_rate"],
            "bpm": round(r["bpm"], 1) if r["bpm"] else 120.0,
            "created_at": r["created_at"]
        })
    conn.close()
    return results

def update_history(entry_id, predicted_genre, confidence, probabilities, spectrogram_url=None):
    conn = get_connection()
    with conn:
        if spectrogram_url:
            cursor = conn.execute("""
                UPDATE analysis_history 
                SET predicted_genre = ?, confidence = ?, probabilities = ?, spectrogram_url = ?
                WHERE id = ?
            """, (predicted_genre, confidence, json.dumps(probabilities), spectrogram_url, entry_id))
        else:
            cursor = conn.execute("""
                UPDATE analysis_history 
                SET predicted_genre = ?, confidence = ?, probabilities = ?
                WHERE id = ?
            """, (predicted_genre, confidence, json.dumps(probabilities), entry_id))
        updated = cursor.rowcount > 0
    conn.close()
    return updated

def delete_history(entry_id):
    conn = get_connection()
    with conn:
        cursor = conn.execute("DELETE FROM analysis_history WHERE id = ?", (entry_id,))
        deleted = cursor.rowcount > 0
    conn.close()
    return deleted

if __name__ == "__main__":
    init_db()
    print("Database initialized successfully at:", DB_PATH)

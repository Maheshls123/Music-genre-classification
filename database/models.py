"""
Data Models & Schemas for Advanced AI Music Intelligence System
"""

from dataclasses import dataclass, asdict
from typing import List, Dict, Optional


@dataclass
class SongOverview:
    id: str
    filename: str
    file_hash: str
    duration: float
    bpm: float
    key: str
    scale: str
    genre: str
    genre_confidence: float
    title: str
    artist: str
    album: str
    version_type: str
    match_confidence: float
    is_commercial: bool
    created_at: str


@dataclass
class MusicNote:
    note: str
    frequency_hz: float
    start_time: float
    duration: float
    confidence: float


@dataclass
class DetectedInstrument:
    name: str
    category: str
    confidence: float
    frequency_range: str
    role: str
    active_time_intervals: List[str]


@dataclass
class PlatformMatch:
    platform: str
    title: str
    artist: str
    album: str
    direct_url: str
    artwork_url: str
    match_confidence: float
    version_type: str


@dataclass
class PublicReview:
    platform: str
    username: str
    rating: int
    review_text: str
    source_url: str
    sentiment_label: str
    publication_date: str

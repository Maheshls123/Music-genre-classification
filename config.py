"""
Application & AI Services Configuration
AI Music Intelligence & Deep Learning Platform - Music Genre Classification & Song Recognition Engine
"""

import os

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
except Exception:
    pass

# ==============================================================================
# EXTERNAL PROVIDER API CREDENTIALS (Environment-Driven Only)
# ==============================================================================
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
GROQ_MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")

# Optional music recognition / metadata API tokens (AcoustID / AudD / Last.fm / Spotify / YouTube / Google CSE)
ACOUSTID_API_KEY = os.environ.get("ACOUSTID_API_KEY", "")
AUDD_API_TOKEN = os.environ.get("AUDD_API_TOKEN", "")
LASTFM_API_KEY = os.environ.get("LASTFM_API_KEY", "")
SPOTIFY_CLIENT_ID = os.environ.get("SPOTIFY_CLIENT_ID", "")
SPOTIFY_CLIENT_SECRET = os.environ.get("SPOTIFY_CLIENT_SECRET", "")
YOUTUBE_API_KEY = os.environ.get("YOUTUBE_API_KEY", "")
GOOGLE_CSE_API_KEY = os.environ.get("GOOGLE_CSE_API_KEY", "")
GOOGLE_CSE_CX = os.environ.get("GOOGLE_CSE_CX", "")
LOUDLY_API_KEY = os.environ.get("LOUDLY_API_KEY", "")
LOUDLY_API_BASE = os.environ.get("LOUDLY_API_BASE", "https://soundtracks.loudly.com")

# ==============================================================================
# AUDIO ENGINE SETTINGS
# ==============================================================================
SAMPLE_RATE = 22050
DURATION = 30
SLICE_DURATION = 3.0
N_FFT = 2048
HOP_LENGTH = 512
N_MELS = 128

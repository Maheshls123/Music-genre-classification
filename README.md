# AI Music Genre Classification, Emotion Studio & Voice Intelligence Platform

[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB.svg)](https://www.python.org/)
[![PyTorch](https://img.shields.io/badge/PyTorch-2.0+-ee4c2c.svg)](https://pytorch.org/)
[![Flask](https://img.shields.io/badge/Flask-3.0+-111111.svg)](https://flask.palletsprojects.com/)
[![OpenCV & MediaPipe](https://img.shields.io/badge/OpenCV%20%2B%20MediaPipe-Face%20AI-0a84ff.svg)](https://opencv.org/)
[![SQLite](https://img.shields.io/badge/Database-SQLite3-003B57.svg)](https://www.sqlite.org/)

An Apple Music-inspired AI music intelligence platform combining **deep-learning music genre classification**, **real-time facial emotion recognition (Emotion Studio)**, **multilingual voice emotion & context discovery (EMOTUNE)**, **hands-free voice-activated audio analysis (SonicPlay — `"HEY SONICPLAY"`)**, and **pre-verified embeddable YouTube playback**.

---

## Key Features

### 1. Music Genre Classification & Audio Laboratory
- **Hybrid Neural Ensemble**: 4-Stage 2D PyTorch CNN (`MusicGenreCNN`, trained on Log-Mel spectrograms) + 818-feature LightGBM DCT-MFCC classifier (`0.65 CNN + 0.35 LightGBM`) fused with quantized `MIT/ast-finetuned-audioset-10-10-0.4593` (527-class AudioSet Transformer) and `15,400+` global genres/micro-styles.
- **Full-Song 1-Second Telemetry**: Zero-truncation YIN pitch tracking (`note_detection.py`), triadic chord progressions (`music_analysis.py`), multi-label instrument activity (`instrument_detection.py`), Krumhansl-Schmuckler key detection, BPM/tempo estimation, and spectral Audio Lab charts.
- **Track-Level Leakage-Free GTZAN Benchmark**: `78.74%` held-out slice accuracy (`1,510` slices) and `82.12%` full-song voted accuracy (`151` tracks).

### 2. Emotion Studio — Real-Time Facial Emotion Recognition
- **Live Webcam Expression Detection**: Uses **MediaPipe BlazeFace** + **OpenCV Haar Cascade** fallback for real-time face detection/cropping and **`trpakov/vit-face-expression` (FER-2013)** to classify 7 facial expressions (`Happy`, `Sad`, `Angry`, `Fearful`, `Disgusted`, `Surprised`, `Neutral`) with confidence smoothing (EMA).
- **Match My Mood vs. Change My Mood**: Maps expressions to matching or intentionally shifting playlists, integrates directly with your last classified audio genre, supports manual emotion override, and avoids repeating recently recommended songs.
- **Privacy First**: Webcam frames are analyzed strictly in RAM and never written to disk; session emotion logs are saved only when explicit opt-in consent is checked.

### 3. EMOTUNE Voice AI & SonicPlay (`"HEY SONICPLAY"`)
- **EMOTUNE Voice Studio**: Record voice in-browser -> Whisper (`whisper-large-v3-turbo`) speech-to-text + language detection + `laion/clap-htsat-unfused` & Librosa vocal prosody SER + sentiment context analysis -> instant sentiment-matched YouTube auto-play with strict regional language filtering (`Kannada`, `Hindi`, `Tamil`, `Telugu`, `Malayalam`, `English`, etc.).
- **SonicPlay (`"HEY SONICPLAY"`)**: Hands-free 6-state flow (`IDLE` -> `WAKE_DETECTED` -> `RECORDING` -> `SILENCE_DETECTED` -> `ANALYZING` -> `RESULTS`) using Web Speech API wake detection + real-time Web Audio RMS VAD with configurable 1.5s–4.0s auto-stop countdown. Honestly separates spoken speech from music tracks without forcing fake genres.

### 4. Universal Embeddable YouTube Theater, Favorites & Appearance
- **Pre-Flight Embed Verification**: Probes YouTube's `/embed/<id>` `previewPlayabilityStatus` in parallel (`status == "OK" && playableInEmbed == True`) so owner-disabled / unplayable tracks are filtered out before queueing, paired with a runtime player watchdog & automatic skip.
- **Persistent Mini-Player**: Play/pause, prev/next, seek bar, volume/mute, **Shuffle**, **Repeat (`off` / `all` / `one`)**, **Favorites (`❤️`)**, **Queue**, and persistent Listening History.
- **Apple Music Light & Obsidian Dark Modes**: Toggleable anytime under **Settings & Theme**.

---

## How to Run the Website (Step-by-Step)

### Prerequisites
- **Python 3.10 – 3.12** (tested on Python 3.12)
- **Git** and internet access on first run (to install pip dependencies and download Hugging Face model weights if not yet cached)
- **Modern browser** (Chrome or Microsoft Edge recommended for Web Speech `"HEY SONICPLAY"` wake-word detection, microphone recording, and webcam capture)

### 1. Clone the Repository
```bash
git clone https://github.com/Maheshls123/Music-genre-classification.git
cd Music-genre-classification
```

### 2. Create & Activate a Virtual Environment
**Windows (PowerShell):**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install Dependencies
```bash
pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Configure Environment Variables (Optional)
Create a `.env` file from the template:
```powershell
Copy-Item .env.example .env   # Windows
# or: cp .env.example .env    # macOS / Linux
```

Edit `.env` to add optional API keys (never commit `.env` to git):
- `GROQ_API_KEY`: Enables Whisper (`whisper-large-v3-turbo`) speech-to-text & context NLP in EMOTUNE and SonicPlay. (Free key available at https://console.groq.com)
- `YOUTUBE_API_KEY` *(optional)*: Uses official YouTube Data API v3 search; if omitted, the app uses live YouTube search + `/embed/` playability verification automatically.
- `ACOUSTID_API_KEY` / `SPOTIFY_CLIENT_ID` / `SPOTIFY_CLIENT_SECRET` *(optional)*: Extra metadata / lookup enrichments.

### 5. Start the Application
```bash
python app.py
```

On first launch:
- SQLite databases (`database/history.db`, `database/reviews.db`, `database/music_intelligence.db`, `database/emotune_preferences.db`, `database/emotion_catalog.db`) are created automatically.
- Local Hugging Face weights (`MIT/ast-finetuned-audioset-10-10-0.4593`, `laion/clap-htsat-unfused`, `trpakov/vit-face-expression`) load in the background when first needed.

### 6. Open in Your Browser
Open:
```text
http://localhost:5000
```
> **Important:** Always use **`http://localhost:5000`** (rather than `http://127.0.0.1:5000`) for maximum YouTube video embed compatibility and browser webcam/microphone permissions. Accessing `127.0.0.1` automatically redirects to `localhost`.

---

## Running Automated Tests
```bash
# Core genre classification & audio intelligence pipeline
python -m unittest tests/test_api.py -v

# Real-time facial emotion recognition, Match/Change Mood, Favorites, Preferences
python -m unittest tests/test_facial_emotion.py -v

# SonicPlay audio/speech analysis, language accuracy & YouTube embed verifier
python -m unittest tests/test_sonicplay_and_language.py -v

# EMOTUNE voice SER, context NLP & unavailable-video skipping
python -m unittest tests/test_emotune.py -v
```

---

## Optional: Training Models From Scratch
- **Genre CNN + LightGBM (GTZAN):**
  ```bash
  python dataset/download_gtzan.py
  python training/train.py --epochs 22 --batch-size 128 --lr 0.0015
  python training/evaluate.py
  ```
- **Custom FER-2013 Facial Expression CNN:**
  Place `data/fer2013/train/<class>` and `data/fer2013/test/<class>` folders (`angry`, `disgust`, `fear`, `happy`, `neutral`, `sad`, `surprise`) and run:
  ```bash
  python training/train_fer.py --data_dir data/fer2013 --epochs 25
  ```

---

## Project Structure

```text
├── app.py                              # Flask application & all REST endpoints
├── config.py                           # Environment configuration loader (.env)
├── requirements.txt                    # Python dependencies
├── .env.example                        # Safe environment variables template
├── models/
│   ├── cnn_model.py                    # 4-Stage PyTorch MusicGenreCNN architecture
│   ├── best_model.pth                  # Trained CNN genre weights
│   ├── lgbm_genre.joblib               # Trained 818-feature LightGBM genre model
│   └── cv/                             # MediaPipe BlazeFace & OpenCV Haar face detectors
├── services/
│   ├── prediction_service.py           # Hybrid CNN + LightGBM waveform inference
│   ├── universal_audio_tagger.py       # Quantized AudioSet AST 527-class tagger
│   ├── facial_emotion_service.py       # MediaPipe/OpenCV face crop + FER-2013 ViT classifier
│   ├── emotune_voice_service.py        # Whisper STT + CLAP/Wav2Vec2/Librosa Voice SER
│   └── sonicplay_analyzer.py           # Voice-activated audio vs speech analyzer
├── modules/
│   ├── emotune_engine.py               # Multi-factor mood/language recommender, Favorites & DB
│   ├── emotion_recommender.py          # Search, YouTube live lookup & catalog engine
│   ├── music_intelligence_orchestrator.py
│   ├── audio_preprocessing.py
│   ├── music_analysis.py
│   ├── note_detection.py
│   └── instrument_detection.py
├── integrations/web_intel.py           # Live YouTube embed verifier, iTunes, JioSaavn, Shazam
├── database/                           # SQLite schema & persistence managers
├── templates/index.html                # Single-page Apple Music-inspired web studio
├── static/
│   ├── css/                            # Dark & Light studio styling + motion CSS
│   └── js/                             # app.js, emotune.js, sonicplay.js, emotion_studio.js
├── training/                           # GTZAN CNN, LightGBM & FER-2013 training pipelines
├── evaluation/generated_metrics/       # Held-out test metrics, confusion matrix & curves
└── tests/                              # Unit & integration test suites
```

---

## Troubleshooting
- **Webcam or Microphone Permission Denied**: Ensure you open `http://localhost:5000` (secure context), grant browser Camera/Microphone access, and close other apps locking the webcam.
- **YouTube Shows "Video Unavailable"**: Some tracks are restricted by copyright owners or blocked on raw IP addresses. Use `http://localhost:5000`; the player automatically skips any restricted track and blacklists it locally.
- **Speech Transcription Unavailable**: Confirm `GROQ_API_KEY` is set cleanly in `.env`. Without it, facial emotion, genre classification, music analysis, and YouTube recommendations still work completely.

---

## License
Licensed under the [MIT License](LICENSE). Third-party models and public APIs remain subject to their respective licenses.

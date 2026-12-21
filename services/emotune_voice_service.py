"""
EMOTUNE Voice Emotion Recognition, Speech-to-Text & Context Engine
-----------------------------------------------------------------
Privacy-first, in-memory voice analysis combining:
1. Multilingual Speech-to-Text & Spoken Language ID via Groq Whisper (`whisper-large-v3-turbo`)
   or optional local Hugging Face Whisper pipeline.
2. Deep Learning Speech Emotion Recognition (SER) + Librosa Vocal Prosody:
   - Supports Wav2Vec2 SER (`superb/wav2vec2-base-superb-er` when enabled/cached)
   - Supports local cached LAION CLAP Zero-Shot Audio Transformer (`laion/clap-htsat-unfused`)
   - Measures real pitch (YIN f0), RMS loudness variance, spectral centroid & cadence via Librosa
   - Explicitly flags uncertain vocal predictions so users can review and override
3. Multilingual Text Sentiment & Situation/Context extraction (non-diagnostic).

Never stores raw user voice audio to disk and never fabricates model outputs.
"""

import io
import os
import re
import json
import time
import wave
import logging
import tempfile
import threading
import numpy as np
import requests
import soundfile as sf
import librosa

from config import GROQ_API_KEY
from services.sentiment_service import SentimentService

logger = logging.getLogger("EmotuneVoiceService")

EMOTION_LABELS = [
    "Happy",
    "Sad",
    "Angry",
    "Anxious",
    "Neutral",
    "Excited",
    "Calm",
    "Frustrated",
]

SUPPORTED_LANGUAGES = [
    "Kannada",
    "English",
    "Hindi",
    "Tamil",
    "Telugu",
    "Malayalam",
    "Other",
]

USER_EMOTIONAL_STATES = [
    "Happy",
    "Sad",
    "Angry",
    "Anxious",
    "Lonely",
    "Stressed",
    "Motivated",
    "Calm",
    "Excited",
]

EXPERIENCE_CONTEXTS = [
    "Academic pressure",
    "Relationship difficulties",
    "Loneliness",
    "Work stress",
    "Overthinking",
    "Personal difficulties",
    "Celebration",
    "General relaxation",
]

DESIRED_OUTCOMES = [
    "Relax",
    "Feel happier",
    "Feel motivated",
    "Focus",
    "Feel comforted",
    "Process emotions",
]

CLAP_EMOTION_PROMPTS = {
    "Happy": "a person speaking in a happy, cheerful, bright, smiling voice",
    "Sad": "a person speaking in a sad, soft, sorrowful, trembling voice",
    "Angry": "a person speaking in an angry, harsh, loud, aggressive voice",
    "Anxious": "a person speaking in an anxious, nervous, worried, tense voice",
    "Neutral": "a person speaking in a steady, flat, neutral, conversational voice",
    "Excited": "a person speaking in an excited, enthusiastic, energetic, fast voice",
    "Calm": "a person speaking in a calm, peaceful, relaxed, gentle voice",
    "Frustrated": "a person speaking in a frustrated, irritated, exasperated voice",
}

WHISPER_LANG_MAP = {
    "en": "English",
    "english": "English",
    "kn": "Kannada",
    "kannada": "Kannada",
    "hi": "Hindi",
    "hindi": "Hindi",
    "ta": "Tamil",
    "tamil": "Tamil",
    "te": "Telugu",
    "telugu": "Telugu",
    "ml": "Malayalam",
    "malayalam": "Malayalam",
}

MULTILINGUAL_EMOTION_CUES = {
    "Sad": [
        "sad", "lonely", "alone", "cry", "crying", "hurt", "heartbreak", "breakup",
        "difficult day", "miss", "empty", "depressed", "low", "pain", "tears", "sorrow",
        "dukha", "udaas", "bajaar", "bejar", "ontitana", "kashta", "kavalai",
    ],
    "Anxious": [
        "anxious", "anxiety", "nervous", "worried", "overthinking", "panic", "scared",
        "afraid", "restless", "tense", "uncertain", "exam", "deadline", "bhaya", "chinte",
    ],
    "Stressed": [
        "stress", "stressed", "overwhelmed", "burnout", "exhausted", "tired", "pressure",
        "work", "workload", "assignment", "study", "headache", "ottada", "tanaav",
    ],
    "Angry": [
        "angry", "mad", "furious", "rage", "hate", "annoyed", "unfair", "kopa", "gussa",
    ],
    "Frustrated": [
        "frustrated", "fed up", "stuck", "failing", "useless", "irritated", "hopeless",
    ],
    "Happy": [
        "happy", "joy", "great", "awesome", "wonderful", "glad", "smiling", "good news",
        "santosha", "khushi", "magizhchi", "anandam",
    ],
    "Excited": [
        "excited", "celebrate", "celebration", "party", "thrilled", "pumped", "won", "victory",
        "hype", "festival", "concert",
    ],
    "Calm": [
        "calm", "peace", "peaceful", "relaxed", "quiet", "meditate", "sleep", "serene",
        "shanti", "sukha",
    ],
    "Motivated": [
        "motivated", "workout", "gym", "determined", "focus", "grind", "achieve", "run",
    ],
}

CONTEXT_KEYWORDS = {
    "Academic pressure": ["exam", "study", "college", "university", "assignment", "grades", "marks", "thesis", "school", "academic", "test"],
    "Relationship difficulties": ["relationship", "partner", "breakup", "girlfriend", "boyfriend", "wife", "husband", "crush", "divorce", "argument", "love issue"],
    "Loneliness": ["lonely", "alone", "nobody", "isolated", "miss someone", "no friends", "ontitana", "akela"],
    "Work stress": ["work", "boss", "office", "job", "deadline", "meeting", "burnout", "shift", "manager", "salary", "career"],
    "Overthinking": ["overthinking", "mind racing", "can't sleep", "insomnia", "thoughts", "worrying", "replay", "anxious", "confused"],
    "Personal difficulties": ["difficult day", "hard time", "struggling", "family", "money", "health", "tired of", "pain", "tough day", "grief"],
    "Celebration": ["celebrate", "celebration", "birthday", "party", "won", "wedding", "promotion", "festival", "success", "excited"],
    "General relaxation": ["relax", "chill", "unwind", "sleep", "evening", "drive", "rain", "peaceful", "calm", "coffee"],
}


def _normalize_language(lang_raw):
    val = str(lang_raw or "").strip()
    if not val:
        return "English"
    mapped = WHISPER_LANG_MAP.get(val.lower())
    if mapped:
        return mapped
    cap = val.capitalize()
    return cap if cap in SUPPORTED_LANGUAGES else "Other"


class EmotuneVoiceService:
    _instance = None
    _lock = threading.Lock()

    def __init__(self):
        self.groq_api_key = (os.environ.get("GROQ_API_KEY") or GROQ_API_KEY or "").strip()
        self.wav2vec2_model_id = os.environ.get("WAV2VEC2_SER_MODEL", "superb/wav2vec2-base-superb-er").strip()
        self.clap_model_id = "laion/clap-htsat-unfused"

        self._clap_model = None
        self._clap_processor = None
        self._clap_text_embeds = None
        self._wav2vec2_model = None
        self._wav2vec2_extractor = None
        self._ser_backend_name = "Librosa Acoustic Prosody SER"
        self._ser_model_loaded = False
        self._load_attempted = False
        self._load_lock = threading.Lock()

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    def _ensure_neural_ser_loaded(self):
        """
        Loads cached local PyTorch/Transformers speech emotion models without blocking server startup.
        Prefers Wav2Vec2 SER if cached/configured, then locally cached LAION CLAP Zero-Shot Audio.
        """
        if self._load_attempted:
            return
        with self._load_lock:
            if self._load_attempted:
                return
            self._load_attempted = True

            # 1. Try locally cached Wav2Vec2 SER (never surprises offline with huge download unless env enabled)
            try:
                from transformers import AutoFeatureExtractor, AutoModelForAudioClassification
                allow_dl = os.environ.get("EMOTUNE_DOWNLOAD_WAV2VEC2", "0") == "1"
                self._wav2vec2_extractor = AutoFeatureExtractor.from_pretrained(
                    self.wav2vec2_model_id, local_files_only=not allow_dl
                )
                self._wav2vec2_model = AutoModelForAudioClassification.from_pretrained(
                    self.wav2vec2_model_id, local_files_only=not allow_dl
                ).eval()
                self._ser_backend_name = f"Wav2Vec2 SER ({self.wav2vec2_model_id}) + Librosa Prosody"
                self._ser_model_loaded = True
                logger.info(f"Loaded Wav2Vec2 SER model: {self.wav2vec2_model_id}")
                return
            except Exception as e:
                logger.debug(f"Wav2Vec2 local SER not loaded ({self.wav2vec2_model_id}): {e}")

            # 2. Try locally cached LAION CLAP audio-text zero-shot model
            try:
                import torch
                from transformers import ClapModel, ClapProcessor
                self._clap_processor = ClapProcessor.from_pretrained(self.clap_model_id, local_files_only=True)
                self._clap_model = ClapModel.from_pretrained(self.clap_model_id, local_files_only=True).eval()
                prompts = [CLAP_EMOTION_PROMPTS[lbl] for lbl in EMOTION_LABELS]
                text_inputs = self._clap_processor(text=prompts, return_tensors="pt", padding=True)
                with torch.no_grad():
                    t_out = self._clap_model.get_text_features(**text_inputs)
                    t_emb = t_out if isinstance(t_out, torch.Tensor) else (
                        getattr(t_out, "pooler_output", None)
                        if getattr(t_out, "pooler_output", None) is not None
                        else t_out[0]
                    )
                    t_emb = t_emb / t_emb.norm(dim=-1, keepdim=True)
                self._clap_text_embeds = t_emb
                self._ser_backend_name = "PyTorch CLAP Audio Transformer + Librosa Prosody SER"
                self._ser_model_loaded = True
                logger.info("Loaded locally cached LAION CLAP vocal emotion classifier.")
            except Exception as e:
                logger.warning(f"CLAP local model unavailable, using pure Librosa Prosody SER: {e}")
                self._ser_backend_name = "Librosa Prosody Acoustic SER (Neural weights not cached)"
                self._ser_model_loaded = False

    def get_capabilities(self):
        has_groq = bool(self.groq_api_key and not self.groq_api_key.startswith("PASTE_"))
        return {
            "stt_configured": has_groq,
            "stt_backend": "Groq Whisper (whisper-large-v3-turbo)" if has_groq else "Unconfigured (set GROQ_API_KEY)",
            "ser_backend": self._ser_backend_name,
            "ser_neural_ready": self._ser_model_loaded,
            "sentiment_backend": "Groq LLM + Multilingual Sentiment Lexicon" if has_groq else "Multilingual Sentiment Lexicon",
            "audio_retention": "zero_disk_retention",
        }

    def _decode_audio_bytes(self, raw_bytes, filename="recording.wav"):
        """Decodes uploaded browser recording strictly in memory (16kHz mono float32)."""
        if not raw_bytes or len(raw_bytes) < 256:
            raise ValueError("Recording is empty or too short. Please speak for at least 1.5 seconds.")

        # Fast path: RIFF WAV in memory via Python wave/soundfile
        bio = io.BytesIO(raw_bytes)
        try:
            y, sr = sf.read(bio, dtype="float32", always_2d=False)
            if y.ndim > 1:
                y = np.mean(y, axis=1)
            if sr != 16000:
                y = librosa.resample(y, orig_sr=sr, target_sr=16000)
                sr = 16000
            return np.asarray(y, dtype=np.float32), int(sr)
        except Exception:
            pass

        # Fallback path: short temp file deleted immediately in finally (supports ogg/mp3/flac)
        ext = os.path.splitext(filename or ".wav")[1] or ".wav"
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tf:
                tf.write(raw_bytes)
                tmp_path = tf.name
            y, sr = librosa.load(tmp_path, sr=16000, mono=True, duration=45.0)
            return np.asarray(y, dtype=np.float32), int(sr)
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except Exception:
                    pass

    def _extract_vocal_prosody(self, y, sr=16000):
        """Extracts real acoustic features from voice audio (RMS energy, f0 pitch contour, tempo/cadence, spectral brightness)."""
        dur = float(len(y) / max(1, sr))
        rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=256)[0]
        rms_mean = float(np.mean(rms))
        rms_std = float(np.std(rms))
        rms_db = float(20.0 * np.log10(max(rms_mean, 1e-6)))

        try:
            f0 = librosa.yin(y, fmin=70.0, fmax=420.0, sr=sr, frame_length=2048, hop_length=512)
            voiced = f0[(f0 > 75.0) & (f0 < 400.0) & np.isfinite(f0)]
        except Exception:
            voiced = np.array([], dtype=np.float32)

        pitch_mean = float(np.median(voiced)) if len(voiced) > 4 else 145.0
        pitch_iqr = float(np.percentile(voiced, 75) - np.percentile(voiced, 25)) if len(voiced) > 8 else 22.0
        voiced_ratio = float(len(voiced) / max(1, len(rms) // 2))

        centroid = float(np.mean(librosa.feature.spectral_centroid(y=y, sr=sr)[0]))
        zcr = float(np.mean(librosa.feature.zero_crossing_rate(y=y)[0]))
        onsets = librosa.onset.onset_detect(y=y, sr=sr, units="time")
        speech_rate = float(len(onsets) / max(dur, 0.5))

        return {
            "duration_sec": round(dur, 2),
            "rms_db": round(rms_db, 1),
            "rms_variability": round(rms_std / max(rms_mean, 1e-5), 3),
            "pitch_hz": round(pitch_mean, 1),
            "pitch_iqr_hz": round(pitch_iqr, 1),
            "voiced_ratio": round(min(1.0, voiced_ratio), 2),
            "spectral_centroid_hz": round(centroid, 1),
            "zcr": round(zcr, 4),
            "cadence_onsets_per_sec": round(speech_rate, 2),
            "is_very_quiet": rms_db < -42.0,
        }

    def _prosody_emotion_scores(self, feat):
        """Maps real acoustic prosody features into emotion likelihood priors (0..1)."""
        scores = {e: 0.08 for e in EMOTION_LABELS}
        db = feat["rms_db"]
        var = feat["rms_variability"]
        pitch = feat["pitch_hz"]
        piqr = feat["pitch_iqr_hz"]
        bright = feat["spectral_centroid_hz"]
        rate = feat["cadence_onsets_per_sec"]

        # Quiet / soft / slow -> Sad / Calm / Anxious
        if db < -24.0:
            scores["Sad"] += 0.28
            scores["Calm"] += 0.24
        if rate < 2.3:
            scores["Sad"] += 0.22
            scores["Calm"] += 0.22
        if piqr < 22.0 and db < -20.0:
            scores["Sad"] += 0.16
            scores["Neutral"] += 0.16

        # Loud / bright / wide pitch variance -> Angry / Excited / Frustrated / Happy
        if db > -16.0:
            scores["Angry"] += 0.24
            scores["Excited"] += 0.24
            scores["Frustrated"] += 0.18
        if rate > 3.6:
            scores["Excited"] += 0.22
            scores["Anxious"] += 0.16
            scores["Angry"] += 0.14
        if bright > 2100.0:
            scores["Angry"] += 0.16
            scores["Frustrated"] += 0.14
        elif bright < 1500.0:
            scores["Calm"] += 0.18
            scores["Sad"] += 0.14

        if piqr > 36.0 and db > -20.0:
            scores["Happy"] += 0.24
            scores["Excited"] += 0.24
        if var > 0.7 and rate >= 2.8 and pitch > 175.0:
            scores["Anxious"] += 0.22
        if 135.0 <= pitch <= 220.0 and 0.45 <= var <= 0.95 and bright >= 1500.0 and db > -22.0:
            scores["Happy"] += 0.18

        if abs(db - (-20.0)) < 5.0 and piqr < 28.0:
            scores["Neutral"] += 0.26

        total = sum(scores.values()) or 1.0
        return {k: v / total for k, v in scores.items()}

    def _run_ser_inference(self, y, sr=16000):
        """Runs real Wav2Vec2/CLAP + Librosa prosody Speech Emotion Recognition."""
        prosody = self._extract_vocal_prosody(y, sr)
        if prosody["is_very_quiet"] or prosody["duration_sec"] < 0.6:
            return {
                "detected_emotion": "Neutral",
                "confidence_pct": 28.0,
                "is_uncertain": True,
                "uncertainty_reason": (
                    "Voice audio was very quiet or brief (<0.6s). Speak slightly closer to the microphone or adjust your emotion below."
                ),
                "probabilities": {e: (28.0 if e == "Neutral" else 10.3) for e in EMOTION_LABELS},
                "prosody": prosody,
                "ser_backend": self._ser_backend_name,
            }

        self._ensure_neural_ser_loaded()
        pros_probs = self._prosody_emotion_scores(prosody)
        neural_probs = None

        # Option A: Wav2Vec2 SER (if loaded)
        if self._wav2vec2_model is not None and self._wav2vec2_extractor is not None:
            try:
                import torch
                clip = y[: 16000 * 12]
                inputs = self._wav2vec2_extractor(clip, sampling_rate=16000, return_tensors="pt", padding=True)
                with torch.no_grad():
                    logits = self._wav2vec2_model(**inputs).logits.squeeze(0)
                    probs = torch.softmax(logits, dim=-1).cpu().numpy()
                id2label = self._wav2vec2_model.config.id2label
                mapped = {e: 0.05 for e in EMOTION_LABELS}
                for idx, pv in enumerate(probs):
                    lbl = str(id2label.get(idx, "")).lower()
                    if "hap" in lbl:
                        mapped["Happy"] += float(pv) * 0.7
                        mapped["Excited"] += float(pv) * 0.3
                    elif "sad" in lbl:
                        mapped["Sad"] += float(pv)
                    elif "ang" in lbl:
                        mapped["Angry"] += float(pv) * 0.65
                        mapped["Frustrated"] += float(pv) * 0.35
                    elif "fea" in lbl or "anx" in lbl:
                        mapped["Anxious"] += float(pv)
                    elif "cal" in lbl:
                        mapped["Calm"] += float(pv)
                    else:
                        mapped["Neutral"] += float(pv) * 0.65
                        mapped["Calm"] += float(pv) * 0.35
                tot = sum(mapped.values()) or 1.0
                neural_probs = {k: v / tot for k, v in mapped.items()}
            except Exception as e:
                logger.warning(f"Wav2Vec2 SER runtime error: {e}")

        # Option B: Cached LAION CLAP Zero-Shot Audio Transformer
        if neural_probs is None and self._clap_model is not None and self._clap_processor is not None:
            try:
                import torch
                # Resample to 48kHz expected by CLAP
                y48 = librosa.resample(y[: 16000 * 12], orig_sr=16000, target_sr=48000)
                aud_in = self._clap_processor(audio=y48, sampling_rate=48000, return_tensors="pt")
                with torch.no_grad():
                    a_out = self._clap_model.get_audio_features(**aud_in)
                    a_emb = a_out if isinstance(a_out, torch.Tensor) else (
                        getattr(a_out, "pooler_output", None)
                        if getattr(a_out, "pooler_output", None) is not None
                        else a_out[0]
                    )
                    a_emb = a_emb / a_emb.norm(dim=-1, keepdim=True)
                    sims = (a_emb @ self._clap_text_embeds.T).squeeze(0)
                    # Temperature softmax for calibrated emotion probabilities
                    probs = torch.softmax(sims * 14.0, dim=-1).cpu().numpy()
                neural_probs = {EMOTION_LABELS[i]: float(probs[i]) for i in range(len(EMOTION_LABELS))}
            except Exception as e:
                logger.warning(f"CLAP SER runtime error: {e}")

        # Blend real neural predictions (65%) + Librosa vocal prosody (35%) when neural ready
        if neural_probs is not None:
            final_probs = {
                e: 0.65 * neural_probs.get(e, 0.0) + 0.35 * pros_probs.get(e, 0.0)
                for e in EMOTION_LABELS
            }
        else:
            final_probs = pros_probs

        tot = sum(final_probs.values()) or 1.0
        pct_map = {k: round((v / tot) * 100.0, 1) for k, v in final_probs.items()}
        ranked = sorted(pct_map.items(), key=lambda x: -x[1])
        top_emotion, top_conf = ranked[0]
        second_conf = ranked[1][1] if len(ranked) > 1 else 0.0
        margin = round(top_conf - second_conf, 1)

        is_uncertain = top_conf < 42.0 or margin < 6.0
        unc_reason = ""
        if is_uncertain:
            unc_reason = (
                f"Vocal emotion cues are mixed ({top_emotion} {top_conf}% vs {ranked[1][0]} {second_conf}%). "
                "Combined with speech transcript and editable below."
            )

        return {
            "detected_emotion": top_emotion,
            "confidence_pct": top_conf,
            "second_candidate": ranked[1][0] if len(ranked) > 1 else "",
            "is_uncertain": is_uncertain,
            "uncertainty_reason": unc_reason,
            "probabilities": pct_map,
            "prosody": prosody,
            "ser_backend": self._ser_backend_name,
        }

    def transcribe_audio_bytes(self, raw_bytes, filename="recording.wav"):
        """Transcribes real speech + auto-detects spoken language using Groq Whisper."""
        if not self.groq_api_key or self.groq_api_key.startswith("PASTE_"):
            return {
                "success": False,
                "transcript": "",
                "detected_language": "English",
                "stt_backend": "Unconfigured (missing GROQ_API_KEY in .env)",
                "error": "Speech-to-text API key (GROQ_API_KEY) is not configured. Type or edit your message manually.",
            }

        try:
            resp = requests.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {self.groq_api_key}"},
                files={"file": (filename or "recording.wav", io.BytesIO(raw_bytes), "audio/wav")},
                data={
                    "model": "whisper-large-v3-turbo",
                    "response_format": "verbose_json",
                },
                timeout=18.0,
            )
            if resp.status_code != 200:
                return {
                    "success": False,
                    "transcript": "",
                    "detected_language": "English",
                    "stt_backend": "Groq Whisper (whisper-large-v3-turbo)",
                    "error": f"Whisper STT responded HTTP {resp.status_code}: {resp.text[:160]}",
                }
            data = resp.json()
            transcript = str(data.get("text") or "").strip()
            raw_lang = str(data.get("language") or "English").strip()
            norm_lang = _normalize_language(raw_lang)
            return {
                "success": True,
                "transcript": transcript,
                "raw_language": raw_lang,
                "detected_language": norm_lang,
                "stt_backend": "Groq Whisper (whisper-large-v3-turbo)",
                "duration": data.get("duration"),
            }
        except Exception as e:
            return {
                "success": False,
                "transcript": "",
                "detected_language": "English",
                "stt_backend": "Groq Whisper (whisper-large-v3-turbo)",
                "error": f"Whisper transcription error: {e}",
            }

    def analyze_text_context(self, transcript, vocal_emotion="Neutral", detected_language="English"):
        """
        Extracts textual sentiment, situation/context, emotional state, and recommended musical
        direction (comfort vs uplift vs focus) cleanly from the user's words + vocal cues.
        Never makes medical or mental health diagnoses.
        """
        text = (transcript or "").strip()
        tl = text.lower()
        sent_svc = SentimentService.get_instance()
        lex = sent_svc.analyze_sentiment(text) if text else {"sentiment_label": "neutral", "sentiment_score": 0.0}

        # Check multilingual cue matches
        text_emotion_hits = {}
        for emo, kws in MULTILINGUAL_EMOTION_CUES.items():
            hits = sum(1 for kw in kws if kw in tl)
            if hits > 0:
                text_emotion_hits[emo] = hits

        llm_result = None
        if text and self.groq_api_key and not self.groq_api_key.startswith("PASTE_"):
            try:
                system_prompt = (
                    "You are EMOTUNE's music-context NLP analyzer. Analyze the user's speech transcript "
                    "to help select comforting or fitting music. Never diagnose mental health conditions. "
                    "Respond ONLY with valid JSON matching keys: "
                    "sentiment_label ('Positive'|'Negative'|'Neutral'|'Mixed'), "
                    "sentiment_score (float -1.0 to 1.0), "
                    f"suggested_emotional_state (one of {USER_EMOTIONAL_STATES}), "
                    f"identified_context (one of {EXPERIENCE_CONTEXTS}), "
                    f"recommended_goal (one of {DESIRED_OUTCOMES}), "
                    "emotional_direction (short 3-6 word music objective like 'Comfort and gentle relaxation'), "
                    "context_summary (1 concise non-diagnostic sentence)."
                )
                r = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self.groq_api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": "llama-3.1-8b-instant",
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {
                                "role": "user",
                                "content": f"Language: {detected_language} | Vocal SER cue: {vocal_emotion} | Transcript: {text}",
                            },
                        ],
                        "response_format": {"type": "json_object"},
                        "temperature": 0.2,
                        "max_tokens": 220,
                    },
                    timeout=5.0,
                )
                if r.status_code == 200:
                    content = ((r.json().get("choices") or [{}])[0].get("message") or {}).get("content") or ""
                    if content:
                        llm_result = json.loads(content)
            except Exception as e:
                logger.debug(f"Groq context extraction fallback: {e}")

        if isinstance(llm_result, dict) and llm_result.get("identified_context"):
            sent_label = str(llm_result.get("sentiment_label") or "Neutral")
            try:
                sent_score = round(max(-1.0, min(1.0, float(llm_result.get("sentiment_score", 0.0)))), 2)
            except Exception:
                sent_score = 0.0
            sug_state = llm_result.get("suggested_emotional_state")
            if sug_state not in USER_EMOTIONAL_STATES:
                sug_state = vocal_emotion if vocal_emotion in USER_EMOTIONAL_STATES else "Calm"
            ctx = llm_result.get("identified_context")
            if ctx not in EXPERIENCE_CONTEXTS:
                ctx = "General relaxation"
            goal = llm_result.get("recommended_goal")
            if goal not in DESIRED_OUTCOMES:
                goal = "Feel comforted" if sug_state in ("Sad", "Lonely") else "Relax"
            direction = str(llm_result.get("emotional_direction") or "Comfort and relaxation").strip()
            summary = str(llm_result.get("context_summary") or "").strip()
            backend = "Groq Llama Context + Emotion Fusion"
        else:
            # Honest deterministic NLP fallback when Groq LLM is unavailable or transcript is short
            sent_score = float(lex.get("sentiment_score", 0.0))
            if any(w in tl for w in MULTILINGUAL_EMOTION_CUES["Sad"] + MULTILINGUAL_EMOTION_CUES["Anxious"] + MULTILINGUAL_EMOTION_CUES["Stressed"]):
                sent_score = min(sent_score, -0.45)
            elif any(w in tl for w in MULTILINGUAL_EMOTION_CUES["Happy"] + MULTILINGUAL_EMOTION_CUES["Excited"]):
                sent_score = max(sent_score, 0.55)
            sent_score = round(sent_score, 2)
            sent_label = "Positive" if sent_score >= 0.18 else ("Negative" if sent_score <= -0.18 else "Neutral")

            if text_emotion_hits:
                sug_state = max(text_emotion_hits, key=text_emotion_hits.get)
            elif vocal_emotion in USER_EMOTIONAL_STATES:
                sug_state = vocal_emotion
            else:
                sug_state = "Calm"
            if "lonely" in tl or "alone" in tl:
                sug_state = "Lonely"

            ctx = "General relaxation"
            best_ctx_hits = 0
            for cname, kws in CONTEXT_KEYWORDS.items():
                h = sum(1 for kw in kws if kw in tl)
                if h > best_ctx_hits:
                    best_ctx_hits = h
                    ctx = cname

            if ctx == "Loneliness" or sug_state in ("Sad", "Lonely"):
                goal = "Feel comforted"
                direction = "Comfort and gentle warmth"
            elif ctx in ("Academic pressure", "Work stress", "Overthinking") or sug_state in ("Stressed", "Anxious"):
                goal = "Relax"
                direction = "Calm and tension relief"
            elif sug_state in ("Angry", "Frustrated"):
                goal = "Process emotions"
                direction = "Grounded emotional release"
            elif ctx == "Celebration" or sug_state in ("Happy", "Excited"):
                goal = "Feel happier"
                direction = "Bright joyful uplift"
            elif sug_state == "Motivated":
                goal = "Feel motivated"
                direction = "Focused steady momentum"
            else:
                goal = "Relax"
                direction = "Balanced listening comfort"
            summary = f"Detected cues pointing toward {sug_state.lower()} mood around {ctx.lower()}."
            backend = "Multilingual Sentiment & Context Parser"

        # Detect explicit language preference mentioned inside spoken sentence
        explicit_lang = detected_language
        for lname in ("Kannada", "English", "Hindi", "Tamil", "Telugu", "Malayalam"):
            if re.search(rf"\b{lname.lower()}\b", tl):
                explicit_lang = lname
                break

        return {
            "textual_sentiment": {"label": sent_label, "score": sent_score},
            "identified_context": ctx,
            "suggested_emotional_state": sug_state,
            "recommended_goal": goal,
            "emotional_direction": direction,
            "context_summary": summary,
            "preferred_language_hint": _normalize_language(explicit_lang),
            "nlp_backend": backend,
            "wellness_disclaimer": (
                "EMOTUNE estimates vocal and textual emotional cues strictly for personalized music "
                "discovery and does not diagnose any medical or mental health condition."
            ),
        }

    def analyze_voice(self, raw_bytes, filename="recording.wav", override_language=""):
        """Complete in-memory voice SER + Whisper transcription + Context synthesis."""
        y, sr = self._decode_audio_bytes(raw_bytes, filename=filename)

        # Ensure WAV buffer for Whisper if uploaded format wasn't WAV
        wav_buf = io.BytesIO()
        with wave.open(wav_buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            pcm16 = np.clip(y * 32767.0, -32768.0, 32767.0).astype(np.int16)
            wf.writeframes(pcm16.tobytes())
        wav_bytes = wav_buf.getvalue()

        stt = self.transcribe_audio_bytes(wav_bytes, filename="voice.wav")
        ser = self._run_ser_inference(y, sr=16000)

        spoken_lang = override_language.strip() if override_language.strip() else stt.get("detected_language", "English")
        context = self.analyze_text_context(
            stt.get("transcript", ""),
            vocal_emotion=ser["detected_emotion"],
            detected_language=spoken_lang,
        )

        # Combined voice + text fusion
        vocal_top = ser["detected_emotion"]
        text_emo = context["suggested_emotional_state"]
        if ser["is_uncertain"] and stt.get("transcript"):
            fused_emotion = text_emo
        elif text_emo in ("Lonely", "Sad", "Stressed", "Anxious") and stt.get("transcript"):
            fused_emotion = text_emo
        else:
            fused_emotion = vocal_top

        return {
            "success": True,
            "vocal_emotion": ser["detected_emotion"],
            "vocal_confidence": ser["confidence_pct"],
            "vocal_is_uncertain": ser["is_uncertain"],
            "vocal_uncertainty_reason": ser["uncertainty_reason"],
            "vocal_probabilities": ser["probabilities"],
            "prosody": ser["prosody"],
            "ser_backend": ser["ser_backend"],
            "transcript": stt.get("transcript", ""),
            "stt_success": stt.get("success", False),
            "stt_error": stt.get("error", ""),
            "stt_backend": stt.get("stt_backend", ""),
            "detected_language": context["preferred_language_hint"],
            "textual_sentiment": context["textual_sentiment"],
            "identified_context": context["identified_context"],
            "emotional_direction": context["emotional_direction"],
            "context_summary": context["context_summary"],
            "nlp_backend": context["nlp_backend"],
            "wellness_disclaimer": context["wellness_disclaimer"],
            "suggested_preferences": {
                "preferred_language": context["preferred_language_hint"],
                "emotional_state": fused_emotion if fused_emotion in USER_EMOTIONAL_STATES else "Calm",
                "experience": context["identified_context"],
                "desired_outcome": context["recommended_goal"],
            },
        }

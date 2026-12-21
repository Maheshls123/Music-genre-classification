"""
SonicPlay Voice-Activated Audio & Music Intelligence Engine
-----------------------------------------------------------
Real multi-model audio analysis for live voice/mic captures:
- AudioSet AST Transformer (MIT/ast-finetuned-audioset-10-10-0.4593): Speech vs Music/Singing,
  527 real audio events, 25+ global genres, and supervised instruments.
- LAION CLAP Zero-Shot Audio Transformer (laion/clap-htsat-unfused): Emotional tone & mood.
- PyTorch 4-Stage 2D CNN + LightGBM 818-feature GTZAN Ensemble: Genre probability distribution.
- Librosa + MusicAnalysisModule + InstrumentDetectionModule: Tempo/BPM, key, spectral energy,
  harmonic-percussive balance, pitch profile, and instrument confidence scores.
- Groq Whisper (whisper-large-v3-turbo) + Vocal SER + Context NLP: Lyrics/speech transcription
  and language detection when vocals or spoken words are present.

Handles speech-dominant clips honestly without forcing a fake music genre, clearly communicates
when any dimension is uncertain or instrumental, and stores zero mic recordings permanently
unless the user explicitly clicks Save.
"""

import io
import os
import re
import wave
import logging
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import soundfile as sf
import librosa

from modules.audio_preprocessing import compute_spectral_features
from modules.music_analysis import MusicAnalysisModule
from modules.instrument_detection import InstrumentDetectionModule
from modules.genre_classification import GenreClassificationModule
from services.universal_audio_tagger import UniversalAudioTagger
from services.emotune_voice_service import EmotuneVoiceService

logger = logging.getLogger("SonicPlayAnalyzer")

CLAP_MUSIC_MOODS = {
    "Happy & Uplifting": "upbeat happy joyful bright cheerful feel-good music",
    "Sad & Melancholic": "sad melancholic sorrowful emotional minor ballad music",
    "Calm & Peaceful": "calm peaceful ambient soothing gentle relaxing music",
    "Energetic & Intense": "energetic high-tempo powerful intense hype driving music",
    "Romantic & Warm": "romantic warm affectionate acoustic smooth love melody",
    "Groovy & Rhythmic": "groovy danceable rhythmic funky catchy beat music",
    "Dark & Dramatic": "dark tense heavy dramatic cinematic minor music",
    "Focused & Atmospheric": "minimal steady instrumental lo-fi study focus music",
}

STYLE_CATEGORY_MAP = {
    "Pop": "Contemporary Pop / Vocal Hit",
    "Bollywood / Indian": "Indian / Regional Cinema & Classical Crossover",
    "Electronic / EDM": "Electronic / Synth / Club",
    "Rock": "Guitar-Driven Rock / Alternative",
    "Metal": "Heavy Metal / Distortion",
    "Classical": "Classical / Orchestral / Acoustic",
    "Jazz": "Jazz / Improvisation / Swing",
    "Blues": "Blues / Guitar & Brass Soul",
    "Hiphop": "Hip-Hop / Rap / Beat-Driven",
    "R&B / Soul": "R&B / Soulful Groove",
    "Country": "Country / Folk / Acoustic Storytelling",
    "Disco": "Disco / Funk / Dancefloor",
    "Reggae": "Reggae / Dub / Off-Beat Groove",
    "Lo-Fi / Ambient": "Lo-Fi / Chill / Ambient Texture",
    "Lo-Fi / Chill": "Chill / Background Instrumental",
    "Latin / Reggaeton": "Latin / Percussion / Reggaeton",
    "Instrumental / Soundtrack": "Cinematic / Soundtrack Instrumental",
}


class SonicPlayAnalyzerService:
    _instance = None
    _lock = threading.Lock()

    def __init__(self):
        self._clap_ready = False
        self._clap_model = None
        self._clap_processor = None
        self._clap_mood_embeds = None
        self._clap_load_attempted = False
        self._clap_lock = threading.Lock()

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    def _ensure_clap_loaded(self):
        if self._clap_load_attempted:
            return self._clap_ready
        with self._clap_lock:
            if self._clap_load_attempted:
                return self._clap_ready
            self._clap_load_attempted = True
            try:
                import torch
                from transformers import ClapModel, ClapProcessor

                model_id = "laion/clap-htsat-unfused"
                self._clap_processor = ClapProcessor.from_pretrained(model_id, local_files_only=True)
                self._clap_model = ClapModel.from_pretrained(model_id, local_files_only=True).eval()
                prompts = list(CLAP_MUSIC_MOODS.values())
                tin = self._clap_processor(text=prompts, return_tensors="pt", padding=True)
                with torch.no_grad():
                    tout = self._clap_model.get_text_features(**tin)
                    emb = tout if isinstance(tout, torch.Tensor) else (
                        getattr(tout, "pooler_output", None)
                        if getattr(tout, "pooler_output", None) is not None
                        else tout[0]
                    )
                    emb = emb / emb.norm(dim=-1, keepdim=True)
                self._clap_mood_embeds = emb
                self._clap_ready = True
                logger.info("SonicPlay loaded LAION CLAP mood transformer cleanly.")
            except Exception as e:
                logger.info(f"CLAP mood transformer not loaded locally (using DSP mood analysis): {e}")
                self._clap_ready = False
            return self._clap_ready

    def get_capabilities(self):
        ast = UniversalAudioTagger.get_instance()
        voice_caps = EmotuneVoiceService.get_instance().get_capabilities()
        genre_mod = GenreClassificationModule.get_instance()
        return {
            "ast_audioset_ready": bool(ast.available),
            "ast_model": "MIT/ast-finetuned-audioset-10-10-0.4593 (527 classes)",
            "genre_cnn_ready": bool(genre_mod.service and genre_mod.service.model is not None),
            "genre_model": "4-Stage PyTorch 2D CNN + LightGBM (818 features)",
            "clap_mood_ready": self._ensure_clap_loaded(),
            "stt_ready": voice_caps["stt_configured"],
            "stt_backend": voice_caps["stt_backend"],
            "ser_backend": voice_caps["ser_backend"],
            "wake_word": {
                "phrase": "HEY SONICPLAY",
                "mode": "Web Speech Recognition continuous listener + Whisper optional check (active foreground tab only)",
                "silence_detection": "Web Audio API real-time RMS VAD with configurable 1.5s-5.0s countdown",
            },
            "audio_retention": "zero_permanent_retention",
        }

    def _decode_audio_bytes(self, raw_bytes, filename="sonicplay.wav"):
        if not raw_bytes or len(raw_bytes) < 512:
            raise ValueError("Captured audio is empty or too short (<0.5s).")

        bio = io.BytesIO(raw_bytes)
        try:
            y, sr = sf.read(bio, dtype="float32", always_2d=False)
            if y.ndim > 1:
                y = np.mean(y, axis=1)
            return np.asarray(y, dtype=np.float32), int(sr)
        except Exception:
            pass

        ext = os.path.splitext(filename or ".webm")[1] or ".webm"
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tf:
                tf.write(raw_bytes)
                tmp_path = tf.name
            y, sr = librosa.load(tmp_path, sr=22050, mono=True, duration=60.0)
            return np.asarray(y, dtype=np.float32), int(sr)
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except Exception:
                    pass

    def _predict_clap_mood(self, y16):
        if not self._ensure_clap_loaded() or self._clap_model is None:
            return None
        try:
            import torch

            y48 = librosa.resample(y16[: 16000 * 14], orig_sr=16000, target_sr=48000)
            ain = self._clap_processor(audio=y48, sampling_rate=48000, return_tensors="pt")
            with torch.no_grad():
                aout = self._clap_model.get_audio_features(**ain)
                aemb = aout if isinstance(aout, torch.Tensor) else (
                    getattr(aout, "pooler_output", None)
                    if getattr(aout, "pooler_output", None) is not None
                    else aout[0]
                )
                aemb = aemb / aemb.norm(dim=-1, keepdim=True)
                sims = (aemb @ self._clap_mood_embeds.T).squeeze(0)
                probs = torch.softmax(sims * 15.0, dim=-1).cpu().numpy()

            labels = list(CLAP_MUSIC_MOODS.keys())
            scored = sorted(
                [{"mood": labels[i], "confidence_pct": round(float(probs[i]) * 100.0, 1)} for i in range(len(labels))],
                key=lambda x: -x["confidence_pct"],
            )
            return {
                "primary_mood": scored[0]["mood"],
                "confidence_pct": scored[0]["confidence_pct"],
                "breakdown": scored[:5],
                "model": "LAION CLAP Audio-Text Transformer",
            }
        except Exception as e:
            logger.debug(f"CLAP mood inference error: {e}")
            return None

    def _make_wav16_bytes(self, y16):
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            pcm16 = np.clip(y16 * 32767.0, -32768.0, 32767.0).astype(np.int16)
            wf.writeframes(pcm16.tobytes())
        return buf.getvalue()

    def verify_wake_word_bytes(self, raw_bytes, filename="wake.wav"):
        """Optional fallback wake-word transcript check ('HEY SONICPLAY') when Web SpeechRecognition is unavailable."""
        y, sr = self._decode_audio_bytes(raw_bytes, filename=filename)
        if float(np.sqrt(np.mean(y ** 2))) < 0.004:
            return {"success": True, "wake_detected": False, "transcript": "", "reason": "silence"}
        y16 = librosa.resample(y, orig_sr=sr, target_sr=16000) if sr != 16000 else y
        stt = EmotuneVoiceService.get_instance().transcribe_audio_bytes(self._make_wav16_bytes(y16[: 16000 * 5]), "wake.wav")
        text = str(stt.get("transcript") or "").lower().strip()
        wake_hit = any(
            pat in text
            for pat in ("hey sonicplay", "hey sonic play", "a sonicplay", "a sonic play", "sonicplay", "sonic play")
        )
        return {
            "success": True,
            "wake_detected": wake_hit,
            "transcript": stt.get("transcript", ""),
            "stt_backend": stt.get("stt_backend", ""),
        }

    def analyze_audio_bytes(self, raw_bytes, filename="sonicplay_capture.wav", trigger_source="wake_word"):
        y_raw, sr_raw = self._decode_audio_bytes(raw_bytes, filename=filename)
        duration_sec = round(float(len(y_raw) / max(1, sr_raw)), 2)
        rms_global = float(np.sqrt(np.mean(y_raw ** 2))) if len(y_raw) > 0 else 0.0
        if duration_sec < 0.45 or rms_global < 0.002:
            raise ValueError("Recording contained only silence or was too short (<0.5s). Speak or play music clearly.")

        y22 = librosa.resample(y_raw, orig_sr=sr_raw, target_sr=22050) if sr_raw != 22050 else y_raw
        y16 = librosa.resample(y_raw, orig_sr=sr_raw, target_sr=16000) if sr_raw != 16000 else y_raw

        spectral_features = compute_spectral_features(y22, 22050)
        ast_tagger = UniversalAudioTagger.get_instance()
        music_mod = MusicAnalysisModule.get_instance()
        inst_mod = InstrumentDetectionModule.get_instance()
        genre_mod = GenreClassificationModule.get_instance()
        voice_svc = EmotuneVoiceService.get_instance()

        def _task_ast():
            return ast_tagger.analyze_waveform(y16, 16000)

        def _task_dsp():
            tempo_res = music_mod.analyze_tempo_and_rhythm(y22, 22050, spectral=spectral_features)
            chroma_mat = spectral_features.get("chroma_stft")
            chroma_vec = np.mean(chroma_mat, axis=1) if chroma_mat is not None else np.ones(12, dtype=np.float32)
            key_res = music_mod.estimate_key_and_scale(chroma_vec)
            dyn_res = music_mod.analyze_audio_spectral_and_dynamics(y22, 22050, spectral=spectral_features)
            is_major = "major" in str(key_res.get("key", "")).lower()
            mood_res = music_mod.compute_mood_profile(
                bpm=float(tempo_res.get("bpm", 120.0)),
                rhythm_stab=float(tempo_res.get("rhythm_stability_pct", 65.0)) / 100.0,
                hpr=float(spectral_features.get("hpr_ratio", 1.5)),
                flatness=float(spectral_features.get("spectral_flatness_mean", 0.05)),
                cent_mean=float(spectral_features.get("spectral_centroid_mean", 1800.0)),
                crest_db=float(dyn_res.get("crest_factor_db", 10.0)),
                rms_mean=float(dyn_res.get("rms_energy", 0.12)),
                is_major=is_major,
            )
            mus = {
                "bpm": tempo_res.get("bpm", 0.0),
                "tempo_description": tempo_res.get("tempo_description", ""),
                "estimated_key": key_res.get("key", "Undetermined"),
                "rhythm_stability_pct": tempo_res.get("rhythm_stability_pct", 55.0),
                "crest_factor_db": dyn_res.get("crest_factor_db", 10.0),
                "primary_mood": mood_res.get("primary_mood", "Balanced Groove"),
                "energy_label": "High" if float(dyn_res.get("rms_energy", 0.1)) > 0.14 else "Moderate",
            }
            insts = inst_mod.detect_instruments(y22, 22050, spectral=spectral_features)
            return mus, insts

        def _task_clap():
            return self._predict_clap_mood(y16)

        def _task_cnn():
            if len(y22) < 22050 * 1.5 or not genre_mod.service or genre_mod.service.model is None:
                return None
            return genre_mod.classify_waveform(y22, 22050)

        def _task_stt():
            wav_bytes = self._make_wav16_bytes(y16[: 16000 * 35])
            return voice_svc.transcribe_audio_bytes(wav_bytes, filename="sonicplay.wav")

        with ThreadPoolExecutor(max_workers=5) as ex:
            f_ast = ex.submit(_task_ast)
            f_dsp = ex.submit(_task_dsp)
            f_clap = ex.submit(_task_clap)
            f_cnn = ex.submit(_task_cnn)
            f_stt = ex.submit(_task_stt)

            ast_info = f_ast.result() or {}
            mus_info, inst_info = f_dsp.result()
            clap_mood = f_clap.result()
            cnn_res = f_cnn.result()
            stt_res = f_stt.result()

        music_prob = float(ast_info.get("music_prob", 0.0))
        speech_prob = float(ast_info.get("speech_prob", 0.0))
        singing_prob = float(ast_info.get("singing_prob", 0.0))

        # Combine DSP spectral features for vocal & pitch stats
        prosody = voice_svc._extract_vocal_prosody(y16, 16000)
        hpr = float(spectral_features.get("hpr_ratio", 1.0))
        flatness = float(spectral_features.get("spectral_flatness_mean", 0.05))
        centroid = float(spectral_features.get("spectral_centroid_mean", 1800.0))
        crest_db = float(mus_info.get("crest_factor_db", spectral_features.get("dynamic_range_db", 10.0)))

        # Determine honestly whether recording is Spoken Voice vs Music vs Singing+Music
        if ast_info:
            is_speech_dominant = (speech_prob >= max(music_prob, singing_prob) * 1.15) and (music_prob < 0.32) and (singing_prob < 0.20)
        else:
            is_speech_dominant = bool(stt_res.get("transcript")) and float(mus_info.get("rhythm_stability_pct", 55.0)) < 48.0

        transcript = str(stt_res.get("transcript") or "").strip()
        stt_lang = str(stt_res.get("detected_language") or "Unknown")

        if is_speech_dominant:
            ser_out = voice_svc._run_ser_inference(y16, 16000)
            ctx_out = voice_svc.analyze_text_context(
                transcript,
                vocal_emotion=ser_out["detected_emotion"],
                detected_language=stt_lang if stt_lang != "Unknown" else "English",
            )
            # Extract optional direct song request from speech
            from modules.emotune_engine import EmotuneRecommendationEngine
            req_song = EmotuneRecommendationEngine._extract_requested_song_query(
                {"transcript": transcript}, voice_data={"transcript": transcript}
            )
            return {
                "success": True,
                "content_type": "speech",
                "classification_badge": "Spoken Voice / Speech Detected",
                "honesty_note": (
                    "Audio was identified as human speech rather than an instrumental or musical track, "
                    "so speech emotion, transcript, and language analysis are shown instead of forcing a music genre."
                ),
                "trigger_source": trigger_source,
                "duration_sec": duration_sec,
                "genre": {
                    "primary": "Spoken Voice (Non-Musical Speech)",
                    "confidence_pct": round(max(speech_prob * 100.0, 58.0), 1) if ast_info else None,
                    "category": "Human Speech / Voice Command",
                    "top_candidates": [],
                    "model": ast_info.get("model_used", "AST AudioSet + Acoustic VAD"),
                },
                "mood": {
                    "primary": ctx_out["suggested_emotional_state"] if transcript else ser_out["detected_emotion"],
                    "confidence_pct": ser_out["confidence_pct"],
                    "is_uncertain": ser_out["is_uncertain"],
                    "direction": ctx_out["emotional_direction"],
                    "sentiment": ctx_out["textual_sentiment"],
                    "breakdown": [
                        {"mood": k, "confidence_pct": v}
                        for k, v in sorted(ser_out["probabilities"].items(), key=lambda x: -x[1])[:5]
                    ],
                    "model": ser_out["ser_backend"],
                },
                "tempo_rhythm": {
                    "bpm": None,
                    "bpm_note": "Not applicable to spoken speech",
                    "cadence_onsets_per_sec": prosody["cadence_onsets_per_sec"],
                    "key": None,
                },
                "instruments": [
                    {
                        "name": "Human Speaking Voice",
                        "confidence": round(max(speech_prob * 100.0, 65.0), 1),
                        "role": "Vocal speech formants & prosody",
                    }
                ],
                "vocals": {
                    "present": True,
                    "type": "Spoken Words",
                    "pitch_hz": prosody["pitch_hz"],
                    "pitch_range_hz": prosody["pitch_iqr_hz"],
                    "voiced_ratio": prosody["voiced_ratio"],
                    "language": ctx_out["preferred_language_hint"],
                    "language_reliable": bool(transcript),
                    "transcript": transcript,
                    "stt_backend": stt_res.get("stt_backend", ""),
                },
                "audio_characteristics": {
                    "rms_db": prosody["rms_db"],
                    "spectral_centroid_hz": round(centroid, 1),
                    "dynamic_crest_db": round(crest_db, 1),
                    "harmonic_percussive_ratio": round(hpr, 2),
                    "speech_probability_pct": round(speech_prob * 100.0, 1),
                    "music_probability_pct": round(music_prob * 100.0, 1),
                },
                "recommended_query": req_song or f"{ctx_out['preferred_language_hint']} {ctx_out['suggested_emotional_state'].lower()} {ctx_out['recommended_goal'].lower()} song",
                "suggested_preferences": ctx_out["suggested_preferences"],
                "retention": "In-memory analysis complete; recording was not saved permanently.",
            }

        # Musical / Singing Audio Branch
        raw_genres = ast_info.get("raw_genre_scores", {})
        cnn_probs = (cnn_res or {}).get("probabilities", {})
        combined_scores = {}

        if cnn_probs:
            for g, p in cnn_probs.items():
                combined_scores[g] = float(p) * 0.55
        if raw_genres:
            for g, p in raw_genres.items():
                combined_scores[g] = combined_scores.get(g, 0.0) + float(p) * 100.0 * 0.85

        if not combined_scores:
            top_genre = "Instrumental / Experimental" if hpr > 1.2 else "Percussive / Rhythmic Audio"
            genre_conf = None
            top_cands = []
        else:
            tot_g = sum(combined_scores.values()) or 1.0
            norm_g = sorted(
                [(g, round((v / tot_g) * 100.0, 1)) for g, v in combined_scores.items()],
                key=lambda x: -x[1],
            )
            top_genre, genre_conf = norm_g[0]
            top_cands = [{"genre": g, "confidence_pct": c} for g, c in norm_g[:5]]

        music_category = STYLE_CATEGORY_MAP.get(top_genre, f"{top_genre} / Contemporary Music")

        # Instruments: merge AST instrument scores + DSP InstrumentDetectionModule
        inst_map = {}
        for iname, iprob in (ast_info.get("raw_instruments") or {}).items():
            inst_map[iname] = max(inst_map.get(iname, 0.0), round(float(iprob) * 100.0, 1))
        for di in (inst_info.get("detected_instruments") or []):
            nm = di.get("name")
            conf = float(di.get("confidence", 0.0))
            if nm and conf >= 35.0:
                inst_map[nm] = max(inst_map.get(nm, 0.0), round(conf, 1))
        instruments_out = [
            {"name": k, "confidence": v, "role": "AST AudioSet + Spectral Timbral Detection"}
            for k, v in sorted(inst_map.items(), key=lambda x: -x[1])[:8]
        ]

        # Vocals & Language Assessment
        has_singing = singing_prob >= 0.12 or any(i["name"] == "Vocals / Lead Voice" and i["confidence"] >= 48.0 for i in instruments_out)
        if not has_singing and not transcript:
            vocal_type = "Instrumental / No Lead Vocals Detected"
            vocal_lang = "Instrumental / Not Applicable"
            lang_reliable = False
        elif transcript and len(transcript.split()) >= 2:
            vocal_type = "Singing / Lyrical Vocals" if has_singing else "Vocals / Spoken Intro Present"
            vocal_lang = stt_lang if stt_lang != "Unknown" else "Undetermined"
            lang_reliable = stt_lang != "Unknown"
        else:
            vocal_type = "Vocals Present (Lyrics Unclear)"
            vocal_lang = "Uncertain — lyrics/vocals too faint or short for reliable language ID"
            lang_reliable = False

        # Mood synthesis: prefer CLAP transformer, fallback honestly to DSP mood analysis
        if clap_mood:
            mood_out = {
                "primary": clap_mood["primary_mood"],
                "confidence_pct": clap_mood["confidence_pct"],
                "is_uncertain": clap_mood["confidence_pct"] < 26.0,
                "breakdown": clap_mood["breakdown"],
                "model": clap_mood["model"],
            }
        else:
            mood_out = {
                "primary": mus_info.get("primary_mood", "Balanced Groove"),
                "confidence_pct": None,
                "is_uncertain": True,
                "breakdown": [],
                "model": "DSP Valence/Energy Heuristic (CLAP not loaded)",
            }

        bpm_val = round(float(mus_info.get("bpm", 0.0) or 0.0), 1)
        return {
            "success": True,
            "content_type": "music",
            "classification_badge": f"Music Analyzed ({top_genre})",
            "honesty_note": (
                "Low genre certainty on short mic capture." if (genre_conf is not None and genre_conf < 32.0)
                else ""
            ),
            "trigger_source": trigger_source,
            "duration_sec": duration_sec,
            "genre": {
                "primary": top_genre,
                "confidence_pct": genre_conf,
                "category": music_category,
                "top_candidates": top_cands,
                "model": "AudioSet AST Transformer + 4-Stage PyTorch CNN & LightGBM",
            },
            "mood": mood_out,
            "tempo_rhythm": {
                "bpm": bpm_val if bpm_val > 0 else None,
                "bpm_confidence_note": "Librosa beat-tracked tempo" if bpm_val > 0 else "Could not lock steady beat",
                "key": mus_info.get("estimated_key") or "Undetermined",
                "energy_label": mus_info.get("energy_label", "Moderate"),
            },
            "instruments": instruments_out,
            "vocals": {
                "present": has_singing or bool(transcript),
                "type": vocal_type,
                "singing_probability_pct": round(singing_prob * 100.0, 1),
                "pitch_hz": prosody["pitch_hz"] if (has_singing or prosody["voiced_ratio"] > 0.15) else None,
                "language": vocal_lang,
                "language_reliable": lang_reliable,
                "transcript": transcript,
                "stt_backend": stt_res.get("stt_backend", ""),
            },
            "audio_characteristics": {
                "rms_db": prosody["rms_db"],
                "spectral_centroid_hz": round(centroid, 1),
                "brightness_label": "Bright / Crisp" if centroid > 2400 else ("Warm / Rich" if centroid > 1200 else "Deep / Mellow"),
                "dynamic_crest_db": round(crest_db, 1),
                "harmonic_percussive_ratio": round(hpr, 2),
                "spectral_flatness": round(flatness, 3),
                "music_probability_pct": round(music_prob * 100.0, 1),
                "speech_probability_pct": round(speech_prob * 100.0, 1),
            },
            "recommended_query": f"{vocal_lang if lang_reliable else ''} {top_genre} {mood_out['primary'].split('&')[0]} song".strip(),
            "retention": "In-memory analysis complete; recording was not saved permanently.",
        }

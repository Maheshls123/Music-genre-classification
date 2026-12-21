"""
Universal Open-World Audio Tagger powered by AudioSet AST
(MIT/ast-finetuned-audioset-10-10-0.4593 — 527 classes trained on 2M+ tracks).
Provides real speech-vs-music separation, 25+ global/modern genre affinities,
and supervised instrument detection without needing filenames or internet access.
"""

import logging
import warnings
import numpy as np
import torch
import soxr

logger = logging.getLogger("UniversalAudioTagger")

AST_MODEL_ID = "MIT/ast-finetuned-audioset-10-10-0.4593"

# Map AudioSet labels -> normalized modern/global genre names
AUDIOSET_GENRE_MAP = {
    "Pop music": "Pop",
    "Teen pop": "Pop",
    "Dance-pop": "Pop",
    "Rock music": "Rock",
    "Rock and roll": "Rock",
    "Alternative rock": "Rock",
    "Punk rock": "Rock",
    "Psychedelic rock": "Rock",
    "Progressive rock": "Rock",
    "Grunge": "Rock",
    "Heavy metal": "Metal",
    "Hip hop music": "Hiphop",
    "Beatboxing": "Hiphop",
    "Classical music": "Classical",
    "Opera": "Classical",
    "Jazz": "Jazz",
    "Swing music": "Jazz",
    "Blues": "Blues",
    "Country": "Country",
    "Bluegrass": "Country",
    "Folk music": "Country",
    "Disco": "Disco",
    "Funk": "Disco",
    "Reggae": "Reggae",
    "Ska": "Reggae",
    "Rhythm and blues": "R&B / Soul",
    "Soul music": "R&B / Soul",
    "Electronic music": "Electronic / EDM",
    "House music": "Electronic / EDM",
    "Techno": "Electronic / EDM",
    "Dubstep": "Electronic / EDM",
    "Trance music": "Electronic / EDM",
    "Electronica": "Electronic / EDM",
    "Electronic dance music": "Electronic / EDM",
    "Drum and bass": "Electronic / EDM",
    "Music of Bollywood": "Bollywood / Indian",
    "Carnatic music": "Bollywood / Indian",
    "Music of Asia": "World / Asian",
    "Music of Latin America": "Latin / Reggaeton",
    "Salsa music": "Latin / Reggaeton",
    "Flamenco": "Acoustic / Flamenco",
    "Music of Africa": "Afrobeat / World",
    "Afrobeat": "Afrobeat / World",
    "Middle Eastern music": "World / Middle Eastern",
    "Soundtrack music": "Instrumental / Soundtrack",
    "Theme music": "Instrumental / Soundtrack",
    "Background music": "Lo-Fi / Chill",
    "Ambient music": "Lo-Fi / Ambient",
    "New-age music": "Lo-Fi / Ambient",
}

AUDIOSET_INSTRUMENT_MAP = {
    "Piano": "Piano",
    "Keyboard (musical)": "Piano",
    "Electric piano": "Piano",
    "Acoustic guitar": "Acoustic Guitar",
    "Electric guitar": "Electric Guitar",
    "Guitar": "Acoustic Guitar",
    "Bass guitar": "Bass Guitar",
    "Drum kit": "Drums",
    "Snare drum": "Drums",
    "Bass drum": "Drums",
    "Drum": "Drums",
    "Drum machine": "Electronic Drums",
    "Synthesizer": "Synthesizer",
    "Violin, fiddle": "Violin",
    "Bowed string instrument": "Violin",
    "Cello": "Cello",
    "Double bass": "Cello",
    "Flute": "Flute",
    "Wind instrument, woodwind instrument": "Flute",
    "Saxophone": "Saxophone",
    "Trumpet": "Trumpet",
    "Trombone": "Brass Section",
    "French horn": "Brass Section",
    "Brass instrument": "Brass Section",
    "Sitar": "Veena",
    "Plucked string instrument": "Veena",
    "Timpani": "Timpani",
    "Tabla": "Tabla",
    "Singing": "Vocals / Lead Voice",
    "Female singing": "Vocals / Lead Voice",
    "Male singing": "Vocals / Lead Voice",
    "Choir": "Vocals / Lead Voice",
}


class UniversalAudioTagger:
    _instance = None

    def __init__(self):
        self.extractor = None
        self.model = None
        self.id2label = {}
        self.available = False
        self._load_model()

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _load_model(self):
        try:
            from transformers import ASTFeatureExtractor, ASTForAudioClassification
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                try:
                    self.extractor = ASTFeatureExtractor.from_pretrained(AST_MODEL_ID, local_files_only=True)
                    base_model = ASTForAudioClassification.from_pretrained(AST_MODEL_ID, local_files_only=True).eval()
                except Exception:
                    self.extractor = ASTFeatureExtractor.from_pretrained(AST_MODEL_ID)
                    base_model = ASTForAudioClassification.from_pretrained(AST_MODEL_ID).eval()

                self.id2label = base_model.config.id2label
                try:
                    self.model = torch.ao.quantization.quantize_dynamic(
                        base_model, {torch.nn.Linear}, dtype=torch.qint8
                    )
                except Exception:
                    self.model = base_model
            self.available = True
            logger.info("Loaded quantized AudioSet AST universal model.")
        except Exception as e:
            logger.warning(f"AudioSet AST unavailable (running CNN+LightGBM mode): {e}")
            self.available = False

    def analyze_waveform(self, y, sr):
        """
        Runs 10s middle-anchor AudioSet classification on preloaded audio (already in RAM).
        Returns empty dict cleanly when AST is unavailable.
        """
        if not self.available or self.model is None or y is None or len(y) == 0:
            return {}

        try:
            y_arr = np.asarray(y, dtype=np.float32)
            if y_arr.ndim > 1:
                y_arr = np.mean(y_arr, axis=1)
            y16 = soxr.resample(y_arr, sr, 16000) if sr != 16000 else y_arr

            target_len = 16000 * 10
            if len(y16) > target_len:
                start = int(0.42 * (len(y16) - target_len))
                chunk = y16[start:start + target_len]
            else:
                chunk = y16

            inputs = self.extractor(chunk, sampling_rate=16000, return_tensors="pt")
            with torch.no_grad():
                logits = self.model(**inputs).logits
                probs = torch.sigmoid(logits).squeeze(0).cpu().numpy()

            music_prob = 0.0
            speech_prob = 0.0
            singing_prob = 0.0
            raw_genres = {}
            raw_instruments = {}

            for idx, p_val in enumerate(probs):
                p = float(p_val)
                lbl = self.id2label.get(idx, "")
                if lbl == "Music":
                    music_prob = p
                elif lbl in ("Speech", "Narration, monologue", "Conversation", "Speech synthesizer"):
                    speech_prob = max(speech_prob, p)
                elif lbl in ("Singing", "Female singing", "Male singing"):
                    singing_prob = max(singing_prob, p)

                if lbl in AUDIOSET_GENRE_MAP and p >= 0.025:
                    g_key = AUDIOSET_GENRE_MAP[lbl]
                    raw_genres[g_key] = max(raw_genres.get(g_key, 0.0), p)

                if lbl in AUDIOSET_INSTRUMENT_MAP and p >= 0.04:
                    inst_name = AUDIOSET_INSTRUMENT_MAP[lbl]
                    raw_instruments[inst_name] = max(raw_instruments.get(inst_name, 0.0), p)

            is_speech_dominant = speech_prob >= 0.45 and music_prob < 0.35

            top_genres = sorted(
                [{"genre": k, "score": round(v * 100.0, 1)} for k, v in raw_genres.items()],
                key=lambda x: x["score"],
                reverse=True,
            )[:5]

            top_instruments = sorted(
                [{"instrument": k, "score": round(v * 100.0, 1)} for k, v in raw_instruments.items()],
                key=lambda x: x["score"],
                reverse=True,
            )[:8]

            return {
                "available": True,
                "music_prob": round(music_prob, 3),
                "speech_prob": round(speech_prob, 3),
                "singing_prob": round(singing_prob, 3),
                "is_speech_dominant": is_speech_dominant,
                "top_genres": top_genres,
                "raw_genre_scores": {k: round(v * 100.0, 1) for k, v in raw_genres.items()},
                "top_instruments": top_instruments,
                "raw_instrument_scores": {k: round(v * 100.0, 1) for k, v in raw_instruments.items()},
            }
        except Exception as e:
            logger.debug(f"AST analysis skipped: {e}")
            return {}

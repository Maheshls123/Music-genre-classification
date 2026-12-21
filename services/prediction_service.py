"""
Prediction Service for Music Genre Classification
Loads trained PyTorch CNN model, extracts 3-second Log-Mel spectrogram batches,
and executes fast full-song genre inference in milliseconds.
"""

import os
import sys
import uuid
import numpy as np
import torch

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from models.cnn_model import MusicGenreCNN
from preprocessing.audio_processor import AudioProcessor, GENRES, IDX_TO_GENRE, extract_dct_spectral_features


class ModelNotAvailableError(Exception):
    """Raised when the trained CNN checkpoint cannot be loaded."""
    pass


class PredictionService:
    _instance = None

    def __init__(self, model_path=None):
        if model_path is None:
            model_path = os.path.join(PROJECT_ROOT, "models", "best_model.pth")
        self.model_path = model_path
        self.lgbm_path = os.path.join(PROJECT_ROOT, "models", "lgbm_genre.joblib")
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        if self.device.type == "cpu":
            torch.set_num_threads(min(8, os.cpu_count() or 4))
        self.processor = AudioProcessor()
        self.model = None
        self.lgbm_model = None
        self._load_model()

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _load_model(self):
        if not os.path.exists(self.model_path):
            print(f"[PredictionService] Checkpoint not found at {self.model_path}. Model uninitialized.")
            self.model = None
            return

        try:
            model = MusicGenreCNN(num_classes=len(GENRES))
            state_dict = torch.load(self.model_path, map_location=self.device, weights_only=True)
            model.load_state_dict(state_dict)
            model.to(self.device)
            model.eval()
            self.model = model
            print(f"[PredictionService] Successfully loaded CNN checkpoint on {self.device}")
            if os.path.exists(self.lgbm_path):
                import joblib
                self.lgbm_model = joblib.load(self.lgbm_path)
                print("[PredictionService] Loaded LightGBM DCT-MFCC ensemble classifier")
        except Exception as e:
            print(f"[PredictionService] Error loading model: {e}")
            self.model = None

    def is_ready(self):
        return self.model is not None

    def reload(self):
        self._load_model()
        return self.is_ready()

    def classify_from_waveform(self, y, sr, mel_db=None, spec_out_path=None, content_info=None):
        """
        Runs fast batched CNN genre inference directly from an already-loaded waveform
        without redundant disk reads or duplicate external API calls.
        """
        if self.model is None:
            self._load_model()
            if self.model is None:
                raise ModelNotAvailableError(
                    "Trained model checkpoint ('best_model.pth') is not available yet. "
                    "Please run the model training pipeline first."
                )

        if sr != self.processor.sample_rate:
            try:
                import soxr
                y = soxr.resample(y, sr, self.processor.sample_rate).astype(np.float32)
            except Exception:
                import torchaudio
                y = torchaudio.transforms.Resample(sr, self.processor.sample_rate)(
                    torch.from_numpy(y).unsqueeze(0)
                ).squeeze(0).numpy()
            sr = self.processor.sample_rate

        duration = float(len(y) / sr)

        # Render spectrogram PNG via Pillow if target path requested
        spectrogram_url = ""
        if spec_out_path:
            if mel_db is not None:
                self.processor.render_spectrogram_from_db(mel_db, duration, spec_out_path)
            else:
                self.processor.generate_spectrogram_from_waveform(y, sr, spec_out_path)

        # Compute or reuse full-song Mel spectrogram and slice strictly 1 window per second (0s..end)
        if mel_db is None:
            mel_db = self.processor.extract_mel_spectrogram(y, sr)

        slices, slice_meta = self.processor.extract_1s_windows_from_mel_db(y, sr=sr, mel_db=mel_db)
        if len(slices) == 0:
            raise ValueError("Could not extract any valid slices from the audio file.")

        slices_arr = np.asarray(slices, dtype=np.float32)
        tensor_slices = torch.tensor(slices_arr, dtype=torch.float32).unsqueeze(1).to(self.device)

        self.model.eval()
        with torch.no_grad():
            slice_probs = self.model.predict_proba(tensor_slices).cpu().numpy()

        if self.lgbm_model is not None:
            try:
                lgb_feats = extract_dct_spectral_features(slices_arr)
                lgb_probs = self.lgbm_model.predict_proba(lgb_feats)
                slice_probs = 0.65 * slice_probs + 0.35 * lgb_probs
            except Exception as e:
                print(f"[PredictionService] LightGBM blend skipped: {e}")

        # Energy-weighted ensemble across all 1-second windows (downweights quiet pauses cleanly)
        slice_energies = np.array(
            [max(0.015, float(m.get("rms_val", np.std(s)))) for s, m in zip(slices, slice_meta)],
            dtype=np.float32
        )
        weights = slice_energies / np.sum(slice_energies)
        avg_probs = np.sum(slice_probs * weights[:, None], axis=0)

        top_idx = int(np.argmax(avg_probs))
        top_genre = IDX_TO_GENRE[top_idx]
        top_confidence = float(avg_probs[top_idx] * 100.0)

        genre_distribution = {
            GENRES[idx].capitalize(): round(float(avg_probs[idx] * 100.0), 2)
            for idx in range(len(GENRES))
        }
        sorted_distribution = dict(sorted(genre_distribution.items(), key=lambda item: item[1], reverse=True))

        timeline = []
        for i in range(len(slices)):
            probs_dict = {
                GENRES[g_idx].capitalize(): round(float(slice_probs[i, g_idx] * 100.0), 2)
                for g_idx in range(len(GENRES))
            }
            top_slice_idx = int(np.argmax(slice_probs[i]))
            meta_i = slice_meta[i]
            timeline.append({
                "index": i,
                "second": meta_i.get("second", i),
                "timestamp": meta_i["timestamp"],
                "start_sec": meta_i["start_sec"],
                "end_sec": meta_i["end_sec"],
                "top_genre": IDX_TO_GENRE[top_slice_idx].capitalize(),
                "top_prob": round(float(slice_probs[i, top_slice_idx] * 100.0), 2),
                "rms_db": meta_i.get("rms_db", -20.0),
                "energy_pct": meta_i.get("energy_pct", 50.0),
                "is_silent": meta_i.get("is_silent", False),
                "state": meta_i.get("state", "Active Music"),
                "probabilities": probs_dict
            })

        return {
            "predicted_genre": top_genre.capitalize(),
            "confidence": round(top_confidence, 2),
            "probabilities": sorted_distribution,
            "num_slices_evaluated": len(slices),
            "coverage_percent": 100.0,
            "timeline": timeline,
            "spectrogram_url": spectrogram_url
        }

    def predict(self, audio_path, output_spectrogram_dir=None):
        """
        Backward-compatible standalone prediction helper using single-load waveform inference.
        """
        if not os.path.exists(audio_path):
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        y, sr = self.processor.load_audio(audio_path)
        meta = self.processor.extract_audio_metadata_from_waveform(y, sr)

        spec_id = f"spec_{uuid.uuid4().hex[:10]}.png"
        if output_spectrogram_dir is None:
            output_spectrogram_dir = os.path.join(PROJECT_ROOT, "static", "generated", "spectrograms")
        os.makedirs(output_spectrogram_dir, exist_ok=True)
        spec_file_path = os.path.join(output_spectrogram_dir, spec_id)

        cnn_res = self.classify_from_waveform(y, sr, spec_out_path=spec_file_path)
        spectrogram_url = f"/static/generated/spectrograms/{spec_id}"

        return {
            "predicted_genre": cnn_res["predicted_genre"],
            "confidence": cnn_res["confidence"],
            "probabilities": cnn_res["probabilities"],
            "spectrogram_url": spectrogram_url,
            "audio_metadata": meta,
            "num_slices_evaluated": cnn_res["num_slices_evaluated"],
            "coverage_percent": 100.0,
            "timeline": cnn_res["timeline"],
            "acoustic_dna": meta.get("acoustic_dna", {}),
            "disclaimer": (
                "Note: Model confidence reflects learned statistical patterns and spectral textures "
                "from the GTZAN dataset, evaluated across 100% of the track duration."
            )
        }

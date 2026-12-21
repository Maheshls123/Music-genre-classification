"""
Deep Learning Music Genre Classification Module
Runs the PyTorch CNN model across full-song sliding-window temporal slices
with continuous ensemble aggregation.
"""

from services.prediction_service import PredictionService, ModelNotAvailableError


class GenreClassificationModule:
    _instance = None

    def __init__(self):
        self.service = PredictionService.get_instance()

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def classify_genre(self, audio_path):
        """
        Classifies genre across the full recording from an audio path.
        """
        return self.service.predict(audio_path)

    def classify_waveform(self, y, sr, mel_db=None, spec_out_path=None):
        """
        Fast single-pass CNN classification directly from an in-memory waveform.
        """
        return self.service.classify_from_waveform(y, sr, mel_db=mel_db, spec_out_path=spec_out_path)

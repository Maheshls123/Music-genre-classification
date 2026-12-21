"""
Audio Fingerprinting & Acoustic Constellation Hashing Module
Extracts robust peak constellation landmarks, chroma vectors,
and SHA-256 deduplication hashes across full audio recordings in milliseconds.
"""

import hashlib
import logging
import numpy as np
import scipy.ndimage as ndimage

logger = logging.getLogger("AudioFingerprinting")


class AudioFingerprinter:
    _instance = None

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def compute_file_hash(self, file_path):
        """
        Calculates SHA-256 content hash of the audio file for exact deduplication.
        """
        hasher = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                hasher.update(chunk)
        return hasher.hexdigest()

    def generate_acoustic_fingerprint(self, y, sr=22050, spectral=None):
        """
        Generates acoustic landmark fingerprint hashes from spectral peaks.
        Reuses precomputed STFT and Chroma matrices when provided.
        """
        if spectral is not None and "S" in spectral and "chroma_stft" in spectral:
            stft = spectral["S"]
            chroma = spectral["chroma_stft"]
            hop_length = spectral.get("hop_length", 1024)
        else:
            import torch
            from modules.audio_preprocessing import _get_chroma_filterbank, _get_hann_window
            hop_length = 1024
            stft = torch.stft(torch.from_numpy(np.ascontiguousarray(y, dtype=np.float32)),
                              n_fft=2048, hop_length=hop_length,
                              window=_get_hann_window(2048), return_complex=True).abs().numpy()
            chroma = _get_chroma_filterbank(sr, 2048) @ stft

        # Use lower 512 frequency bins (~0-5.5 kHz) for fast, perceptually robust peak constellation
        stft_band = stft[:512, :]
        neighborhood_size = (15, 11)
        local_max = ndimage.maximum_filter(stft_band, size=neighborhood_size) == stft_band
        thresh = float(np.percentile(stft_band, 88)) if stft_band.size > 0 else 0.0
        peaks_mask = local_max & (stft_band > thresh)

        freq_indices, time_indices = np.where(peaks_mask)
        peaks = sorted(zip(time_indices, freq_indices), key=lambda x: x[0])

        # Cap peak count for deterministic sub-10ms pairing even on 10+ minute audio
        if len(peaks) > 1500:
            step = max(1, len(peaks) // 1500)
            peaks = peaks[::step]

        landmarks = []
        fan_value = 5
        target_zone_start = 2
        target_zone_end = 25

        for i in range(len(peaks)):
            anchor_t, anchor_f = peaks[i]
            connected = 0
            for j in range(i + 1, min(len(peaks), i + 30)):
                target_t, target_f = peaks[j]
                dt = int(target_t - anchor_t)
                if target_zone_start <= dt <= target_zone_end:
                    landmark_hash = f"{int(anchor_f):04d}_{int(target_f):04d}_{dt:03d}"
                    t_sec = round(float(anchor_t * hop_length / sr), 2)
                    landmarks.append((landmark_hash, t_sec))
                    connected += 1
                    if connected >= fan_value:
                        break

        chroma_vector = np.mean(chroma, axis=1)
        chroma_norm = (chroma_vector / (np.linalg.norm(chroma_vector) + 1e-9)).tolist()
        fingerprint_token = f"AFP-{hashlib.md5(f'{len(landmarks)}_{np.sum(chroma_norm):.4f}'.encode()).hexdigest()[:12].upper()}"

        return {
            "fingerprint_id": fingerprint_token,
            "total_landmarks": len(landmarks),
            "sample_landmarks": [l[0] for l in landmarks[:10]],
            "chroma_signature": chroma_norm
        }

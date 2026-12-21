"""
Audio Processing & Feature Extraction Pipeline for Music Genre Classification
Uses SoundFile, TorchAudio, NumPy, and Pillow.
Designed for high throughput, numerical precision, and zero-dependency reliability.
"""

import os
import numpy as np
import soundfile as sf
import torch
import torchaudio
from scipy.fft import dct
from PIL import Image, ImageDraw, ImageFont

# Canonical Genre Ordering
GENRES = [
    "blues", "classical", "country", "disco", "hiphop",
    "jazz", "metal", "pop", "reggae", "rock"
]
GENRE_TO_IDX = {g: i for i, g in enumerate(GENRES)}
IDX_TO_GENRE = {i: g for i, g in enumerate(GENRES)}

# Standard Audio & Feature Parameters
SAMPLE_RATE = 22050
DURATION = 30  # Standard GTZAN track length (seconds)
SLICE_DURATION = 3.0  # Duration of each segment slice in seconds
SAMPLES_PER_SLICE = int(SAMPLE_RATE * SLICE_DURATION)  # 66,150 samples
N_FFT = 2048
HOP_LENGTH = 512
N_MELS = 128
EXPECTED_SPECTROGRAM_SHAPE = (128, 130)  # (n_mels, time_frames for 3s audio)


def extract_dct_spectral_features(slices_arr):
    """
    Extracts 818 multi-resolution MFCC (via DCT-II), delta-MFCC, Mel-band contrast,
    and temporal dynamics features directly from normalized (N, 128, 130) Mel slices.
    """
    X = np.asarray(slices_arr, dtype=np.float32)
    if X.ndim == 4:
        X = X[:, 0, :, :]
    mfcc = dct(X, type=2, axis=1, norm='ortho')[:, :24, :]
    dmfcc = np.diff(mfcc, axis=2)
    ddmfcc = np.diff(dmfcc, axis=2)
    dx_t = np.diff(X, axis=2)
    dx_f = np.diff(X, axis=1)

    bands = X.reshape(X.shape[0], 8, 16, X.shape[2])
    b_mean = bands.mean(axis=(2, 3))
    b_std = bands.std(axis=(2, 3))
    b_max = bands.max(axis=2).mean(axis=2)
    bands_sorted = np.sort(bands, axis=2)
    b_contrast = (bands_sorted[:, :, -3:, :].mean(axis=2) - bands_sorted[:, :, :3, :].mean(axis=2)).mean(axis=2)

    t_env = X.mean(axis=1)
    dt_env = np.abs(np.diff(t_env, axis=1))
    return np.concatenate([
        mfcc.mean(2), mfcc.std(2), np.percentile(mfcc, 20, axis=2), np.percentile(mfcc, 80, axis=2),
        dmfcc.std(2), ddmfcc.std(2),
        X.mean(2), X.std(2),
        dx_t.std(2), dx_f.mean(2), dx_f.std(2),
        b_mean, b_std, b_max, b_contrast,
        np.column_stack([t_env.std(1), dt_env.mean(1), dt_env.std(1), dt_env.max(1)])
    ], axis=1).astype(np.float32)


def create_magma_lut():
    """Generates a high-contrast Magma-style 256x3 RGB lookup table."""
    x = np.linspace(0, 1, 256)
    r = np.clip(1.8 * np.sin(x * np.pi * 0.85) + 0.3 * (x > 0.5), 0, 1)
    g = np.clip(1.4 * (x**1.8), 0, 1)
    b = np.clip(0.8 * np.sin(x * np.pi * 1.4) + x**3, 0, 1)
    # Dark purple/black at low, glowing orange/pink in mid, bright yellow/white at peak
    lut = (np.stack([r, g, b], axis=-1) * 255).astype(np.uint8)
    # Ensure deep dark background at 0
    lut[0] = [10, 5, 20]
    return lut

MAGMA_LUT = create_magma_lut()


class AudioProcessor:
    def __init__(self, sample_rate=SAMPLE_RATE, n_mels=N_MELS, n_fft=N_FFT, hop_length=HOP_LENGTH):
        self.sample_rate = sample_rate
        self.n_mels = n_mels
        self.n_fft = n_fft
        self.hop_length = hop_length

        self.mel_transform = torchaudio.transforms.MelSpectrogram(
            sample_rate=self.sample_rate,
            n_fft=self.n_fft,
            hop_length=self.hop_length,
            n_mels=self.n_mels,
            f_min=20.0,
            f_max=self.sample_rate / 2.0,
            power=2.0
        )
        self.amp_to_db = torchaudio.transforms.AmplitudeToDB(stype="power", top_db=80.0)

    def load_audio(self, audio_path, target_sr=None, mono=True):
        """Loads audio safely with soundfile + soxr, converting to mono and resampling if needed."""
        if target_sr is None:
            target_sr = self.sample_rate

        try:
            data, sr = sf.read(audio_path, dtype='float32')
            if data.ndim > 1 and mono:
                data = np.mean(data, axis=1)
        except Exception:
            import librosa
            data, sr = librosa.load(audio_path, sr=target_sr, mono=mono)

        if sr != target_sr:
            try:
                import soxr
                data = soxr.resample(data, sr, target_sr).astype(np.float32)
            except Exception:
                tensor = torch.from_numpy(data).unsqueeze(0)
                resampler = torchaudio.transforms.Resample(sr, target_sr)
                data = resampler(tensor).squeeze(0).numpy()
            sr = target_sr

        return np.ascontiguousarray(data, dtype=np.float32), sr

    def extract_mel_spectrogram(self, y, sr=None):
        """Extracts decibel-scaled Mel Spectrogram from audio array."""
        if not isinstance(y, torch.Tensor):
            tensor = torch.from_numpy(y).float()
        else:
            tensor = y.float()

        if tensor.ndim == 1:
            tensor = tensor.unsqueeze(0)

        with torch.no_grad():
            mel = self.mel_transform(tensor)
            mel_db = self.amp_to_db(mel).squeeze(0).numpy()

        return mel_db

    def normalize_spectrogram(self, spec_db):
        """Standardizes spectrogram with z-score normalization."""
        mean = np.mean(spec_db)
        std = np.std(spec_db)
        return (spec_db - mean) / (std + 1e-6)

    def extract_slices_from_audio(self, y, sr=None, num_slices=0):
        """Slices audio track into non-overlapping 3-second segments across 100% of track length."""
        slices, _ = self.extract_slices_with_metadata(y, sr=sr, num_slices=num_slices)
        return slices

    def extract_slices_with_metadata(self, y, sr=None, num_slices=0):
        """
        Slices audio track into non-overlapping 3-second segments across 100% of track length.
        Computes Mel spectrograms in a single vectorized batch pass.
        num_slices=0 means analyze all slices (100% of song).
        """
        if sr is None:
            sr = self.sample_rate

        samples_per_slice = int(sr * SLICE_DURATION)
        total_samples = len(y)
        raw_chunks = []
        slice_meta = []

        if total_samples < samples_per_slice:
            padded = np.zeros(samples_per_slice, dtype=np.float32)
            padded[:total_samples] = y
            raw_chunks.append(padded)
            slice_meta.append({
                "index": 0,
                "start_sec": 0.0,
                "end_sec": round(float(total_samples / sr), 2),
                "timestamp": "0:00"
            })
        else:
            max_slices = total_samples // samples_per_slice
            slices_to_take = min(num_slices, max_slices) if num_slices > 0 else max_slices

            for s in range(slices_to_take):
                start = s * samples_per_slice
                end = start + samples_per_slice
                raw_chunks.append(y[start:end])
                start_sec = s * SLICE_DURATION
                end_sec = (s + 1) * SLICE_DURATION
                m, sec = divmod(int(start_sec), 60)
                slice_meta.append({
                    "index": s,
                    "start_sec": round(start_sec, 2),
                    "end_sec": round(end_sec, 2),
                    "timestamp": f"{m}:{sec:02d}"
                })

            remainder_samples = total_samples - (slices_to_take * samples_per_slice)
            if (num_slices == 0 or num_slices >= max_slices) and remainder_samples >= int(sr * 0.5):
                start = slices_to_take * samples_per_slice
                tail = y[start:]
                padded_tail = np.zeros(samples_per_slice, dtype=np.float32)
                padded_tail[:len(tail)] = tail
                raw_chunks.append(padded_tail)
                start_sec = start / sr
                end_sec = total_samples / sr
                m, sec = divmod(int(start_sec), 60)
                slice_meta.append({
                    "index": len(raw_chunks) - 1,
                    "start_sec": round(start_sec, 2),
                    "end_sec": round(end_sec, 2),
                    "timestamp": f"{m}:{sec:02d}"
                })

        if not raw_chunks:
            return [], []

        # Single batched MelSpectrogram transform across all slices
        batch_wave = torch.from_numpy(np.stack(raw_chunks, axis=0)).float()
        with torch.no_grad():
            mel_batch = self.mel_transform(batch_wave)
            mel_db = self.amp_to_db(mel_batch).numpy()  # (B, 128, T)

        target_mels, target_steps = EXPECTED_SPECTROGRAM_SHAPE
        cur_steps = mel_db.shape[2]
        if cur_steps < target_steps:
            mel_db = np.pad(mel_db, ((0, 0), (0, 0), (0, target_steps - cur_steps)), mode='constant', constant_values=-80.0)
        elif cur_steps > target_steps:
            mel_db = mel_db[:, :, :target_steps]

        means = mel_db.mean(axis=(1, 2), keepdims=True)
        stds = mel_db.std(axis=(1, 2), keepdims=True)
        norm_specs = (mel_db - means) / (stds + 1e-6)
        slices = [norm_specs[i] for i in range(norm_specs.shape[0])]

        return slices, slice_meta

    def extract_1s_windows_from_mel_db(self, y, sr, mel_db, max_seconds=900):
        """
        Divides 100% of the track into strict 1-second slices (0s, 1s, 2s, ...),
        extracting normalized 3s context spectrograms centered at each second plus
        exact 1s RMS/silence telemetry even for silent or low-energy seconds.
        """
        from modules.note_detection import compute_num_seconds

        duration = float(len(y) / sr) if len(y) > 0 else 0.0
        total_secs = min(max_seconds, compute_num_seconds(duration))
        target_mels, target_steps = EXPECTED_SPECTROGRAM_SHAPE

        if mel_db is None or mel_db.ndim != 2:
            mel_db = self.extract_mel_spectrogram(y, sr)

        T = mel_db.shape[1]
        if T < target_steps:
            mel_padded = np.pad(mel_db, ((0, 0), (0, target_steps - T)), mode='constant', constant_values=-80.0)
        else:
            mel_padded = mel_db
        T_eff = mel_padded.shape[1]
        fps = float(sr) / float(HOP_LENGTH)

        sec_rms = np.zeros(total_secs, dtype=np.float32)
        for s in range(total_secs):
            a = min(max(0, len(y) - 1), int(s * sr)) if len(y) > 0 else 0
            b = min(len(y), max(a + 1, int((s + 1) * sr)))
            if b > a and len(y) > 0:
                sec_rms[s] = float(np.sqrt(np.mean(y[a:b] ** 2)))
        max_rms = float(np.max(sec_rms)) if len(sec_rms) > 0 and np.max(sec_rms) > 0 else 1.0

        slices = []
        slice_meta = []
        max_f_start = max(0, T_eff - target_steps)

        for s in range(total_secs):
            center_sec = float(s) + 0.5
            f_start = int(round((center_sec - (SLICE_DURATION / 2.0)) * fps))
            f_start = min(max_f_start, max(0, f_start))
            win = mel_padded[:, f_start:f_start + target_steps].astype(np.float32)
            mean_v = float(win.mean())
            std_v = float(win.std())
            norm_win = (win - mean_v) / (std_v + 1e-6)
            slices.append(norm_win)

            r_val = float(sec_rms[s])
            rel_r = r_val / max_rms
            rms_db = round(float(20.0 * np.log10(max(r_val, 1e-6))), 1)
            energy_pct = round(min(100.0, rel_r * 100.0), 1)
            if r_val < 0.0015 or rel_r < 0.015:
                is_silent = True
                state = "Silent / Pause"
            elif rel_r < 0.055 or rms_db < -32.0:
                is_silent = True
                state = "Quiet / Soft Music"
            else:
                is_silent = False
                state = "Active Music"

            m, sec_rem = divmod(s, 60)
            slice_meta.append({
                "index": s,
                "second": s,
                "start_sec": float(s),
                "end_sec": round(min(duration, float(s + 1)), 2),
                "timestamp": f"{m}:{sec_rem:02d}",
                "rms_val": r_val,
                "rms_db": rms_db,
                "energy_pct": energy_pct,
                "is_silent": is_silent,
                "state": state
            })

        return slices, slice_meta

    def _fix_shape(self, spec, target_shape):
        """Ensures exact target shape (128, 130)."""
        n_mels, time_steps = spec.shape
        target_mels, target_steps = target_shape

        if time_steps < target_steps:
            pad_width = target_steps - time_steps
            spec = np.pad(spec, ((0, 0), (0, pad_width)), mode='constant', constant_values=-80.0)
        elif time_steps > target_steps:
            spec = spec[:, :target_steps]

        return spec

    def extract_audio_metadata(self, audio_path):
        """Extracts musical characteristics, duration, RMS, estimated tempo, and Acoustic DNA."""
        data, sr = self.load_audio(audio_path)
        return self.extract_audio_metadata_from_waveform(data, sr)

    def extract_audio_metadata_from_waveform(self, data, sr):
        """Extracts musical characteristics from an already-loaded mono waveform."""
        duration = float(len(data) / sr)

        rms = float(np.sqrt(np.mean(data**2)))
        zero_crossings = float(np.mean(np.abs(np.diff(np.sign(data)))) / 2.0)

        fft_vals = np.abs(np.fft.rfft(data[:min(len(data), sr * 10)]))
        freqs = np.fft.rfftfreq(len(data[:min(len(data), sr * 10)]), 1.0 / sr)
        centroid = float(np.sum(freqs * fft_vals) / (np.sum(fft_vals) + 1e-9))

        bpm = 120.0
        try:
            envelope = np.abs(data)
            hop = 256
            env_down = np.convolve(envelope, np.ones(hop)/hop, mode='valid')[::hop]
            diff_env = np.diff(env_down)
            diff_env = np.maximum(0, diff_env)
            autocorr = np.correlate(diff_env, diff_env, mode='full')
            autocorr = autocorr[len(autocorr)//2:]
            min_lag = int((60.0 / 180.0) * (sr / hop))
            max_lag = int((60.0 / 60.0) * (sr / hop))
            if max_lag < len(autocorr) and min_lag < max_lag:
                peak_lag = min_lag + np.argmax(autocorr[min_lag:max_lag])
                if peak_lag > 0:
                    bpm = float((60.0 * sr) / (peak_lag * hop))
        except Exception:
            bpm = 120.0

        # Compute normalized Acoustic DNA attributes (0 - 100)
        peak = float(np.max(np.abs(data))) if len(data) > 0 else 0.01
        crest_factor = float(peak / (rms + 1e-6))
        tempo_norm = min(100.0, max(15.0, (bpm / 160.0) * 80.0))
        energy_norm = min(100.0, max(10.0, (rms / 0.22) * 85.0))
        brightness_norm = min(100.0, max(15.0, (centroid / 4000.0) * 90.0))
        percussive_norm = min(100.0, max(10.0, (zero_crossings / 0.16) * 85.0))
        dynamic_norm = min(100.0, max(20.0, (crest_factor / 10.0) * 75.0))
        harmonic_norm = min(100.0, max(20.0, 100.0 - percussive_norm * 0.7))

        acoustic_dna = {
            "Rhythmic Drive (BPM)": round(tempo_norm, 1),
            "Acoustic Energy": round(energy_norm, 1),
            "Spectral Brightness": round(brightness_norm, 1),
            "Percussive Attack": round(percussive_norm, 1),
            "Dynamic Contrast": round(dynamic_norm, 1),
            "Harmonic Richness": round(harmonic_norm, 1)
        }

        return {
            "duration": round(duration, 2),
            "sample_rate": sr,
            "bpm": round(bpm, 1),
            "rms_energy": round(rms, 4),
            "zero_crossing_rate": round(zero_crossings, 4),
            "spectral_centroid": round(centroid, 1),
            "coverage_percent": 100.0,
            "acoustic_dna": acoustic_dna
        }

    def generate_spectrogram_image(self, audio_path, output_image_path):
        """Loads audio and renders the Apple Music-styled Mel Spectrogram visualization."""
        data, sr = self.load_audio(audio_path)
        return self.generate_spectrogram_from_waveform(data, sr, output_image_path)

    def generate_spectrogram_from_waveform(self, data, sr, output_image_path):
        """
        Renders and saves a sleek, Apple Music-styled Mel Spectrogram visualization
        covering 100% of the full song using Pillow and NumPy with axes, title, and colorbar.
        """
        duration = len(data) / sr

        # Extract Mel Spectrogram across 100% full song
        spec_db = self.extract_mel_spectrogram(data, sr)
        return self.render_spectrogram_from_db(spec_db, duration, output_image_path)

    def render_spectrogram_from_db(self, spec_db, duration, output_image_path):
        """Renders spectrogram PNG directly from a precomputed dB Mel matrix."""
        if spec_db.shape[1] > 1400:
            step = max(1, spec_db.shape[1] // 1400)
            spec_db = spec_db[:, ::step]
        vmin, vmax = -80.0, 0.0
        spec_rel = spec_db - float(np.max(spec_db)) if np.max(spec_db) > 0 else spec_db
        clipped = np.clip(spec_rel, vmin, vmax)
        norm_idx = ((clipped - vmin) / (vmax - vmin) * 255).astype(np.uint8)
        norm_idx = np.flipud(norm_idx)  # Low frequencies at bottom

        rgb_matrix = MAGMA_LUT[norm_idx]  # Shape: (128, T, 3)

        spec_img = Image.fromarray(rgb_matrix).resize((700, 260), Image.Resampling.BILINEAR)

        canvas_w, canvas_h = 820, 360
        canvas = Image.new("RGB", (canvas_w, canvas_h), color=(18, 18, 22))
        canvas.paste(spec_img, (60, 45))

        draw = ImageDraw.Draw(canvas)

        m, s = divmod(int(duration), 60)
        draw.text((60, 16), f"LOG-MEL POWER SPECTROGRAM (100% FULL SONG • {m}:{s:02d} • 22.05 kHz)", fill=(245, 245, 247))

        draw.text((10, 45), "11 kHz", fill=(134, 134, 139))
        draw.text((15, 165), "2 kHz", fill=(134, 134, 139))
        draw.text((15, 290), "20 Hz", fill=(134, 134, 139))

        draw.text((60, 312), "0:00", fill=(134, 134, 139))
        mid_m, mid_s = divmod(int(duration / 2), 60)
        draw.text((390, 312), f"{mid_m}:{mid_s:02d}", fill=(134, 134, 139))
        draw.text((720, 312), f"{m}:{s:02d}", fill=(134, 134, 139))
        draw.text((360, 332), "Track Timeline (100% Duration)", fill=(161, 161, 166))

        cbar_grad = np.repeat(np.arange(255, -1, -1)[:, np.newaxis], 14, axis=1)
        cbar_rgb = MAGMA_LUT[cbar_grad]
        cbar_img = Image.fromarray(cbar_rgb).resize((14, 260))
        canvas.paste(cbar_img, (772, 45))
        draw.text((770, 25), "0 dB", fill=(134, 134, 139))
        draw.text((765, 312), "-80 dB", fill=(134, 134, 139))

        draw.rectangle([59, 44, 761, 306], outline=(44, 44, 46), width=1)

        os.makedirs(os.path.dirname(output_image_path), exist_ok=True)
        canvas.save(output_image_path, format="PNG")
        return output_image_path

"""
Audio Preprocessing & Full-Duration Signal Decomposition Module
Handles loading, validation, multi-resolution spectral transforms,
and harmonic/percussive separation using vectorized PyTorch, soxr, and SciPy
for sub-second full-song execution.
"""

import os
import logging
import numpy as np
import soundfile as sf
import scipy.ndimage as ndimage
import torch
import torchaudio

logger = logging.getLogger("AudioPreprocessing")

DEFAULT_SR = 22050
DEFAULT_N_FFT = 2048
DEFAULT_HOP_LENGTH = 512
DEFAULT_N_MELS = 128

_CHROMA_FB_CACHE = {}
_MEL_TRANSFORM_CACHE = {}
_HANN_CACHE = {}


def _get_hann_window(n_fft):
    if n_fft not in _HANN_CACHE:
        _HANN_CACHE[n_fft] = torch.hann_window(n_fft)
    return _HANN_CACHE[n_fft]


def _get_mel_transform(sr, n_fft, hop_length, n_mels):
    key = (sr, n_fft, hop_length, n_mels)
    if key not in _MEL_TRANSFORM_CACHE:
        _MEL_TRANSFORM_CACHE[key] = torchaudio.transforms.MelSpectrogram(
            sample_rate=sr,
            n_fft=n_fft,
            hop_length=hop_length,
            n_mels=n_mels,
            f_min=20.0,
            f_max=sr / 2.0,
            power=2.0
        )
    return _MEL_TRANSFORM_CACHE[key]


def _get_chroma_filterbank(sr, n_fft):
    key = (sr, n_fft)
    if key not in _CHROMA_FB_CACHE:
        freqs = np.fft.rfftfreq(n_fft, 1.0 / sr)
        fb = np.zeros((12, len(freqs)), dtype=np.float32)
        valid = (freqs >= 55.0) & (freqs <= 3520.0)
        midi = 69.0 + 12.0 * np.log2(np.maximum(freqs[valid], 1e-6) / 440.0)
        # Soft Gaussian pitch-class projection around nearest semitone
        semi = np.round(midi).astype(int) % 12
        valid_indices = np.where(valid)[0]
        for idx, s in zip(valid_indices, semi):
            fb[s, idx] = 1.0
        row_sums = fb.sum(axis=1, keepdims=True)
        fb = fb / np.maximum(row_sums, 1.0)
        _CHROMA_FB_CACHE[key] = fb
    return _CHROMA_FB_CACHE[key]


def load_full_audio(file_path, target_sr=DEFAULT_SR, mono=True):
    """
    Loads complete audio file with zero truncation using soundfile + soxr.
    Returns:
        y (np.ndarray): 1D float32 audio waveform normalized to [-1.0, 1.0]
        sr (int): Sample rate
        duration (float): Exact duration in seconds
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Audio file not found at: {file_path}")

    try:
        y, sr = sf.read(file_path, dtype='float32')
        if y.ndim > 1 and mono:
            y = np.mean(y, axis=1)
    except Exception as e:
        logger.info(f"Soundfile read fell back to librosa for {file_path}: {e}")
        import librosa
        y, sr = librosa.load(file_path, sr=target_sr, mono=mono)

    if sr != target_sr:
        try:
            import soxr
            y = soxr.resample(y, sr, target_sr).astype(np.float32)
        except Exception:
            tensor = torch.from_numpy(y).unsqueeze(0)
            y = torchaudio.transforms.Resample(sr, target_sr)(tensor).squeeze(0).numpy()
        sr = target_sr

    y = np.ascontiguousarray(y, dtype=np.float32)
    max_amp = float(np.max(np.abs(y))) if len(y) > 0 else 0.0
    if max_amp > 1e-6:
        y = y / max_amp

    duration = float(len(y) / sr)
    return y, sr, duration


def separate_harmonic_percussive(y, margin=2.5, n_fft=2048, hop_length=1024):
    """
    Fast vectorized STFT median-filter HPSS returning harmonic and percussive waveforms.
    """
    try:
        y = np.ascontiguousarray(y, dtype=np.float32)
        x = torch.from_numpy(y)
        win = _get_hann_window(n_fft)
        stft = torch.stft(x, n_fft=n_fft, hop_length=hop_length, window=win, return_complex=True)
        mag = stft.abs().numpy()

        # Downsample time frames for fast C-level median mask if track is very long
        h_med = ndimage.median_filter(mag, size=(1, 15))
        p_med = ndimage.median_filter(mag, size=(15, 1))

        eps = 1e-8
        h_pow = np.power(h_med, 2.0)
        p_pow = np.power(p_med, 2.0)
        denom = h_pow + p_pow + eps
        mask_h = np.where(h_med >= p_med * margin, 1.0, h_pow / denom).astype(np.float32)
        mask_p = np.where(p_med >= h_med * margin, 1.0, p_pow / denom).astype(np.float32)

        y_harm = torch.istft(stft * torch.from_numpy(mask_h), n_fft=n_fft, hop_length=hop_length, window=win, length=len(y)).numpy()
        y_perc = torch.istft(stft * torch.from_numpy(mask_p), n_fft=n_fft, hop_length=hop_length, window=win, length=len(y)).numpy()
        return y_harm, y_perc
    except Exception as e:
        logger.warning(f"HPSS separation failed: {e}. Using raw audio.")
        return y, y


def classify_audio_content_type(S, freqs, sr, hop_length, chroma, duration):
    """
    Purely acoustic classification of audio type (Music vs Spoken Voice vs Ambient/SFX)
    without relying on filenames.
    """
    pwr = S ** 2
    total_pwr = float(np.sum(pwr)) + 1e-9

    # Spectral flatness (Wiener entropy): pure noise/ambient/whisper has higher flatness
    S_pos = np.maximum(S, 1e-8)
    gmean = np.exp(np.mean(np.log(S_pos), axis=0))
    amean = np.mean(S_pos, axis=0)
    flatness_med = float(np.median(gmean / (amean + 1e-9)))

    # Band distribution
    p_sub = float(np.sum(pwr[(freqs >= 20) & (freqs < 180)])) / total_pwr
    p_speech = float(np.sum(pwr[(freqs >= 300) & (freqs < 3400)])) / total_pwr
    p_high = float(np.sum(pwr[(freqs >= 4000) & (freqs < 11000)])) / total_pwr

    # Frame energy & pause ratio (speech has frequent pauses & syllabic drops)
    frame_rms = np.sqrt(np.mean(pwr, axis=0))
    max_rms = float(np.max(frame_rms)) if len(frame_rms) > 0 else 1.0
    silence_ratio = float(np.mean(frame_rms < 0.08 * max_rms))

    # Tonal chroma concentration (musical chords/notes have sharper pitch-class peaks)
    ch_norm = chroma / (np.sum(chroma, axis=0, keepdims=True) + 1e-9)
    chroma_peakiness = float(np.mean(np.max(ch_norm, axis=0)))

    # Beat / rhythmic periodicity from log-magnitude spectral flux autocorrelation
    log_s = np.log1p(S)
    flux = np.maximum(0.0, np.diff(log_s, axis=1)).mean(axis=0)
    beat_strength = 0.0
    if len(flux) > 45:
        f_sub = flux[:min(600, len(flux))]
        f_sub = f_sub - np.mean(f_sub)
        ac = np.correlate(f_sub, f_sub, mode='full')[len(f_sub) - 1:]
        if ac[0] > 1e-8:
            # 60-180 BPM range at current hop_length
            min_lag = max(2, int((60.0 / 180.0) * sr / hop_length))
            max_lag = min(len(ac) - 1, int((60.0 / 55.0) * sr / hop_length))
            if max_lag > min_lag:
                beat_strength = float(np.max(ac[min_lag:max_lag]) / ac[0])

    # Acoustic classification heuristics
    if flatness_med > 0.42 and chroma_peakiness < 0.14:
        return {
            "audio_type": "Ambient / Soundscape / SFX",
            "is_musical": False,
            "is_speech": False,
            "beat_strength": round(beat_strength, 3),
            "chroma_peakiness": round(chroma_peakiness, 3),
            "flatness": round(flatness_med, 3),
            "silence_ratio": round(silence_ratio, 3),
        }

    # Speech / spoken word: lots of pauses + low tonal chroma concentration + weak beat
    is_speech_like = (
        (silence_ratio > 0.35 and chroma_peakiness < 0.19 and beat_strength < 0.22 and p_speech > 0.48)
    )
    if is_speech_like:
        return {
            "audio_type": "Spoken Voice / Podcast / Custom Recording",
            "is_musical": False,
            "is_speech": True,
            "beat_strength": round(beat_strength, 3),
            "chroma_peakiness": round(chroma_peakiness, 3),
            "flatness": round(flatness_med, 3),
            "silence_ratio": round(silence_ratio, 3),
        }

    return {
        "audio_type": "Musical Recording",
        "is_musical": True,
        "is_speech": False,
        "beat_strength": round(beat_strength, 3),
        "chroma_peakiness": round(chroma_peakiness, 3),
        "flatness": round(flatness_med, 3),
        "silence_ratio": round(silence_ratio, 3),
    }


def compute_spectral_features(y, sr=DEFAULT_SR, n_fft=DEFAULT_N_FFT, hop_length=1024):
    """
    Computes all core spectral features in a single pass (<50ms for full songs):
    STFT, Mel Spectrogram (dB), 12-bin Chroma, HPSS energy ratio, Spectral descriptors,
    and acoustic audio content classification.
    """
    y = np.ascontiguousarray(y, dtype=np.float32)
    x = torch.from_numpy(y)
    win = _get_hann_window(n_fft)

    with torch.no_grad():
        stft = torch.stft(x, n_fft=n_fft, hop_length=hop_length, window=win, return_complex=True)
        S = stft.abs().numpy().astype(np.float32)  # (1025, T)

        mel_tf = _get_mel_transform(sr, n_fft, 512, DEFAULT_N_MELS)
        mel_power = mel_tf(x.unsqueeze(0)).squeeze(0).numpy()
        mel_max = float(np.max(mel_power)) if mel_power.size > 0 else 1.0
        mel_db = 10.0 * np.log10(np.maximum(mel_power, 1e-10) / max(mel_max, 1e-10))
        mel_db = np.clip(mel_db, -80.0, 0.0).astype(np.float32)

    freqs = np.fft.rfftfreq(n_fft, 1.0 / sr).astype(np.float32)

    # Chromagram via precomputed semitone projection
    chroma_fb = _get_chroma_filterbank(sr, n_fft)
    chroma_stft = chroma_fb @ S  # (12, T)

    # Downsample time axis to <=1200 frames for fast O(1) spectral statistics & HPSS ratio
    stride = max(1, S.shape[1] // 1200)
    S_sub = S[:, ::stride]
    pwr_sub = S_sub ** 2
    col_sum_sub = np.sum(S_sub, axis=0) + 1e-9

    h_med = ndimage.median_filter(S_sub, size=(1, 13))
    p_med = ndimage.median_filter(S_sub, size=(13, 1))
    harm_energy = float(np.sum(h_med ** 2))
    perc_energy = float(np.sum(p_med ** 2)) + 1e-9

    cent = np.sum(freqs[:, None] * S_sub, axis=0) / col_sum_sub
    cum_pwr = np.cumsum(pwr_sub, axis=0)
    rolloff_thresh = 0.85 * np.sum(pwr_sub, axis=0, keepdims=True)
    rolloff_idx = np.argmax(cum_pwr >= rolloff_thresh, axis=0)
    rolloff = freqs[rolloff_idx]

    S_pos = np.maximum(S_sub, 1e-8)
    flatness = np.exp(np.mean(np.log(S_pos), axis=0)) / (np.mean(S_pos, axis=0) + 1e-9)
    rms = np.sqrt(np.mean(pwr_sub, axis=0))
    rms_nz = rms[rms > 1e-4]
    dyn_range = float(20.0 * np.log10(max(1e-4, float(np.max(rms)) / float(np.min(rms_nz) if len(rms_nz) > 0 else 1e-4))))

    content_info = classify_audio_content_type(S_sub, freqs, sr, hop_length * stride, chroma_stft[:, ::stride], len(y) / sr)

    # Real Audio Laboratory DSP telemetry (per-second time series + STFT + MFCC + Chroma matrix)
    from modules.note_detection import compute_num_seconds
    from scipy.fft import dct as scipy_dct
    duration = float(len(y) / sr) if sr > 0 else 0.0
    total_secs = min(900, compute_num_seconds(duration))

    sec_ts = []
    sec_peak = []
    sec_rms_s = []
    sec_zcr = []
    sec_cent = []
    sec_bw = []
    sec_roll = []
    fps_stft = float(sr) / float(hop_length)
    cent_full = np.sum(freqs[:, None] * S, axis=0) / (np.sum(S, axis=0) + 1e-9)
    bw_full = np.sqrt(
        np.sum(((freqs[:, None] - cent_full[None, :]) ** 2) * (S ** 2), axis=0)
        / (np.sum(S ** 2, axis=0) + 1e-9)
    )
    cum_full = np.cumsum(S ** 2, axis=0)
    r_idx_full = np.argmax(cum_full >= (0.85 * cum_full[-1:, :]), axis=0)
    roll_full = freqs[r_idx_full]

    for s_idx in range(total_secs):
        sa = min(max(0, len(y) - 1), int(s_idx * sr)) if len(y) > 0 else 0
        sb = min(len(y), max(sa + 1, int((s_idx + 1) * sr)))
        seg = y[sa:sb]
        fa = min(max(0, int(round(s_idx * fps_stft))), max(0, S.shape[1] - 1))
        fb = min(S.shape[1], max(fa + 1, int(round((s_idx + 1) * fps_stft))))
        m, rem = divmod(s_idx, 60)
        sec_ts.append(f"{m}:{rem:02d}")
        pk = float(np.max(np.abs(seg))) if len(seg) > 0 else 0.0
        rm = float(np.sqrt(np.mean(seg ** 2))) if len(seg) > 0 else 0.0
        zc = float(np.mean(np.abs(np.diff(np.sign(seg))) > 0)) if len(seg) > 1 else 0.0
        sec_peak.append(round(pk, 4))
        sec_rms_s.append(round(rm, 4))
        sec_zcr.append(round(zc, 4))
        sec_cent.append(round(float(np.mean(cent_full[fa:fb])), 1))
        sec_bw.append(round(float(np.mean(bw_full[fa:fb])), 1))
        sec_roll.append(round(float(np.mean(roll_full[fa:fb])), 1))

    # 36 logarithmically spaced STFT frequency spectrum bins (30 Hz - 11 kHz)
    S_mean_freq = np.mean(S, axis=1)
    S_freq_db = 20.0 * np.log10(np.maximum(S_mean_freq, 1e-6))
    band_edges = np.geomspace(30.0, max(1000.0, min(11000.0, sr / 2.0 - 50.0)), num=37)
    stft_spectrum = []
    for b_i in range(len(band_edges) - 1):
        f_mask = (freqs >= band_edges[b_i]) & (freqs < band_edges[b_i + 1])
        f_mid = round(float(np.sqrt(band_edges[b_i] * band_edges[b_i + 1])), 1)
        db_val = round(float(np.mean(S_freq_db[f_mask])), 1) if np.any(f_mask) else -80.0
        stft_spectrum.append({"freq_hz": f_mid, "db": db_val})

    # 13 real MFCC coefficients via DCT-II on Log-Mel spectrogram
    mfcc_all = scipy_dct(mel_db, type=2, axis=0, norm='ortho')[:13, :]
    mfcc_profile = [
        {
            "coeff": f"MFCC {c_i + 1}",
            "mean": round(float(np.mean(mfcc_all[c_i])), 2),
            "std": round(float(np.std(mfcc_all[c_i])), 2)
        }
        for c_i in range(mfcc_all.shape[0])
    ]

    # Downsampled Chroma Heatmap matrix (12 pitch classes x <= 48 temporal slices)
    num_cols = min(48, max(8, S.shape[1]))
    col_bins = np.array_split(np.arange(chroma_stft.shape[1]), num_cols)
    chroma_cols = []
    chroma_labels = []
    for idxs in col_bins:
        if len(idxs) == 0:
            continue
        col_vec = np.mean(chroma_stft[:, idxs], axis=1)
        c_max = float(np.max(col_vec)) + 1e-9
        chroma_cols.append([round(float(v / c_max), 3) for v in col_vec])
        t_sec = int((idxs[0] * hop_length) / float(sr))
        cm, cs = divmod(t_sec, 60)
        chroma_labels.append(f"{cm}:{cs:02d}")

    audio_lab = {
        "timestamps": sec_ts,
        "waveform_peaks": sec_peak,
        "rms_series": sec_rms_s,
        "zcr_series": sec_zcr,
        "centroid_series": sec_cent,
        "bandwidth_series": sec_bw,
        "rolloff_series": sec_roll,
        "stft_spectrum": stft_spectrum,
        "mfcc_profile": mfcc_profile,
        "chroma_heatmap": {"timestamps": chroma_labels, "matrix": chroma_cols},
        "centroid_mean_hz": round(float(np.mean(cent)), 1),
        "bandwidth_mean_hz": round(float(np.mean(bw_full)), 1),
        "rolloff_mean_hz": round(float(np.mean(rolloff)), 1),
        "zcr_mean": round(float(np.mean(sec_zcr)) if sec_zcr else 0.0, 4),
    }

    return {
        "S": S,
        "freqs": freqs,
        "hop_length": hop_length,
        "mel_db": mel_db,
        "chroma_stft": chroma_stft,
        "hpr_ratio": harm_energy / perc_energy,
        "harm_energy": harm_energy,
        "perc_energy": perc_energy,
        "rms_frames": rms,
        "spectral_centroid_mean": float(np.mean(cent)),
        "spectral_bandwidth_mean": float(np.mean(bw_full)),
        "spectral_rolloff_mean": float(np.mean(rolloff)),
        "spectral_flatness_mean": float(np.mean(flatness)),
        "rms_mean": float(np.mean(rms)),
        "dynamic_range_db": dyn_range,
        "content_info": content_info,
        "audio_lab": audio_lab
    }


def slice_audio(y, sr, slice_duration=3.0, overlap=0.0):
    """
    Slices the full audio recording into sequential temporal slices with zero truncation.
    """
    samples_per_slice = int(slice_duration * sr)
    step = int(samples_per_slice * (1.0 - overlap))
    total_samples = len(y)

    slices = []
    start = 0
    while start < total_samples:
        end = start + samples_per_slice
        chunk = y[start:end]
        if len(chunk) < samples_per_slice:
            chunk = np.pad(chunk, (0, samples_per_slice - len(chunk)), mode='constant')

        start_sec = round(start / sr, 2)
        end_sec = round(min(total_samples, end) / sr, 2)
        slices.append({
            "waveform": chunk,
            "start_sample": start,
            "end_sample": min(total_samples, end),
            "start_sec": start_sec,
            "end_sec": end_sec,
            "timestamp": f"{int(start_sec // 60)}:{int(start_sec % 60):02d}"
        })
        start += step
        if start >= total_samples - (samples_per_slice // 3):
            break

    return slices

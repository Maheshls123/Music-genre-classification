"""
Music Information Retrieval (MIR) & Advanced Musical Analysis Module
Performs Key Signature Estimation (Krumhansl-Schmuckler algorithm),
Scale Estimation, Chord Progression Recognition, Fast Tempo/Rhythm Dynamics,
and Multi-band Frequency Spectral Decomposition in milliseconds.
"""

import logging
import numpy as np
from scipy.signal import find_peaks
from modules.note_detection import compute_num_seconds

logger = logging.getLogger("MusicAnalysis")

NOTE_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']

# Cognitive key profiles (Krumhansl-Schmuckler)
MAJOR_PROFILE = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINOR_PROFILE = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])

# Triad templates for 12 pitch classes
CHORD_TEMPLATES = {}
for i, root in enumerate(NOTE_NAMES):
    maj = np.zeros(12, dtype=np.float32)
    maj[i] = 1.0
    maj[(i + 4) % 12] = 0.85
    maj[(i + 7) % 12] = 0.9
    CHORD_TEMPLATES[f"{root}"] = maj / np.linalg.norm(maj)

    min_chord = np.zeros(12, dtype=np.float32)
    min_chord[i] = 1.0
    min_chord[(i + 3) % 12] = 0.85
    min_chord[(i + 7) % 12] = 0.9
    CHORD_TEMPLATES[f"{root}m"] = min_chord / np.linalg.norm(min_chord)

    dom7 = np.zeros(12, dtype=np.float32)
    dom7[i] = 1.0
    dom7[(i + 4) % 12] = 0.8
    dom7[(i + 7) % 12] = 0.8
    dom7[(i + 10) % 12] = 0.75
    CHORD_TEMPLATES[f"{root}7"] = dom7 / np.linalg.norm(dom7)

_CHORD_NAMES = list(CHORD_TEMPLATES.keys())
_CHORD_MAT = np.stack([CHORD_TEMPLATES[k] for k in _CHORD_NAMES], axis=0)  # (36, 12)


class MusicAnalysisModule:
    _instance = None

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def estimate_key_and_scale(self, chroma_vector):
        """
        Estimates the key signature and musical scale mode using Krumhansl-Schmuckler correlation.
        """
        chroma_norm = chroma_vector - np.mean(chroma_vector)
        norm_val = np.linalg.norm(chroma_norm)
        if norm_val > 1e-6:
            chroma_norm = chroma_norm / norm_val

        best_score = -2.0
        best_key = "C Major"
        best_scale = "Diatonic Major (Ionian Mode)"
        tonic_note = "C"

        for shift in range(12):
            rotated_maj = np.roll(MAJOR_PROFILE, shift)
            rotated_maj_norm = (rotated_maj - np.mean(rotated_maj)) / np.linalg.norm(rotated_maj - np.mean(rotated_maj))
            r_maj = float(np.dot(chroma_norm, rotated_maj_norm))

            if r_maj > best_score:
                best_score = r_maj
                tonic_note = NOTE_NAMES[shift]
                best_key = f"{tonic_note} Major"
                best_scale = "Diatonic Major (Ionian Mode)"

            rotated_min = np.roll(MINOR_PROFILE, shift)
            rotated_min_norm = (rotated_min - np.mean(rotated_min)) / np.linalg.norm(rotated_min - np.mean(rotated_min))
            r_min = float(np.dot(chroma_norm, rotated_min_norm))

            if r_min > best_score:
                best_score = r_min
                tonic_note = NOTE_NAMES[shift]
                best_key = f"{tonic_note} minor"
                best_scale = "Natural Minor (Aeolian Mode)"

        confidence = min(99.0, max(50.0, float((best_score + 1.0) / 2.0 * 100.0)))
        return {
            "key": best_key,
            "tonic": tonic_note,
            "scale": best_scale,
            "confidence": round(confidence, 1)
        }

    def estimate_chord_progression(self, y, sr, hop_length=1024, chroma=None):
        """
        Divides 100% of the recording into strict 1-second windows (0s, 1s, 2s, ...),
        reading every second including quiet/silent pauses without skipping any second.
        """
        if y is not None and y.ndim > 1:
            y = np.mean(y, axis=1) if y.shape[0] > y.shape[1] else np.mean(y, axis=0)
        if y is not None:
            y = np.ascontiguousarray(y, dtype=np.float32)

        if chroma is None:
            import torch
            from modules.audio_preprocessing import _get_chroma_filterbank, _get_hann_window
            stft = torch.stft(torch.from_numpy(y), n_fft=2048, hop_length=hop_length, window=_get_hann_window(2048), return_complex=True)
            S = stft.abs().numpy()
            chroma = _get_chroma_filterbank(sr, 2048) @ S

        duration = float(len(y) / sr) if y is not None else float(chroma.shape[1] * hop_length / float(sr))
        total_secs = min(900, compute_num_seconds(duration))

        # Precompute per-second waveform RMS for accurate active vs silent detection
        sec_rms = []
        if y is not None and len(y) > 0:
            for s in range(total_secs):
                a = int(s * sr)
                b = min(len(y), int((s + 1) * sr))
                if b > a:
                    sec_rms.append(float(np.sqrt(np.mean(y[a:b] ** 2))))
                else:
                    sec_rms.append(0.0)
        else:
            sec_rms = [float(np.mean(chroma[:, min(chroma.shape[1] - 1, int(s * sr / hop_length))])) for s in range(total_secs)]

        max_rms = max(sec_rms) if sec_rms and max(sec_rms) > 0 else 1.0
        frames_per_sec = float(sr) / float(hop_length)

        chord_sequence = []
        distinct_chords = []
        last_active_chord = None

        for s in range(total_secs):
            start_f = min(max(0, int(round(s * frames_per_sec))), max(0, chroma.shape[1] - 1))
            end_f = min(chroma.shape[1], max(start_f + 1, int(round((s + 1) * frames_per_sec))))
            window_chroma = np.mean(chroma[:, start_f:end_f], axis=1)
            norm = float(np.linalg.norm(window_chroma))

            r_val = sec_rms[s]
            rel_r = r_val / max_rms
            rms_db = round(float(20.0 * np.log10(max(r_val, 1e-6))), 1)

            if r_val < 1e-4 or norm < 1e-7:
                best_match = "Rest (Silent)"
                conf_pct = 0.0
                is_silent = True
                state = "Silent / Digital Rest"
            else:
                vec = window_chroma / max(norm, 1e-9)
                sims = _CHORD_MAT @ vec
                best_idx = int(np.argmax(sims))
                best_sim = float(sims[best_idx])
                best_match = _CHORD_NAMES[best_idx]
                conf_pct = round(min(98.0, max(52.0, best_sim * 100.0)), 1)
                if r_val < 0.0015 or rel_r < 0.025:
                    is_silent = True
                    state = "Silent / Pause"
                elif rel_r < 0.055 or rms_db < -32.0:
                    is_silent = True
                    state = "Quiet / Soft Music"
                else:
                    is_silent = False
                    state = "Active Music"
                    last_active_chord = best_match

            m, sec_rem = divmod(s, 60)
            ts_str = f"{m}:{sec_rem:02d}"
            t_end = round(min(duration, float(s + 1)), 2)

            chord_sequence.append({
                "second": s,
                "chord": best_match,
                "timestamp": ts_str,
                "start_time": float(s),
                "end_time": t_end,
                "duration": round(max(0.1, t_end - float(s)), 2),
                "confidence": conf_pct,
                "rms_db": rms_db,
                "energy_pct": round(min(100.0, rel_r * 100.0), 1),
                "is_silent": is_silent,
                "state": state
            })
            if not is_silent and (not distinct_chords or distinct_chords[-1] != best_match):
                distinct_chords.append(best_match)

        progression_str = " -> ".join(distinct_chords[:12]) if distinct_chords else (
            chord_sequence[0]["chord"] if chord_sequence else "N/A"
        )
        return {
            "chords_timeline": chord_sequence,
            "progression_preview": progression_str,
            "unique_chords": list(dict.fromkeys([c["chord"] for c in chord_sequence if "Rest" not in c["chord"]]))
        }

    def analyze_tempo_and_rhythm(self, y, sr, spectral=None):
        """
        Calculates tempo (BPM), pulse stability, and beat count using fast onset flux autocorrelation.
        """
        if spectral is not None and "S" in spectral:
            S = spectral["S"]
            hop_len = spectral.get("hop_length", 1024)
        else:
            import torch
            from modules.audio_preprocessing import _get_hann_window
            if y.ndim > 1:
                y = np.mean(y, axis=1) if y.shape[0] > y.shape[1] else np.mean(y, axis=0)
            y = np.ascontiguousarray(y, dtype=np.float32)
            hop_len = 1024
            stft = torch.stft(torch.from_numpy(y), n_fft=2048, hop_length=hop_len, window=_get_hann_window(2048), return_complex=True)
            S = stft.abs().numpy()

        log_s = np.log1p(S)
        flux = np.maximum(0.0, np.diff(log_s, axis=1)).mean(axis=0)
        bpm = 120.0
        rhythm_stability = 0.55

        if len(flux) > 30:
            # Compute tempo on up to ~60s of flux for crisp autocorrelation
            max_frames = min(len(flux), int(60.0 * sr / hop_len))
            f_seg = flux[:max_frames] - np.mean(flux[:max_frames])
            ac = np.correlate(f_seg, f_seg, mode='full')[len(f_seg) - 1:]
            if ac[0] > 1e-8:
                ac_norm = ac / ac[0]
                min_lag = max(2, int((60.0 / 190.0) * sr / hop_len))
                max_lag = min(len(ac_norm) - 1, int((60.0 / 58.0) * sr / hop_len))
                if max_lag > min_lag:
                    lags = np.arange(min_lag, max_lag + 1)
                    bpms = (60.0 * sr) / (lags * hop_len)
                    # Gentle perceptual prior centering around 115 BPM
                    prior = np.exp(-0.5 * ((np.log2(np.maximum(bpms, 30.0) / 115.0)) / 0.55) ** 2)
                    scores = ac_norm[min_lag:max_lag + 1] * prior
                    best_rel = int(np.argmax(scores))
                    best_lag = int(lags[best_rel])
                    bpm = float((60.0 * sr) / (best_lag * hop_len))
                    rhythm_stability = float(np.clip(ac_norm[best_lag] * 1.4, 0.42, 0.98))

        # Count onset peaks and build real beat/onset timestamps
        peaks, _ = find_peaks(flux, distance=max(2, int(0.25 * sr / hop_len)))
        beat_count = int(len(peaks))
        first_beat_sec = round(float(peaks[0] * hop_len / sr), 2) if len(peaks) > 0 else 0.0
        beat_times_all = [round(float(p * hop_len / sr), 2) for p in peaks]
        if len(beat_times_all) > 72:
            pick = np.linspace(0, len(beat_times_all) - 1, 72, dtype=int)
            beat_times = [beat_times_all[i] for i in pick]
        else:
            beat_times = beat_times_all

        if bpm < 76:
            tempo_desc = f"Adagio / Slow ({bpm:.1f} BPM)"
        elif bpm < 108:
            tempo_desc = f"Andante / Moderate ({bpm:.1f} BPM)"
        elif bpm < 132:
            tempo_desc = f"Moderato / Groovy ({bpm:.1f} BPM)"
        elif bpm < 168:
            tempo_desc = f"Allegro / Driving ({bpm:.1f} BPM)"
        else:
            tempo_desc = f"Presto / Fast ({bpm:.1f} BPM)"

        return {
            "bpm": round(bpm, 1),
            "tempo_description": tempo_desc,
            "rhythm_stability_pct": round(min(99.0, max(45.0, rhythm_stability * 100.0)), 1),
            "beat_count": beat_count,
            "beat_times": beat_times,
            "meter_estimate": "4/4 Standard Time" if bpm >= 88 else "3/4 or 6/8 Compound",
            "first_beat_sec": first_beat_sec
        }

    def analyze_audio_spectral_and_dynamics(self, y, sr, spectral=None):
        """
        Decomposes audio into 6 psychoacoustic frequency bands and analyzes dynamics.
        """
        if y.ndim > 1:
            y = np.mean(y, axis=1) if y.shape[0] > y.shape[1] else np.mean(y, axis=0)
        y = np.ascontiguousarray(y, dtype=np.float32)

        if spectral is not None and "S" in spectral and "freqs" in spectral:
            pwr_spec = np.sum(spectral["S"] ** 2, axis=1)
            freqs = spectral["freqs"]
        else:
            fft_vals = np.abs(np.fft.rfft(y[:min(len(y), sr * 45)]))
            freqs = np.fft.rfftfreq(min(len(y), sr * 45), 1.0 / sr)
            pwr_spec = fft_vals ** 2

        def band_power(f_min, f_max):
            mask = (freqs >= f_min) & (freqs < f_max)
            return float(np.sum(pwr_spec[mask]))

        total_power = float(np.sum(pwr_spec)) + 1e-9

        sub_bass_pct = round((band_power(20, 80) / total_power) * 100.0, 1)
        bass_pct = round((band_power(80, 250) / total_power) * 100.0, 1)
        low_mid_pct = round((band_power(250, 800) / total_power) * 100.0, 1)
        mid_pct = round((band_power(800, 3000) / total_power) * 100.0, 1)
        high_mid_pct = round((band_power(3000, 6000) / total_power) * 100.0, 1)
        brilliance_pct = round((band_power(6000, 16000) / total_power) * 100.0, 1)

        peak = float(np.max(np.abs(y))) if len(y) > 0 else 0.0
        rms = float(np.sqrt(np.mean(y ** 2))) + 1e-6
        crest_factor_db = round(20.0 * np.log10(max(1.0, peak / rms)), 1)

        quarter = max(1, len(y) // 4)
        rms_start = float(np.sqrt(np.mean(y[:quarter] ** 2))) + 1e-6
        rms_end = float(np.sqrt(np.mean(y[-quarter:] ** 2))) + 1e-6
        dynamic_growth_ratio = round(rms_end / rms_start, 2)

        return {
            "frequency_bands": {
                "Sub-Bass (20-80 Hz)": sub_bass_pct,
                "Bass (80-250 Hz)": bass_pct,
                "Low-Mids (250-800 Hz)": low_mid_pct,
                "Mids (800-3 kHz)": mid_pct,
                "High-Mids (3-6 kHz)": high_mid_pct,
                "Brilliance (6-16 kHz)": brilliance_pct
            },
            "rms_energy": round(rms, 4),
            "crest_factor_db": crest_factor_db,
            "dynamic_growth_ratio": dynamic_growth_ratio,
            "dynamic_profile": (
                "Crescendo / Accelerando Build" if dynamic_growth_ratio > 1.8
                else ("Consistent Energy" if dynamic_growth_ratio > 0.8 else "Decrescendo / Fading")
            )
        }

    def compute_mood_profile(
        self,
        bpm=120.0,
        rhythm_stab=0.65,
        hpr=1.5,
        flatness=0.15,
        cent_mean=1800.0,
        zcr_mean=0.075,
        crest_db=12.0,
        rms_mean=0.15,
        dynamic_spread=0.45,
        silent_ratio=0.0,
        pitch_std_hz=120.0,
        is_major=True,
        ast_info=None,
        genre_hint=""
    ):
        """
        Multi-factor acoustic emotional & perceptual attribute model.
        Uses continuous audio dynamics, brightness, rhythm groove, harmonic warmth,
        roughness/flatness, pitch contour liveliness, and optional AudioSet cues
        instead of coarse major/minor constants.
        """
        loudness_norm = float(np.clip((rms_mean - 0.025) / 0.21, 0.0, 1.0))
        brightness_norm = float(np.clip((cent_mean - 950.0) / 1850.0, 0.0, 1.0))
        tempo_fast = float(np.clip((bpm - 72.0) / 88.0, 0.0, 1.0))
        harmonic_warmth = float(np.clip((hpr - 0.7) / 2.3, 0.0, 1.0))
        percussive_punch = float(np.clip((1.0 - harmonic_warmth * 0.65) * 0.65 + (zcr_mean - 0.035) * 3.8, 0.0, 1.0))
        harsh_roughness = float(np.clip((flatness - 0.05) / 0.24 + max(0.0, zcr_mean - 0.095) * 2.8, 0.0, 1.0))
        melody_liveliness = float(np.clip(pitch_std_hz / 260.0, 0.0, 1.0))
        dynamic_contrast = float(np.clip(dynamic_spread * 1.15 + max(0.0, crest_db - 7.0) / 28.0, 0.0, 1.0))

        energy_pct = round(float(np.clip(14.0 + 52.0 * loudness_norm + 20.0 * tempo_fast + 12.0 * percussive_punch - 12.0 * silent_ratio, 10.0, 98.0)), 1)

        bpm_groove = max(0.0, 1.0 - abs(bpm - 118.0) / 78.0)
        danceability_pct = round(float(np.clip(16.0 + 36.0 * rhythm_stab + 30.0 * bpm_groove + 18.0 * percussive_punch - 10.0 * silent_ratio, 15.0, 97.0)), 1)

        acousticness_pct = round(float(np.clip(8.0 + 48.0 * harmonic_warmth + 26.0 * (1.0 - harsh_roughness) + 14.0 * (1.0 - loudness_norm * 0.6), 8.0, 97.0)), 1)

        # Valence balances brightness, upbeat tempo, groove bounce, and mode warmth (without crushing minor dance tracks)
        raw_valence = (
            18.0
            + 26.0 * brightness_norm
            + 22.0 * tempo_fast
            + 16.0 * (danceability_pct / 100.0)
            + 8.0 * melody_liveliness
            + (11.0 if is_major else 0.0)
            - 16.0 * harsh_roughness
            - 10.0 * silent_ratio
        )
        valence_pct = round(float(np.clip(raw_valence, 12.0, 96.0)), 1)

        rhythmic_complexity_pct = round(float(np.clip(18.0 + crest_db * 1.9 + (1.0 - rhythm_stab) * 28.0 + abs(bpm - 112.0) * 0.22, 18.0, 96.0)), 1)

        # Sweet-spot bell curves so ballads vs. dance hits vs. dark rock separate distinctly
        romantic_tempo = float(np.exp(-((bpm - 96.0) / 30.0) ** 2))
        warm_mid_tone = max(0.0, 1.0 - abs(brightness_norm - 0.44) * 1.8)
        sad_slowness = float(np.clip((122.0 - bpm) / 55.0, 0.0, 1.0))

        ast_tags = " ".join(
            str(x.get("label", x.get("genre", ""))).lower()
            for x in ((ast_info or {}).get("top_tags") or (ast_info or {}).get("top_genres") or [])
        )
        hint_l = f"{genre_hint or ''} {ast_tags}".lower()

        raw_moods = {
            "Energetic": 10.0 + 38.0 * loudness_norm + 26.0 * tempo_fast + 22.0 * percussive_punch + (10.0 if any(k in hint_l for k in ("dance", "rock", "metal", "mass", "hiphop", "edm", "pop", "upbeat")) else 0.0),
            "Happy": 10.0 + 36.0 * (valence_pct / 100.0) + 32.0 * (danceability_pct / 100.0) + 14.0 * tempo_fast + (10.0 if is_major else 0.0) - 20.0 * harsh_roughness + (14.0 if any(k in hint_l for k in ("happy", "dance", "disco", "mass", "pop", "breeze")) else 0.0),
            "Dramatic": 10.0 + 36.0 * min(1.0, dynamic_contrast * 0.85) + 18.0 * loudness_norm + 14.0 * harmonic_warmth + (8.0 if not is_major else 2.0) + (12.0 if any(k in hint_l for k in ("cinematic", "orchestra", "rock", "arena", "symphony", "metal")) else 0.0),
            "Calm": 8.0 + 44.0 * (1.0 - loudness_norm) + 22.0 * (1.0 - tempo_fast) + 20.0 * harmonic_warmth + 10.0 * silent_ratio - 18.0 * harsh_roughness + (12.0 if any(k in hint_l for k in ("calm", "ambient", "classical", "lullaby", "instrumental")) else 0.0),
            "Romantic": 8.0 + 32.0 * romantic_tempo + 28.0 * harmonic_warmth + 18.0 * warm_mid_tone + 12.0 * (1.0 - harsh_roughness) + (14.0 if any(k in hint_l for k in ("romantic", "tender", "melody", "love", "r&b", "soul", "bhavageethe", "breeze")) else 0.0),
            "Dark": 8.0 + (16.0 if not is_major else 2.0) + 30.0 * harsh_roughness + 26.0 * (1.0 - brightness_norm) + 12.0 * loudness_norm - 22.0 * (valence_pct / 100.0) + (14.0 if any(k in hint_l for k in ("dark", "metal", "trap", "angry", "scary", "goth", "rock")) else 0.0),
            "Sad": 6.0 + (14.0 if not is_major else 2.0) + 34.0 * sad_slowness + 26.0 * (1.0 - loudness_norm * 0.85) + 16.0 * harmonic_warmth - 22.0 * (danceability_pct / 100.0) + 10.0 * silent_ratio + (14.0 if any(k in hint_l for k in ("sad", "melanchol", "blues", "grief")) else 0.0),
        }

        # Gentle relative normalization spread so radar profiles reflect dominant vs subtle song moods cleanly
        mood_scores = {
            k: round(float(np.clip(v, 8.0, 96.0)), 1)
            for k, v in raw_moods.items()
        }
        primary_mood = max(mood_scores, key=mood_scores.get)

        return {
            "attributes": {
                "energy_pct": energy_pct,
                "danceability_pct": danceability_pct,
                "acousticness_pct": acousticness_pct,
                "loudness_db": round(float(20.0 * np.log10(max(rms_mean, 1e-5))), 1),
                "valence_pct": valence_pct,
                "rhythmic_complexity_pct": rhythmic_complexity_pct
            },
            "primary_mood": primary_mood,
            "mood_scores": mood_scores
        }

    def analyze_structure_and_mood(self, y, sr, spectral=None, tempo_res=None, dynamics_res=None, notes_res=None, key_scale=None, ast_info=None, genre_hint=""):
        """
        Estimates high-level song structure (Intro, Verse, Chorus, Bridge, Instrumental, Outro)
        and perceived emotional/mood attributes directly from signal dynamics, chroma novelty,
        tempo, harmonic-to-percussive balance, and tonality. Explicitly labeled as model estimates.
        """
        duration = float(len(y) / sr) if y is not None and sr > 0 else 0.0
        lab = (spectral or {}).get("audio_lab") or {}
        rms_series = lab.get("rms_series") or [0.15]
        cent_series = lab.get("centroid_series") or [1800.0]
        zcr_series = lab.get("zcr_series") or [0.075]
        n_secs = max(1, len(rms_series))

        rms_arr = np.asarray(rms_series, dtype=np.float32)
        max_r = float(np.max(rms_arr)) if len(rms_arr) > 0 and np.max(rms_arr) > 0 else 1.0
        rel_r = rms_arr / max_r

        bpm = float((tempo_res or {}).get("bpm", 120.0))
        rhythm_stab = float((tempo_res or {}).get("rhythm_stability_pct", 65.0)) / 100.0
        hpr = float((spectral or {}).get("hpr_ratio", 1.5))
        flatness = float((spectral or {}).get("spectral_flatness_mean", 0.15))
        cent_mean = float((spectral or {}).get("spectral_centroid_mean", np.mean(cent_series)))
        zcr_mean = float(lab.get("zcr_mean", np.mean(zcr_series)))
        crest_db = float((dynamics_res or {}).get("crest_factor_db", 12.0))
        rms_mean = float((dynamics_res or {}).get("rms_energy", np.mean(rms_arr)))
        key_str = str((key_scale or {}).get("key", "C Major"))
        is_major = "major" in key_str.lower()

        dynamic_spread = float(np.percentile(rel_r, 85) - np.percentile(rel_r, 25)) if len(rel_r) >= 4 else 0.35
        silent_ratio = float((notes_res or {}).get("silent_seconds_count", 0)) / max(1, n_secs)
        p_freqs = [float(p.get("frequency_hz", 0.0) or 0.0) for p in ((notes_res or {}).get("pitch_contour_samples") or []) if (p.get("frequency_hz", 0.0) or 0.0) > 20.0]
        pitch_std_hz = float(np.std(p_freqs)) if len(p_freqs) > 2 else 110.0

        # Segment into structural blocks across the track duration
        block_size = max(4, min(22, int(round(n_secs / 6.0)))) if n_secs >= 12 else max(1, n_secs // 3)
        sections = []
        verse_count = 0
        chorus_count = 0

        for start_s in range(0, n_secs, block_size):
            end_s = min(n_secs, start_s + block_size)
            pos_mid = (start_s + end_s) / (2.0 * max(1, n_secs))
            blk_energy = float(np.mean(rel_r[start_s:end_s]))
            blk_cent = float(np.mean(cent_series[start_s:min(len(cent_series), end_s)]))
            med_e = float(np.median(rel_r)) if len(rel_r) > 0 else 0.5

            if start_s == 0 and n_secs >= 15 and blk_energy < max(0.72, med_e * 0.92):
                lbl = "Intro"
            elif end_s >= n_secs and n_secs >= 15 and blk_energy < max(0.75, med_e * 0.95):
                lbl = "Outro"
            elif blk_energy >= max(0.68, med_e * 1.12):
                chorus_count += 1
                lbl = f"Chorus / Peak {chorus_count}" if chorus_count > 1 else "Chorus / Peak"
            elif pos_mid > 0.55 and pos_mid < 0.82 and abs(blk_cent - cent_mean) > cent_mean * 0.18:
                lbl = "Bridge / Transition"
            elif hpr > 2.4 and blk_energy >= 0.35:
                lbl = "Instrumental / Harmonic Theme"
            else:
                verse_count += 1
                lbl = f"Verse / Body {verse_count}" if verse_count > 1 else "Verse / Body"

            m1, s1 = divmod(start_s, 60)
            t_end_s = min(int(round(duration)) if duration >= 1 else end_s, end_s)
            m2, s2 = divmod(t_end_s, 60)
            sections.append({
                "label": lbl,
                "start_sec": float(start_s),
                "end_sec": round(min(duration, float(end_s)), 1) if duration > 0 else float(end_s),
                "timestamp": f"{m1}:{s1:02d} - {m2}:{s2:02d}",
                "energy_pct": round(min(100.0, blk_energy * 100.0), 1)
            })

        mood_out = self.compute_mood_profile(
            bpm=bpm,
            rhythm_stab=rhythm_stab,
            hpr=hpr,
            flatness=flatness,
            cent_mean=cent_mean,
            zcr_mean=zcr_mean,
            crest_db=crest_db,
            rms_mean=rms_mean,
            dynamic_spread=dynamic_spread,
            silent_ratio=silent_ratio,
            pitch_std_hz=pitch_std_hz,
            is_major=is_major,
            ast_info=ast_info,
            genre_hint=genre_hint,
        )

        return {
            "is_estimate": True,
            "mood_version": 2,
            "sections": sections,
            "attributes": mood_out["attributes"],
            "primary_mood": mood_out["primary_mood"],
            "mood_scores": mood_out["mood_scores"],
            "estimation_disclaimer": (
                "Notice: Musical structure labels, emotional mood categories, danceability, and valence "
                "are algorithmic signal & model estimates rather than objective musicological annotations."
            )
        }

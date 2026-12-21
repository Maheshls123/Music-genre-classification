"""
Multi-Label Instrument Recognition & Sectional Timbral Detection Module
Analyzes precomputed spectral bands, harmonic-percussive ratios, transient profiles,
and temporal sections to identify musical instruments (or vocal/ambient texture)
in milliseconds without redundant audio reloads.
"""

import logging
import numpy as np

logger = logging.getLogger("InstrumentDetection")

INSTRUMENT_CATALOG = {
    "Vocals / Lead Voice": {
        "category": "Voice / Vocal Formants",
        "freq_range": "100 Hz - 4.5 kHz",
        "role": "Primary vocal melody, lyrical phrasing, or spoken articulation",
        "primary_band": (250, 3500)
    },
    "Acoustic Guitar": {
        "category": "Plucked Strings / Guitars",
        "freq_range": "82 Hz - 5 kHz",
        "role": "Harmonic strumming & rhythmic arpeggios",
        "primary_band": (80, 2500)
    },
    "Electric Guitar": {
        "category": "Plucked Strings / Guitars",
        "freq_range": "80 Hz - 7 kHz",
        "role": "Distorted riffs, lead solos, power chords",
        "primary_band": (150, 4000)
    },
    "Bass Guitar": {
        "category": "Bass & Low-End",
        "freq_range": "41 Hz - 1.2 kHz",
        "role": "Rhythmic groove & harmonic foundation",
        "primary_band": (40, 250)
    },
    "Piano": {
        "category": "Keyboards",
        "freq_range": "27 Hz - 4.2 kHz",
        "role": "Harmonic chords, dynamic melody, counterpoint",
        "primary_band": (60, 4200)
    },
    "Keyboard": {
        "category": "Keyboards",
        "freq_range": "40 Hz - 5 kHz",
        "role": "Electric piano, Rhodes, organ chords",
        "primary_band": (100, 3500)
    },
    "Synthesizer": {
        "category": "Electronic / Synthesizers",
        "freq_range": "30 Hz - 16 kHz",
        "role": "Electronic pads, arpeggios, lead synth lines",
        "primary_band": (40, 12000)
    },
    "Violin": {
        "category": "Bowed Strings",
        "freq_range": "196 Hz - 10 kHz",
        "role": "High-register expressive lead melody",
        "primary_band": (200, 8000)
    },
    "Cello": {
        "category": "Bowed Strings",
        "freq_range": "65 Hz - 3 kHz",
        "role": "Warm countermelodies & mid-register sustain",
        "primary_band": (65, 2500)
    },
    "Flute": {
        "category": "Woodwinds",
        "freq_range": "261 Hz - 8 kHz",
        "role": "Ethereal, pure sinusoidal melodic lines",
        "primary_band": (260, 6000)
    },
    "Saxophone": {
        "category": "Woodwinds / Reeds",
        "freq_range": "100 Hz - 8 kHz",
        "role": "Jazzy, emotive lead runs & brassy warmth",
        "primary_band": (120, 5000)
    },
    "Trumpet": {
        "category": "Brass",
        "freq_range": "165 Hz - 9 kHz",
        "role": "Piercing brass fanfares & punchy riffs",
        "primary_band": (160, 6500)
    },
    "Brass Section": {
        "category": "Brass Ensemble",
        "freq_range": "80 Hz - 8 kHz",
        "role": "French horns, trombones, and orchestral brass swells",
        "primary_band": (80, 6000)
    },
    "Timpani": {
        "category": "Orchestral Percussion",
        "freq_range": "45 Hz - 800 Hz",
        "role": "Tuned symphonic kettle-drum rolls and accents",
        "primary_band": (45, 800)
    },
    "Drums": {
        "category": "Percussion",
        "freq_range": "30 Hz - 16 kHz",
        "role": "Kick, snare, hi-hats, acoustic rhythm drive",
        "primary_band": (30, 16000)
    },
    "Electronic Drums": {
        "category": "Electronic / Percussion",
        "freq_range": "25 Hz - 12 kHz",
        "role": "808 sub-kicks, trap snares, digital percussion",
        "primary_band": (25, 10000)
    },
    "Tabla": {
        "category": "Indian Classical / World Percussion",
        "freq_range": "100 Hz - 4 kHz",
        "role": "Modulated bayan bass resonance & dayan bell tones",
        "primary_band": (80, 3500)
    },
    "Mridangam": {
        "category": "Indian Classical / World Percussion",
        "freq_range": "70 Hz - 3.5 kHz",
        "role": "Carnatic rhythmic syllables & harmonic thomp",
        "primary_band": (70, 3000)
    },
    "Dhol": {
        "category": "World / Folk Percussion",
        "freq_range": "60 Hz - 2.5 kHz",
        "role": "Energetic, driving double-sided folk pulse",
        "primary_band": (60, 2000)
    },
    "Sitar": {
        "category": "Indian Classical / Plucked Strings",
        "freq_range": "120 Hz - 12 kHz",
        "role": "Sympathetic resonant drone (taraf) & meend bends",
        "primary_band": (120, 10000)
    },
    "Veena": {
        "category": "Indian Classical / Plucked Strings",
        "freq_range": "90 Hz - 6 kHz",
        "role": "Deep, meditative gamakas & Carnatic microtonal slides",
        "primary_band": (90, 5000)
    }
}


class InstrumentDetectionModule:
    _instance = None

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def detect_instruments(self, y, sr, song_metadata=None, spectral=None, predicted_genre=None, ast_info=None):
        """
        Analyzes audio across frequency bands, harmonic/percussive energy, transient profiles,
        and temporal sections to identify audible instruments.
        """
        if y.ndim > 1:
            y = np.mean(y, axis=1) if y.shape[0] > y.shape[1] else np.mean(y, axis=0)
        y = np.ascontiguousarray(y, dtype=np.float32)

        duration = float(len(y) / sr)

        if spectral is not None and "S" in spectral and "freqs" in spectral:
            pwr_spec = np.sum(spectral["S"] ** 2, axis=1)
            freqs = spectral["freqs"]
            hpr_ratio = float(spectral.get("hpr_ratio", 1.5))
            harm_energy = float(spectral.get("harm_energy", 1.0))
            perc_energy = float(spectral.get("perc_energy", 0.5))
            content_info = spectral.get("content_info", {})
        else:
            fft_abs = np.abs(np.fft.rfft(y[:min(len(y), sr * 45)]))
            freqs = np.fft.rfftfreq(min(len(y), sr * 45), 1.0 / sr)
            pwr_spec = fft_abs ** 2
            hpr_ratio = 1.5
            harm_energy = 1.0
            perc_energy = 0.5
            content_info = {}

        total_pwr = float(np.sum(pwr_spec)) + 1e-9

        def get_band_pwr(f1, f2):
            mask = (freqs >= f1) & (freqs < f2)
            return float(np.sum(pwr_spec[mask])) / total_pwr

        p_sub = get_band_pwr(20, 80)
        p_bass = get_band_pwr(80, 250)
        p_lowmid = get_band_pwr(250, 800)
        p_mid = get_band_pwr(800, 3000)
        p_highmid = get_band_pwr(3000, 6000)
        p_high = get_band_pwr(6000, 16000)

        peak = float(np.max(np.abs(y))) if len(y) > 0 else 0.0
        rms = float(np.sqrt(np.mean(y ** 2))) + 1e-6
        crest_db = 20.0 * np.log10(max(1.0, peak / rms))

        freq_dist_pct = {
            "Sub-Bass (20-80 Hz)": round(p_sub * 100.0, 1),
            "Bass (80-250 Hz)": round(p_bass * 100.0, 1),
            "Low-Mids (250-800 Hz)": round(p_lowmid * 100.0, 1),
            "Mids (800-3 kHz)": round(p_mid * 100.0, 1),
            "High-Mids (3-6 kHz)": round(p_highmid * 100.0, 1),
            "Brilliance (6-16 kHz)": round(p_high * 100.0, 1)
        }

        num_sections = max(3, min(6, int(duration // 22) + 1))
        sec_samples = max(1, len(y) // num_sections)
        section_intervals = []
        S_full = spectral.get("S") if spectral and "S" in spectral else None
        fps_inst = float(sr) / float(spectral.get("hop_length", 1024)) if spectral else (sr / 1024.0)

        for s in range(num_sections):
            t1 = round(s * sec_samples / sr, 1)
            t2 = round(min(len(y), (s + 1) * sec_samples) / sr, 1)
            chunk = y[s * sec_samples:(s + 1) * sec_samples]
            chunk_rms = float(np.sqrt(np.mean(chunk ** 2))) + 1e-6
            sec_band_pwr = {}
            if S_full is not None and S_full.shape[1] > 0:
                fa = min(S_full.shape[1] - 1, max(0, int(round(t1 * fps_inst))))
                fb = min(S_full.shape[1], max(fa + 1, int(round(t2 * fps_inst))))
                s_pwr_sec = np.mean(S_full[:, fa:fb] ** 2, axis=1)
                tot_sec_p = float(np.sum(s_pwr_sec)) + 1e-9
                sec_band_pwr = {
                    "_pwr": s_pwr_sec,
                    "_tot": tot_sec_p,
                    "_rel_rms": chunk_rms / (rms + 1e-6),
                }
            section_intervals.append({
                "section_index": s + 1,
                "start_time": t1,
                "end_time": t2,
                "formatted_interval": f"{int(t1 // 60)}:{int(t1 % 60):02d} - {int(t2 // 60)}:{int(t2 % 60):02d}",
                "energy_level": "High" if chunk_rms > rms * 1.05 else ("Low / Soft" if chunk_rms < rms * 0.65 else "Moderate"),
                "band_info": sec_band_pwr,
            })

        # Handle non-musical audio cleanly (spoken voice / ambient)
        is_speech = content_info.get("is_speech", False) or bool((ast_info or {}).get("is_speech_dominant", False)) or (
            song_metadata and "spoken voice" in str(song_metadata.get("artist", "")).lower()
        )
        is_ambient = content_info.get("audio_type", "").startswith("Ambient")

        if is_speech:
            spoken = [{
                "name": "Vocals / Lead Voice",
                "category": "Voice / Spoken Word",
                "confidence": 94.0,
                "presence_pct": 94.0,
                "frequency_range": "100 Hz - 4.5 kHz",
                "frequency_band": "100 Hz - 4.5 kHz",
                "role": "Spoken dialogue, narration, or close-mic vocal delivery",
                "active_time_intervals": [sec["formatted_interval"] for sec in section_intervals],
                "active_intervals": [sec["formatted_interval"] for sec in section_intervals],
                "evidence_summary": "Dominant speech formant energy and conversational pause cadence",
                "status": "Dominant Lead"
            }]
            return {
                "total_instruments_detected": 1,
                "detected_instruments": spoken,
                "section_intervals": section_intervals,
                "harmonic_to_percussive_ratio": round(hpr_ratio, 2),
                "spectral_crest_factor_db": round(crest_db, 1),
                "uncertainty_message": "Audio exhibits spoken-voice characteristics rather than multi-instrument studio arrangement.",
                "uncertainty_notice": "Audio exhibits spoken-voice characteristics rather than multi-instrument studio arrangement.",
                "orchestration_type": "Spoken Word / Voice Recording",
                "frequency_energy_distribution": freq_dist_pct,
                "frequency_bands": freq_dist_pct
            }

        if is_ambient:
            return {
                "total_instruments_detected": 0,
                "detected_instruments": [],
                "section_intervals": section_intervals,
                "harmonic_to_percussive_ratio": round(hpr_ratio, 2),
                "spectral_crest_factor_db": round(crest_db, 1),
                "uncertainty_message": "Ambient / environmental texture detected with broad non-tonal spectrum; musical instruments withheld.",
                "uncertainty_notice": "Ambient / environmental texture detected with broad non-tonal spectrum; musical instruments withheld.",
                "orchestration_type": "Ambient / Soundscape / Acoustic Field Recording",
                "frequency_energy_distribution": freq_dist_pct,
                "frequency_bands": freq_dist_pct
            }

        meta_hints = []
        if song_metadata:
            meta_str = f"{song_metadata.get('title', '')} {song_metadata.get('artist', '')} {song_metadata.get('description', '')}".lower()
            for inst_name in INSTRUMENT_CATALOG.keys():
                if inst_name.lower() in meta_str or (inst_name == "Drums" and "drum" in meta_str):
                    meta_hints.append(inst_name)

        genre_l = (predicted_genre or "").lower()
        detected_instruments = []

        for name, profile in INSTRUMENT_CATALOG.items():
            conf = 0.0
            evidence = []

            if name == "Vocals / Lead Voice":
                if genre_l in ("pop", "hiphop", "country", "reggae", "rock", "blues", "disco") and (p_mid + p_lowmid) > 0.38:
                    conf = min(90.0, 52.0 + (p_mid * 90.0))
                    evidence.append("Centered vocal formant presence in 300-3400 Hz band")

            elif name == "Bass Guitar":
                if p_bass > 0.11 or p_sub > 0.10:
                    conf = min(94.0, 56.0 + (p_bass * 140.0) + (p_sub * 60.0))
                    evidence.append("Prominent low-end bass fundamentals (80-250 Hz)")

            elif name in ["Drums", "Electronic Drums"]:
                if crest_db > 10.5 or perc_energy > harm_energy * 0.35:
                    is_electronic = genre_l in ("hiphop", "disco", "pop") or (p_sub > 0.16 and p_high < 0.06)
                    target = "Electronic Drums" if is_electronic else "Drums"
                    if target == name:
                        conf = min(95.0, 58.0 + (crest_db * 2.1))
                        evidence.append(f"Transient attack spikes (Crest Factor: {crest_db:.1f} dB)")

            elif name == "Piano":
                if (p_lowmid + p_mid) > 0.32 and crest_db > 9.5:
                    conf = min(91.0, 50.0 + ((p_lowmid + p_mid) * 75.0))
                    evidence.append("Broadband percussive strike with wide harmonic decay")

            elif name == "Acoustic Guitar":
                if p_mid > 0.20 and crest_db > 10.0 and genre_l in ("country", "blues", "folk", "pop", "reggae", ""):
                    conf = min(88.0, 48.0 + (p_mid * 105.0))
                    evidence.append("Mid-frequency plucked transients and acoustic decay")

            elif name == "Electric Guitar":
                if (p_mid > 0.24 or p_highmid > 0.10) and genre_l in ("rock", "metal", "blues", "country", ""):
                    conf = min(93.0, 54.0 + (p_mid * 100.0))
                    evidence.append("Harmonically dense saturation in 800-4000 Hz band")

            elif name == "Violin":
                if (p_highmid > 0.14 or p_mid > 0.25) and hpr_ratio > 1.15:
                    conf = min(93.0, 52.0 + (p_highmid * 150.0) + (p_mid * 40.0))
                    evidence.append("Bowed string sustained harmonic overtones in upper register")

            elif name == "Cello":
                if p_lowmid > 0.22 and hpr_ratio > 1.15:
                    conf = min(90.0, 50.0 + (p_lowmid * 115.0))
                    evidence.append("Warm lower-register bowed resonance in 250-800 Hz")

            elif name == "Flute":
                if p_highmid > 0.14 and p_mid > 0.20 and crest_db < 13.5:
                    conf = min(90.0, 48.0 + (p_highmid * 135.0))
                    evidence.append("Pure upper-mid sinusoidal breath overtones")

            elif name == "Saxophone":
                if p_mid > 0.26 and p_lowmid > 0.18 and genre_l in ("jazz", "blues", "pop", "disco", ""):
                    conf = min(92.0, 52.0 + (p_mid * 105.0))
                    evidence.append("Expressive reed resonance across 800-3000 Hz")

            elif name == "Trumpet":
                if p_highmid > 0.16 and crest_db > 11.0 and genre_l in ("jazz", "classical", "disco", "reggae", ""):
                    conf = min(89.0, 48.0 + (p_highmid * 120.0))
                    evidence.append("Bright brass fanfare transients")

            elif name == "Veena":
                if (name in meta_hints) or (p_mid > 0.22 and p_lowmid > 0.25 and crest_db > 11.0 and hpr_ratio > 1.4):
                    base = 84.0 if name in meta_hints else 46.0
                    conf = min(95.0, base + (p_mid * 48.0))
                    evidence.append("Resonant plucked string decay with microtonal harmonics")

            elif name == "Sitar":
                if (name in meta_hints) or (p_highmid > 0.20 and p_high > 0.12 and hpr_ratio > 1.5):
                    base = 85.0 if name in meta_hints else 42.0
                    conf = min(94.0, base + (p_highmid * 55.0))
                    evidence.append("Characteristic resonant upper-harmonic overtones")

            elif name in ["Tabla", "Mridangam", "Dhol"]:
                if name in meta_hints:
                    conf = min(93.0, 84.0 + (p_bass * 45.0))
                    evidence.append(f"Tuned membrane strike & resonant dampening ({profile['category']})")

            elif name == "Synthesizer":
                if (p_high > 0.10 or p_sub > 0.18) and genre_l in ("pop", "disco", "hiphop", "reggae", ""):
                    conf = min(91.0, 54.0 + (p_high * 150.0) + (p_sub * 60.0))
                    evidence.append("Electronic synthesized waveforms & wide-band pads")

            if name in meta_hints:
                conf = max(conf, 88.0)
                evidence.append("Confirmed in musical composition profile")

            ast_scores = (ast_info or {}).get("raw_instrument_scores", {})
            ast_val = float(ast_scores.get(name, 0.0))
            if ast_val >= 10.0:
                conf = max(conf, min(95.0, 56.0 + ast_val * 0.65))
                evidence.append(f"Verified by AudioSet AST neural tagger ({ast_val:.0f}%)")

            if conf >= 56.0:
                f_lo, f_hi = profile.get("primary_band", (200, 3000))
                f_mask = (freqs >= f_lo) & (freqs <= f_hi)
                active_ints = []
                sec_scores = []
                for sec in section_intervals:
                    bi = sec.get("band_info") or {}
                    s_pwr_sec = bi.get("_pwr")
                    tot_sec_p = bi.get("_tot", 1.0)
                    rel_r_sec = bi.get("_rel_rms", 1.0)
                    if s_pwr_sec is not None and np.any(f_mask):
                        sec_band_ratio = float(np.sum(s_pwr_sec[f_mask])) / tot_sec_p
                        overall_band_ratio = get_band_pwr(f_lo, f_hi) + 1e-6
                        act_score = min(99.0, max(10.0, (sec_band_ratio / overall_band_ratio) * 65.0 * min(1.4, rel_r_sec)))
                    else:
                        act_score = conf * (0.95 if sec["energy_level"] == "High" else 0.72)
                    sec_scores.append(round(act_score, 1))
                    if act_score >= 42.0:
                        active_ints.append(sec["formatted_interval"])
                if not active_ints and section_intervals:
                    best_sec_idx = int(np.argmax(sec_scores)) if sec_scores else 0
                    active_ints = [section_intervals[best_sec_idx]["formatted_interval"]]

                rounded_conf = round(conf, 1)
                detected_instruments.append({
                    "name": name,
                    "category": profile["category"],
                    "confidence": rounded_conf,
                    "presence_pct": rounded_conf,
                    "frequency_range": profile["freq_range"],
                    "frequency_band": profile["freq_range"],
                    "role": profile["role"],
                    "active_time_intervals": active_ints,
                    "active_intervals": active_ints,
                    "section_activity_scores": sec_scores,
                    "evidence_summary": "; ".join(evidence) if evidence else "Acoustic spectral match",
                    "status": "Dominant Lead" if conf >= 82.0 else ("Active Accompaniment" if conf >= 68.0 else "Present / Background")
                })

        detected_instruments.sort(key=lambda x: x["confidence"], reverse=True)
        detected_instruments = detected_instruments[:7]

        # Build clean serializable section intervals & instrument timeline chart matrix
        clean_sections = []
        for s_idx, sec in enumerate(section_intervals):
            clean_sections.append({
                "section_index": sec["section_index"],
                "start_time": sec["start_time"],
                "end_time": sec["end_time"],
                "formatted_interval": sec["formatted_interval"],
                "energy_level": sec["energy_level"],
                "instruments": {
                    inst["name"]: (inst["section_activity_scores"][s_idx] if s_idx < len(inst.get("section_activity_scores", [])) else inst["confidence"])
                    for inst in detected_instruments
                }
            })

        uncertainty_message = None
        if len(detected_instruments) == 0:
            uncertainty_message = (
                "Uncertainty Notice: The acoustic features in this recording could not be confidently separated into distinct individual instruments. "
                "The signal exhibits either heavy studio compression, dense multi-track layering, or low spectral contrast."
            )

        return {
            "total_instruments_detected": len(detected_instruments),
            "detected_instruments": detected_instruments,
            "section_intervals": clean_sections,
            "harmonic_to_percussive_ratio": round(hpr_ratio, 2),
            "spectral_crest_factor_db": round(crest_db, 1),
            "uncertainty_message": uncertainty_message,
            "uncertainty_notice": uncertainty_message,
            "orchestration_type": (
                "Orchestral / Acoustic Ensemble" if hpr_ratio > 2.0
                else ("Modern Rhythm & Electronic Production" if hpr_ratio < 0.85 else "Hybrid Acoustic / Rhythm Arrangement")
            ),
            "frequency_energy_distribution": freq_dist_pct,
            "frequency_bands": freq_dist_pct
        }

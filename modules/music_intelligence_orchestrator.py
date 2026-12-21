"""
AI Music Intelligence Master Orchestration Engine
Single-pass pipeline combining PyTorch CNN + MIR DSP in parallel with live
website intelligence (YouTube real listener comments, Apple Music / iTunes, JioSaavn).
"""

import os
import re
import uuid
import time
from concurrent.futures import ThreadPoolExecutor
import numpy as np

from modules.audio_preprocessing import load_full_audio, compute_spectral_features
from modules.note_detection import NoteDetectionModule
from modules.music_analysis import MusicAnalysisModule
from modules.instrument_detection import InstrumentDetectionModule
from modules.audio_fingerprinting import AudioFingerprinter
from modules.song_identification import SongIdentificationModule
from modules.genre_classification import GenreClassificationModule
from modules.genre_taxonomy import GenreTaxonomy14K
from modules.platform_search import PlatformSearchModule
from modules.review_collection import ReviewCollectionModule
from modules.sentiment_analysis import SentimentAnalysisModule
from integrations.web_intel import (
    fetch_live_song_and_reviews,
    is_searchable_song_query,
    recognize_audio_fingerprint
)
from services.universal_audio_tagger import UniversalAudioTagger
from database.database import (
    get_cached_analysis_by_hash,
    save_full_analysis,
    get_full_analysis
)


def sanitize_for_json(obj):
    if isinstance(obj, bool):
        return obj
    elif isinstance(obj, (np.floating, float)):
        return round(float(obj), 4)
    elif isinstance(obj, (np.integer, int)):
        return int(obj)
    elif isinstance(obj, (np.ndarray, list, tuple)):
        return [sanitize_for_json(x) for x in obj]
    elif isinstance(obj, dict):
        return {str(k): sanitize_for_json(v) for k, v in obj.items()}
    elif isinstance(obj, (bytes, bytearray)):
        import struct
        try:
            if len(obj) == 4:
                return round(float(struct.unpack('f', obj)[0]), 2)
            elif len(obj) == 8:
                return round(float(struct.unpack('d', obj)[0]), 2)
        except Exception:
            return 0.0
    return obj


class MusicIntelligenceOrchestrator:
    _instance = None

    def __init__(self):
        self.note_mod = NoteDetectionModule.get_instance()
        self.music_mod = MusicAnalysisModule.get_instance()
        self.inst_mod = InstrumentDetectionModule.get_instance()
        self.fingerprint_mod = AudioFingerprinter.get_instance()
        self.id_mod = SongIdentificationModule.get_instance()
        self.genre_mod = GenreClassificationModule.get_instance()
        self.platform_mod = PlatformSearchModule.get_instance()
        self.review_mod = ReviewCollectionModule.get_instance()
        self.sentiment_mod = SentimentAnalysisModule.get_instance()

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _compute_acoustic_dna(self, bpm, rms, centroid, crest_db, hpr_ratio, flatness):
        tempo_norm = min(100.0, max(15.0, (bpm / 160.0) * 80.0))
        energy_norm = min(100.0, max(10.0, (rms / 0.22) * 85.0))
        brightness_norm = min(100.0, max(15.0, (centroid / 4000.0) * 90.0))
        percussive_norm = min(100.0, max(10.0, (1.0 / (hpr_ratio + 0.3)) * 55.0))
        dynamic_norm = min(100.0, max(20.0, (crest_db / 16.0) * 85.0))
        harmonic_norm = min(100.0, max(15.0, (1.0 - min(0.85, flatness)) * 95.0))
        return {
            "Rhythmic Drive (BPM)": round(tempo_norm, 1),
            "Acoustic Energy": round(energy_norm, 1),
            "Spectral Brightness": round(brightness_norm, 1),
            "Percussive Attack": round(percussive_norm, 1),
            "Dynamic Contrast": round(dynamic_norm, 1),
            "Harmonic Richness": round(harmonic_norm, 1)
        }

    def _refine_genre_with_catalog(self, cnn_genre, cnn_conf, probabilities, song_identity, is_commercial, ast_info=None):
        """
        Combines all detected genre evidence streams (CNN + LightGBM slice mean,
        AudioSet AST neural probabilities, and verified non-spam catalog/Wikipedia priors)
        into one overall weighted mean percentage distribution across all 10 canonical
        genres, returning the highest overall mean matched genre and exact share.
        """
        probs = {str(k): float(v) for k, v in (probabilities or {}).items()}
        if not is_commercial:
            return song_identity.get("genre", "Custom Audio"), song_identity.get("confidence", 85.0), probs
        if not probs:
            return cnn_genre, cnn_conf, probs

        genres_list = list(probs.keys())

        # 1. Build AST canonical genre distribution from 2M-track AudioSet scores
        ast_scores = (ast_info or {}).get("raw_genre_scores", {})
        ast_vec = {g: 0.0 for g in genres_list}
        if ast_scores:
            ast_map = {
                "Pop": "Pop",
                "Rock": "Rock",
                "Hiphop": "Hiphop",
                "Metal": "Metal",
                "Classical": "Classical",
                "Jazz": "Jazz",
                "Blues": "Blues",
                "Country": "Country",
                "Disco": "Disco",
                "Reggae": "Reggae",
            }
            for src_g, dst_g in ast_map.items():
                if dst_g in ast_vec:
                    ast_vec[dst_g] += float(ast_scores.get(src_g, 0.0))
            if "Bollywood / Indian" in ast_scores:
                b_val = float(ast_scores["Bollywood / Indian"])
                if "Pop" in ast_vec:
                    ast_vec["Pop"] += 0.55 * b_val
                if "Classical" in ast_vec:
                    ast_vec["Classical"] += 0.25 * b_val
                if "Hiphop" in ast_vec:
                    ast_vec["Hiphop"] += 0.20 * b_val
            if "Electronic / EDM" in ast_scores:
                e_val = float(ast_scores["Electronic / EDM"])
                if "Disco" in ast_vec:
                    ast_vec["Disco"] += 0.65 * e_val
                if "Pop" in ast_vec:
                    ast_vec["Pop"] += 0.35 * e_val
            if "R&B / Soul" in ast_scores:
                r_val = float(ast_scores["R&B / Soul"])
                if "Blues" in ast_vec:
                    ast_vec["Blues"] += 0.60 * r_val
                if "Pop" in ast_vec:
                    ast_vec["Pop"] += 0.40 * r_val
            if "Instrumental / Soundtrack" in ast_scores and "Classical" in ast_vec:
                ast_vec["Classical"] += 0.60 * float(ast_scores["Instrumental / Soundtrack"])
            if "Latin / Reggaeton" in ast_scores and "Reggae" in ast_vec:
                ast_vec["Reggae"] += 0.55 * float(ast_scores["Latin / Reggaeton"])
                if "Pop" in ast_vec:
                    ast_vec["Pop"] += 0.45 * float(ast_scores["Latin / Reggaeton"])

        ast_sum = sum(ast_vec.values())
        if ast_sum > 0:
            ast_vec = {g: (v / ast_sum) * 100.0 for g, v in ast_vec.items()}

        # 2. Build verified non-spam catalog genre distribution
        wk_genres = [str(g).lower() for g in (song_identity.get("wikipedia_genres") or [])]
        mb_genres = [str(g).lower() for g in (song_identity.get("musicbrainz_genres") or [])]
        raw_tags = wk_genres + mb_genres + [
            str(song_identity.get("catalog_genre") or "").lower(),
            str(song_identity.get("id3_genre") or "").lower(),
        ]
        # Filter out any URLs/download portal domains (e.g., Koshalworld.Com)
        clean_tags = [
            t for t in raw_tags
            if t and not re.search(r"(\.com|\.in|\.net|\.org|\.co|\.pk|\.info|www\.|http|koshalworld|pagalworld|djpunjab|mrjatt|songspk|pagalsongs|wapking)", t)
        ]

        cat_weights = {
            "classical": {"Classical": 0.90, "Jazz": 0.10},
            "orchestra": {"Classical": 0.90, "Jazz": 0.10},
            "symphony": {"Classical": 0.92, "Jazz": 0.08},
            "opera": {"Classical": 0.90, "Pop": 0.10},
            "baroque": {"Classical": 0.92, "Jazz": 0.08},
            "hip-hop": {"Hiphop": 0.85, "Pop": 0.10, "Disco": 0.05},
            "hip hop": {"Hiphop": 0.85, "Pop": 0.10, "Disco": 0.05},
            "rap": {"Hiphop": 0.88, "Pop": 0.12},
            "trap": {"Hiphop": 0.85, "Disco": 0.15},
            "heavy metal": {"Metal": 0.85, "Rock": 0.15},
            "metal": {"Metal": 0.80, "Rock": 0.20},
            "arena rock": {"Rock": 0.78, "Pop": 0.14, "Metal": 0.08},
            "pop rock": {"Rock": 0.65, "Pop": 0.35},
            "alternative rock": {"Rock": 0.78, "Pop": 0.14, "Metal": 0.08},
            "indie rock": {"Rock": 0.78, "Pop": 0.22},
            "rock": {"Rock": 0.80, "Pop": 0.12, "Metal": 0.08},
            "alternative": {"Rock": 0.70, "Pop": 0.22, "Metal": 0.08},
            "dance-pop": {"Pop": 0.70, "Disco": 0.30},
            "k-pop": {"Pop": 0.75, "Disco": 0.20, "Hiphop": 0.05},
            "j-pop": {"Pop": 0.75, "Rock": 0.15, "Disco": 0.10},
            "synth-pop": {"Pop": 0.68, "Disco": 0.32},
            "electropop": {"Pop": 0.68, "Disco": 0.32},
            "pop": {"Pop": 0.82, "Disco": 0.10, "Rock": 0.08},
            "bollywood": {"Pop": 0.55, "Classical": 0.20, "Hiphop": 0.15, "Disco": 0.10},
            "filmi": {"Pop": 0.55, "Classical": 0.25, "Disco": 0.10, "Hiphop": 0.10},
            "punjabi": {"Hiphop": 0.45, "Pop": 0.40, "Disco": 0.15},
            "sufi": {"Classical": 0.55, "Pop": 0.30, "Country": 0.15},
            "electro house": {"Disco": 0.72, "Pop": 0.28},
            "progressive house": {"Disco": 0.72, "Pop": 0.28},
            "electronic": {"Disco": 0.70, "Pop": 0.20, "Hiphop": 0.10},
            "edm": {"Disco": 0.72, "Pop": 0.28},
            "house": {"Disco": 0.74, "Pop": 0.26},
            "techno": {"Disco": 0.80, "Metal": 0.10, "Pop": 0.10},
            "dance": {"Disco": 0.65, "Pop": 0.35},
            "disco": {"Disco": 0.85, "Pop": 0.15},
            "funk": {"Disco": 0.75, "Blues": 0.15, "Jazz": 0.10},
            "jazz": {"Jazz": 0.85, "Blues": 0.15},
            "blues": {"Blues": 0.85, "Jazz": 0.15},
            "r&b": {"Blues": 0.55, "Pop": 0.35, "Hiphop": 0.10},
            "soul": {"Blues": 0.60, "Pop": 0.30, "Jazz": 0.10},
            "country": {"Country": 0.85, "Rock": 0.15},
            "folk": {"Country": 0.75, "Classical": 0.15, "Pop": 0.10},
            "reggae": {"Reggae": 0.88, "Hiphop": 0.12},
            "urbano latino": {"Reggae": 0.55, "Pop": 0.30, "Hiphop": 0.15},
            "reggaeton": {"Reggae": 0.60, "Hiphop": 0.25, "Pop": 0.15},
            "latin": {"Reggae": 0.50, "Pop": 0.35, "Disco": 0.15},
        }

        cat_vec = {g: 0.0 for g in genres_list}
        matched_cat_count = 0
        for tag in clean_tags:
            if tag == "vocal" and float(probs.get("Classical", 0.0)) >= 30.0:
                vec = {"Classical": 0.90, "Jazz": 0.10}
            else:
                vec = None
                for kw, dist in cat_weights.items():
                    if kw in tag:
                        vec = dist
                        break
            if vec:
                matched_cat_count += 1
                for k_g, k_w in vec.items():
                    if k_g in cat_vec:
                        cat_vec[k_g] += k_w * 100.0
                if matched_cat_count >= 2:
                    break

        cat_sum = sum(cat_vec.values())
        if cat_sum > 0:
            cat_vec = {g: (v / cat_sum) * 100.0 for g, v in cat_vec.items()}

        # 3. Compute Weighted Overall Mean Across All 10 Genres
        final_probs = {}
        max_cnn = max(probs.values()) if probs else 0.0
        for g in genres_list:
            p_cnn = probs.get(g, 0.0)
            p_ast = ast_vec.get(g, 0.0)
            p_cat = cat_vec.get(g, 0.0)
            if cat_sum > 0 and ast_sum > 0:
                val = 0.35 * p_cnn + 0.20 * p_ast + 0.45 * p_cat
            elif cat_sum > 0:
                val = 0.45 * p_cnn + 0.55 * p_cat
            elif ast_sum > 0:
                w_ast = 0.15 if max_cnn >= 70.0 else 0.38
                val = (1.0 - w_ast) * p_cnn + w_ast * p_ast
            else:
                val = p_cnn
            final_probs[g] = round(val, 2)

        total_sum = sum(final_probs.values()) or 100.0
        for g in final_probs:
            final_probs[g] = round((final_probs[g] / total_sum) * 100.0, 2)

        best_genre = max(final_probs, key=final_probs.get)
        diff = round(100.0 - sum(final_probs.values()), 2)
        final_probs[best_genre] = round(final_probs[best_genre] + diff, 2)

        return best_genre, final_probs[best_genre], final_probs

    def _build_ai_insights(self, song_identity, predicted_genre, genre_conf, key_scale, tempo_res, dynamics_res, inst_res, sentiment_res, is_commercial):
        title = song_identity.get("title", "Audio Track")
        audio_type = song_identity.get("audio_type", "Musical Recording")
        key_str = key_scale.get("key", "C Major")
        scale_str = key_scale.get("scale", "Diatonic Mode")
        bpm = tempo_res.get("bpm", 120.0)
        dyn_prof = dynamics_res.get("dynamic_profile", "Consistent Energy")
        crest_db = dynamics_res.get("crest_factor_db", 12.0)

        top_insts = [i["name"] for i in inst_res.get("detected_instruments", [])[:4]]
        inst_text = ", ".join(top_insts) if top_insts else "broadband spectral formants"
        orch_type = inst_res.get("orchestration_type", "Acoustic Arrangement")

        if not is_commercial:
            return {
                "musical_characteristics": (
                    f"Classified as {audio_type} ({dyn_prof} dynamics, "
                    f"crest factor {crest_db} dB). Spectral energy centers around {key_str} with an apparent cadence of {bpm:.1f} BPM."
                ),
                "instrumentation_arrangement": (
                    f"{orch_type}. Primary acoustic signature focuses on {inst_text} rather than commercial multi-track song instrumentation."
                ),
                "audience_feedback": (
                    f"'{title}' is recognized as a custom or non-commercial audio recording. Commercial reviews are omitted."
                ),
                "curatorial_recommendation": (
                    "Best suited for voice/podcast archival, sound design reference, or custom acoustic diagnostics."
                )
            }

        rev_count = sentiment_res.get("total_reviews_analyzed", 0)
        if rev_count > 0:
            pos_pct = sentiment_res.get("positive_pct", 0.0)
            avg_r = sentiment_res.get("average_rating", 0.0)
            aud_text = (
                f"Analyzed {rev_count} real listener reviews fetched from public YouTube discussions and website submissions, "
                f"yielding {avg_r:.1f} / 5.0 stars ({pos_pct:.0f}% positive sentiment)."
            )
        else:
            aud_text = (
                f"No live public listener reviews were found online for '{title}' yet. "
                "You can submit the first verified listener review using the form."
            )

        return {
            "musical_characteristics": (
                f"Anchored in {key_str} ({scale_str}) at {bpm:.1f} BPM with {dyn_prof.lower()} dynamics "
                f"({crest_db} dB crest factor). Identified style: {predicted_genre} ({genre_conf:.1f}% confidence)."
            ),
            "instrumentation_arrangement": (
                f"{orch_type}. Prominent acoustic presence detected in {inst_text}, providing clear frequency separation."
            ),
            "audience_feedback": aud_text,
            "curatorial_recommendation": (
                f"Ideal for {predicted_genre} collections, {tempo_res.get('tempo_description', 'thematic').split('(')[0].strip().lower()} playlists, and musicological analysis."
            )
        }

    def _build_genre_explanation(self, predicted_genre, conf, probabilities, tempo_res, dynamics_res, spectral, ast_res, song_identity):
        bpm = tempo_res.get("bpm", 120.0)
        hpr = round(float(spectral.get("hpr_ratio", 1.0)), 2)
        cent = round(float(spectral.get("spectral_centroid_mean", 1800.0)), 0)
        rolloff = round(float(spectral.get("spectral_rolloff_mean", 4000.0)), 0)
        crest = dynamics_res.get("crest_factor_db", 12.0)
        bands = dynamics_res.get("frequency_bands") or {}
        top_band = max(bands.items(), key=lambda x: x[1])[0] if bands else "Mids"
        top_band_pct = bands.get(top_band, 0.0) if bands else 0.0
        ast_tags = ", ".join(f"{g['genre']} ({g['score']:.0f}%)" for g in (ast_res or {}).get("top_genres", [])[:3])
        cat_g = song_identity.get("catalog_genre") or ""
        parts = [
            f"Classified as {predicted_genre} ({conf:.1f}% weighted ensemble share) from tempo {bpm:.1f} BPM, crest factor {crest} dB, and harmonic-to-percussive ratio {hpr:.2f}.",
            f"Dominant spectral energy sits in {top_band} ({top_band_pct:.1f}%), with mean spectral centroid at {cent:.0f} Hz and rolloff at {rolloff:.0f} Hz."
        ]
        if ast_tags:
            parts.append(f"AudioSet AST 527-class neural features highlighted: {ast_tags}.")
        if cat_g and song_identity.get("matched_catalog"):
            parts.append(f"Cross-referenced with verified catalog genre tag '{cat_g}'.")
        return " ".join(parts)

    def analyze_audio(
        self,
        audio_path,
        original_filename=None,
        file_url=None,
        force_reanalyze=False,
        segment_start=None,
        segment_end=None,
        progress_callback=None
    ):
        """
        Executes end-to-end full recording (or user-selected segment) intelligence analysis
        with parallel live web review fetching.
        """
        t_start = time.time()

        def _emit_stage(stage_key, stage_label, detail=""):
            if callable(progress_callback):
                try:
                    progress_callback(stage_key, stage_label, detail)
                except Exception:
                    pass

        _emit_stage("preparing", "Preparing audio", "Validating track headers and audio waveform")

        is_segment = segment_start is not None or segment_end is not None
        base_hash = self.fingerprint_mod.compute_file_hash(audio_path)
        file_hash = base_hash if not is_segment else f"{base_hash}_seg_{segment_start or 0}_{segment_end or 'end'}"
        if not force_reanalyze and not is_segment:
            cached_id = get_cached_analysis_by_hash(file_hash)
            if cached_id:
                cached_data = get_full_analysis(cached_id)
                if cached_data:
                    cached_artist = str(cached_data.get("artist") or "").strip().lower()
                    cached_eng = str(cached_data.get("engine_used") or "")
                    fn_base = os.path.splitext(os.path.basename(audio_path))[0].lower()
                    is_stale_unrecognized = (
                        bool(cached_data.get("is_commercial", True))
                        and "benchmark archive" not in cached_artist
                        and "synthesized" not in cached_eng.lower()
                        and (
                            cached_artist in ("", "featured artist", "various artists")
                            or ("pytorch cnn + lightgbm & mir analyzer" in cached_eng.lower() and len(cached_data.get("reviews") or []) == 0 and len(fn_base) <= 16)
                        )
                    )
                    if not is_stale_unrecognized:
                        if not (cached_data.get("taxonomy_14k") or {}).get("mean_distribution"):
                            cached_data["taxonomy_14k"] = GenreTaxonomy14K.get_instance().classify_song(
                                probabilities=cached_data.get("probabilities", {}),
                                bpm=cached_data.get("bpm", 120.0),
                                mood_attrs=(cached_data.get("structure_and_mood") or {}).get("attributes", {}),
                                detected_instruments=cached_data.get("detected_instruments", []),
                                song_identity={
                                    "title": cached_data.get("song_title", ""),
                                    "artist": cached_data.get("artist", ""),
                                    "catalog_genre": cached_data.get("subgenre", ""),
                                    "subgenre": cached_data.get("subgenre", ""),
                                    "film_movie": cached_data.get("film_movie", ""),
                                    "language": cached_data.get("language", ""),
                                    "audio_type": cached_data.get("audio_type", ""),
                                },
                                is_commercial=bool(cached_data.get("is_commercial", True)),
                                top_k=80
                            )
                        _emit_stage("finalizing", "Preparing final results", "Loaded verified analysis record")
                        return sanitize_for_json(cached_data)

        analysis_id = str(uuid.uuid4())[:12]
        filename = original_filename or os.path.basename(audio_path)

        # Extract initial ID3 / filename identity + load waveform & spectral features first
        clean_meta = self.id_mod.extract_id3_or_clean_identity(audio_path, filename)
        y, sr, duration = load_full_audio(audio_path)
        segment_label = "Full Track (100%)"
        if is_segment and len(y) > 0:
            s_a_sec = max(0.0, float(segment_start or 0.0))
            s_b_sec = min(duration, float(segment_end)) if segment_end is not None and float(segment_end) > s_a_sec else duration
            i_a = min(len(y) - 1, int(round(s_a_sec * sr)))
            i_b = min(len(y), max(i_a + max(1, sr // 2), int(round(s_b_sec * sr))))
            y = np.ascontiguousarray(y[i_a:i_b], dtype=np.float32)
            duration = float(len(y) / sr)
            segment_label = f"Segment {s_a_sec:.1f}s - {min(s_b_sec, s_a_sec + duration):.1f}s"

        # 2. Compute shared Spectral Features ONCE (~40ms) and launch AudioSet AST in background
        _emit_stage("features", "Extracting audio features", "Computing STFT, 128-band Log-Mel, MFCC, and Chroma matrices")
        spectral = compute_spectral_features(y, sr)
        content_info = spectral.get("content_info", {})

        bg_executor = ThreadPoolExecutor(max_workers=3)
        ast_future = bg_executor.submit(
            UniversalAudioTagger.get_instance().analyze_waveform, y, sr
        )

        # Listen directly to waveform via Shazam Acoustic Fingerprint if filename/ID3 lacks complete track+artist
        raw_fn_l = filename.lower()
        is_benchmark_archive = bool(re.match(r'^(blues|classical|country|disco|hiphop|jazz|metal|pop|reggae|rock)\.\d{4,6}', raw_fn_l))
        is_non_music_raw = bool(content_info.get("is_speech")) or str(content_info.get("audio_type", "")).startswith("Ambient")
        has_complete_id = is_searchable_song_query(clean_meta["title"], clean_meta["artist"]) and clean_meta["artist"] not in ("Featured Artist", "Various Artists", "")

        fp_tried = False
        shazam_hit = None
        if not is_benchmark_archive and not is_non_music_raw and not has_complete_id:
            fp_tried = True
            fp_hit = recognize_audio_fingerprint(audio_path, y=y, sr=sr)
            if fp_hit and fp_hit.get("title"):
                shazam_hit = fp_hit
                clean_meta["title"] = fp_hit["title"]
                if fp_hit.get("artist"):
                    clean_meta["artist"] = fp_hit["artist"]
                if fp_hit.get("album"):
                    clean_meta["album"] = fp_hit["album"]
                if fp_hit.get("release_date"):
                    clean_meta["release_date"] = fp_hit["release_date"]

        web_future = bg_executor.submit(
            fetch_live_song_and_reviews, clean_meta["title"], clean_meta["artist"]
        )

        # 3. Deep Musical Note & Pitch Analysis
        _emit_stage("notes", "Estimating notes and pitches", "Running strict 1-second YIN fundamental frequency analysis")
        notes_res = self.note_mod.extract_notes_and_melody(y, sr, spectral=spectral)

        # 4. MIR (Key, Scale, Chords, Tempo, Dynamics, Bands)
        _emit_stage("patterns", "Analysing musical patterns", "Detecting key signature, chords, tempo BPM, and spectral dynamics")
        chroma_vec = np.mean(spectral["chroma_stft"], axis=1)
        key_scale = self.music_mod.estimate_key_and_scale(chroma_vec)
        chord_res = self.music_mod.estimate_chord_progression(y, sr, chroma=spectral["chroma_stft"])
        tempo_res = self.music_mod.analyze_tempo_and_rhythm(y, sr, spectral=spectral)
        dynamics_res = self.music_mod.analyze_audio_spectral_and_dynamics(y, sr, spectral=spectral)

        music_data = {
            "key_and_scale": key_scale,
            "chords": chord_res,
            "tempo": tempo_res,
            "dynamics": dynamics_res
        }

        # 5. Audio Fingerprint
        fp_res = self.fingerprint_mod.generate_acoustic_fingerprint(y, sr, spectral=spectral)

        # 6. Fast Batched CNN Genre Classification + Pillow Spectrogram
        _emit_stage("genres", "Predicting genres", "Running PyTorch CNN + LightGBM ensemble across 1-second slices")
        spec_filename = f"spec_{analysis_id}.png"
        spec_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static", "generated", "spectrograms")
        os.makedirs(spec_dir, exist_ok=True)
        spec_path = os.path.join(spec_dir, spec_filename)

        genre_res = self.genre_mod.classify_waveform(y, sr, mel_db=spectral["mel_db"], spec_out_path=spec_path)
        spectrogram_url = f"/static/generated/spectrograms/{spec_filename}"
        cnn_genre = genre_res.get("predicted_genre", "Classical")
        cnn_conf = genre_res.get("confidence", 85.0)
        probabilities = genre_res.get("probabilities", {})
        timeline = genre_res.get("timeline", [])

        # Enrich each 1-second timeline slice with aligned note, frequency, and chord readings
        notes_sec_list = notes_res.get("detected_notes_list", [])
        chords_sec_list = chord_res.get("chords_timeline", [])
        for idx, tl in enumerate(timeline):
            if idx < len(notes_sec_list):
                nl = notes_sec_list[idx]
                tl["note"] = nl.get("note", "Rest")
                tl["frequency_hz"] = nl.get("frequency_hz", 0.0)
                if "is_silent" not in tl:
                    tl["is_silent"] = nl.get("is_silent", False)
                if "state" not in tl:
                    tl["state"] = nl.get("state", "Active Music")
            if idx < len(chords_sec_list):
                tl["chord"] = chords_sec_list[idx].get("chord", "")

        # Collect live web and AudioSet AST results (per-fetcher timeouts ensure partial matches never drop)
        try:
            web_intel = web_future.result(timeout=12.0)
        except Exception:
            web_intel = {"searched": False, "youtube_videos": [], "itunes_match": None, "jiosaavn_match": None, "real_reviews": []}
        try:
            ast_res = ast_future.result(timeout=3.5)
        except Exception:
            ast_res = {}
        finally:
            bg_executor.shutdown(wait=False)

        # If filename search yielded zero online catalog matches, listen via audio fingerprint as fallback
        if (
            not is_benchmark_archive
            and not is_non_music_raw
            and not fp_tried
            and not ast_res.get("is_speech_dominant", False)
            and not web_intel.get("itunes_match")
            and not web_intel.get("jiosaavn_match")
            and not web_intel.get("real_reviews")
        ):
            fp_hit = recognize_audio_fingerprint(audio_path, y=y, sr=sr)
            if fp_hit and fp_hit.get("title"):
                shazam_hit = fp_hit
                clean_meta["title"] = fp_hit["title"]
                if fp_hit.get("artist"):
                    clean_meta["artist"] = fp_hit["artist"]
                if fp_hit.get("album"):
                    clean_meta["album"] = fp_hit["album"]
                if fp_hit.get("release_date"):
                    clean_meta["release_date"] = fp_hit["release_date"]
                web_intel = fetch_live_song_and_reviews(clean_meta["title"], clean_meta["artist"])

        if shazam_hit:
            web_intel["shazam_match"] = shazam_hit

        # 7. Song Identification & Content-Type Distinction
        _emit_stage("metadata", "Identifying song metadata", "Cross-checking acoustic waveform, catalogs, and reviews")
        audio_meta = {
            "duration": round(duration, 2),
            "sample_rate": sr,
            "bpm": tempo_res["bpm"],
            "key": key_scale["key"],
            "scale": key_scale["scale"],
            "dynamic_profile": dynamics_res.get("dynamic_profile", "Consistent Energy")
        }
        song_identity = self.id_mod.identify_song(
            audio_path=audio_path,
            notes_data=notes_res,
            music_data=music_data,
            audio_meta=audio_meta,
            original_filename=filename,
            content_info=content_info,
            predicted_genre=cnn_genre,
            web_intel=web_intel,
            clean_meta=clean_meta,
            ast_info=ast_res
        )

        is_commercial = bool(song_identity.get("matched_catalog", True))
        predicted_genre, confidence, probabilities = self._refine_genre_with_catalog(
            cnn_genre, cnn_conf, probabilities, song_identity, is_commercial, ast_info=ast_res
        )

        if is_commercial and not song_identity.get("subgenre") and ast_res.get("top_genres"):
            song_identity["subgenre"] = " • ".join(g["genre"] for g in ast_res["top_genres"][:2])

        # 8. Multi-Label Instrument Recognition
        _emit_stage("instruments", "Analysing instruments", "Fusing HPSS cues, spectral bands, and AudioSet neural tags")
        inst_res = self.inst_mod.detect_instruments(
            y, sr, song_metadata=song_identity, spectral=spectral, predicted_genre=predicted_genre, ast_info=ast_res
        )

        # 9. Cross-Platform Matching
        platform_res = self.platform_mod.find_all_platform_matches(
            song_title=song_identity.get("title", filename),
            artist=song_identity.get("artist", "Featured Artist"),
            duration=duration,
            is_commercial=is_commercial,
            web_intel=web_intel
        )

        # 10. Real Multi-Platform Review Collection (YouTube Live Comments + Website DB Submissions)
        reviews_res = self.review_mod.collect_reviews_for_song(
            song_title=song_identity.get("title", filename),
            artist=song_identity.get("artist", "Featured Artist"),
            genre=predicted_genre,
            is_commercial=is_commercial,
            web_intel=web_intel,
            song_id=song_identity.get("id") or analysis_id
        )

        # 11. NLP Sentiment Analysis
        sentiment_res = self.sentiment_mod.compute_aggregate_sentiment(
            reviews=reviews_res.get("all_reviews", []),
            song_title=song_identity.get("title", filename)
        )

        # 12. Acoustic DNA, Structure & Mood Estimates, Explainability & 4-Pillar Executive Insights
        _emit_stage("visuals", "Generating visualisations", "Scoring 15,395 genres, song sections, mood radar, and waveforms")
        structure_and_mood = self.music_mod.analyze_structure_and_mood(
            y=y,
            sr=sr,
            spectral=spectral,
            tempo_res=tempo_res,
            dynamics_res=dynamics_res,
            notes_res=notes_res,
            key_scale=key_scale,
            ast_info=ast_res,
            genre_hint=f"{predicted_genre} {song_identity.get('subgenre', '')}"
        )

        secondary_genres = [
            {"genre": g_name, "confidence": round(g_val, 1)}
            for g_name, g_val in sorted(probabilities.items(), key=lambda x: x[1], reverse=True)
            if g_name != predicted_genre and g_val >= 8.0
        ][:3]
        for ag in (ast_res or {}).get("top_genres", [])[:3]:
            g_lbl = ag.get("genre", "")
            if g_lbl and g_lbl != predicted_genre and not any(s["genre"] == g_lbl for s in secondary_genres):
                secondary_genres.append({"genre": g_lbl, "confidence": round(float(ag.get("score", 0.0)), 1)})

        genre_explanation = self._build_genre_explanation(
            predicted_genre, confidence, probabilities, tempo_res, dynamics_res, spectral, ast_res, song_identity
        )

        taxonomy_14k = GenreTaxonomy14K.get_instance().classify_song(
            probabilities=probabilities,
            bpm=tempo_res.get("bpm", 120.0),
            spectral=spectral,
            mood_attrs=(structure_and_mood or {}).get("attributes", {}),
            detected_instruments=inst_res.get("detected_instruments", []),
            ast_info=ast_res,
            song_identity=song_identity,
            is_commercial=is_commercial,
            top_k=80
        )

        base_gtzan_genre = predicted_genre
        base_gtzan_conf = confidence
        if is_commercial and taxonomy_14k.get("primary_micro_genre"):
            display_genre = taxonomy_14k["primary_micro_genre"]
            display_conf = taxonomy_14k.get("primary_micro_confidence", confidence)
            matched_cnt = taxonomy_14k.get("matching_genres_count", 0)
            total_tax = taxonomy_14k.get("total_genres_evaluated", 15310)
            genre_explanation = (
                f"Matched across {total_tax:,} global genres -> #1 Best Match: {display_genre} "
                f"({display_conf:.1f}% acoustic fit, {taxonomy_14k.get('primary_mean_share', 0):.1f}% of 100% Overall Mean across top matched styles; "
                f"{matched_cnt:,} compatible subgenres found). "
                + genre_explanation
            )
        else:
            display_genre = predicted_genre
            display_conf = confidence

        acoustic_dna = self._compute_acoustic_dna(
            bpm=tempo_res["bpm"],
            rms=dynamics_res.get("rms_energy", spectral["rms_mean"]),
            centroid=spectral["spectral_centroid_mean"],
            crest_db=dynamics_res.get("crest_factor_db", 12.0),
            hpr_ratio=spectral.get("hpr_ratio", 1.5),
            flatness=spectral.get("spectral_flatness_mean", 0.2)
        )
        ai_insights = self._build_ai_insights(
            song_identity=song_identity,
            predicted_genre=predicted_genre,
            genre_conf=confidence,
            key_scale=key_scale,
            tempo_res=tempo_res,
            dynamics_res=dynamics_res,
            inst_res=inst_res,
            sentiment_res=sentiment_res,
            is_commercial=is_commercial
        )

        elapsed_ms = round((time.time() - t_start) * 1000.0, 1)

        full_data = {
            "id": analysis_id,
            "filename": filename,
            "file_hash": file_hash,
            "file_url": file_url or f"/uploads/{filename}",
            "segment_label": segment_label,
            "duration": round(duration, 2),
            "sample_rate": sr,
            "bpm": tempo_res["bpm"],
            "beat_count": tempo_res.get("beat_count", 0),
            "beat_times": tempo_res.get("beat_times", []),
            "rhythm_stability_pct": tempo_res.get("rhythm_stability_pct", 65.0),
            "meter_estimate": tempo_res.get("meter_estimate", "4/4 Standard Time"),
            "rms_energy": dynamics_res.get("rms_energy", round(spectral["rms_mean"], 4)),
            "key_signature": key_scale["key"],
            "scale": key_scale["scale"],
            "genre": display_genre,
            "genre_confidence": display_conf,
            "base_gtzan_genre": base_gtzan_genre,
            "base_gtzan_confidence": base_gtzan_conf,
            "probabilities": probabilities,
            "secondary_genres": secondary_genres[:5],
            "taxonomy_14k": taxonomy_14k,
            "genre_explanation": genre_explanation,
            "timeline": timeline,
            "num_slices_evaluated": genre_res.get("num_slices_evaluated", len(timeline) or 1),
            "spectrogram_url": spectrogram_url,
            "acoustic_dna": acoustic_dna,
            "audio_lab": spectral.get("audio_lab", {}),
            "structure_and_mood": structure_and_mood,
            "song_title": song_identity.get("title", filename),
            "artist": song_identity.get("artist", "Featured Artist"),
            "primary_artist": song_identity.get("primary_artist", song_identity.get("artist", "")),
            "featured_artists": song_identity.get("featured_artists", ""),
            "album": song_identity.get("album", "Studio Master"),
            "film_movie": song_identity.get("film_movie", ""),
            "composer": song_identity.get("composer", ""),
            "lyricist": song_identity.get("lyricist", ""),
            "starring": song_identity.get("starring", ""),
            "producer_label": song_identity.get("producer_label", ""),
            "language": song_identity.get("language", ""),
            "version_type": song_identity.get("version_type", "Original Recording"),
            "audio_type": song_identity.get("audio_type", "Musical Recording"),
            "release_date": song_identity.get("release_date", "Digital Master"),
            "artwork_url": song_identity.get("artwork_url", ""),
            "artwork_source": song_identity.get("artwork_source", "Acoustic Cover"),
            "subgenre": song_identity.get("subgenre", ""),
            "youtube_url": song_identity.get("youtube_url", ""),
            "provider_comparison": song_identity.get("provider_comparison", []),
            "provider_agreement": song_identity.get("provider_agreement", ""),
            "match_confidence": song_identity.get("confidence", 95.0),
            "is_commercial": is_commercial,
            "notes_list": notes_res.get("detected_notes_list", []),
            "note_sequence_preview": notes_res.get("note_sequence_preview", []),
            "notes_motif_analysis": (
                f"Per-second analysis across {notes_res.get('total_notes_detected', 0)}s "
                f"({notes_res.get('silent_seconds_count', 0)}s quiet/pause readings included): "
                f"{notes_res.get('note_sequence_string', '')}"
            ),
            "pitch_contour_samples": notes_res.get("pitch_contour_samples", []),
            "polyphonic_pitch_profile": notes_res.get("polyphonic_pitch_profile", []),
            "chords_timeline": chord_res.get("chords_timeline", []),
            "detected_instruments": inst_res.get("detected_instruments", []),
            "instrument_sections": inst_res.get("section_intervals", []),
            "orchestration_type": inst_res.get("orchestration_type", "Acoustic Ensemble"),
            "uncertainty_message": inst_res.get("uncertainty_message"),
            "frequency_bands": dynamics_res.get("frequency_bands", {}),
            "platform_matches": platform_res.get("platform_matches", []),
            "all_reviews": reviews_res.get("all_reviews", []),
            "platform_counts": reviews_res.get("platform_counts", {}),
            "sentiment_summary": sentiment_res,
            "ai_insights": ai_insights,
            "disclaimer": notes_res.get("analysis_limitations", ""),
            "fingerprint": fp_res.get("fingerprint_id", "AFP-CUSTOM"),
            "engine_used": song_identity.get("engine_used", "AI Music Intelligence Engine"),
            "song_description": song_identity.get("description", ""),
            "processing_time_ms": elapsed_ms
        }

        _emit_stage("finalizing", "Preparing final results", "Saving verified intelligence record and formatting output")
        clean_full_data = sanitize_for_json(full_data)
        try:
            save_full_analysis(clean_full_data)
        except Exception as db_err:
            print(f"Error saving analysis to DB: {db_err}")

        return clean_full_data

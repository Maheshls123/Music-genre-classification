"""
Flask Web Application & API Server for Music Genre Classification
Powered by PyTorch CNN, Librosa, and Apple Music-inspired Frontend.
"""

import os
import sys
import uuid
import time
import threading
from flask import Flask, request, jsonify, render_template, send_from_directory
from werkzeug.utils import secure_filename

# Add project root to sys.path
PROJECT_ROOT = os.path.abspath(os.path.dirname(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from database.db_manager import init_db, add_history, get_all_history, delete_history, update_history
from database.reviews_manager import init_reviews_db, add_user_review, get_song_reviews
from database.database import (
    init_intelligence_db,
    get_full_analysis,
    get_platform_matches_by_id,
    get_reviews_by_id,
    get_instruments_by_id,
    get_music_notes_by_id
)
from modules.music_intelligence_orchestrator import MusicIntelligenceOrchestrator, sanitize_for_json
from modules.genre_taxonomy import GenreTaxonomy14K
from modules.emotion_recommender import EmotionRecommenderEngine
from services.sentiment_service import SentimentService
from services.prediction_service import PredictionService, ModelNotAvailableError
from preprocessing.audio_processor import GENRES

app = Flask(__name__, static_folder="static", template_folder="templates")
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024  # 50 MB maximum upload
app.config['UPLOAD_FOLDER'] = os.path.join(PROJECT_ROOT, "uploads")
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0


@app.after_request
def _disable_stale_static_cache(response):
    if response.mimetype in ("text/html", "application/javascript", "text/javascript", "text/css"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
    return response
ALLOWED_EXTENSIONS = {'wav', 'mp3', 'ogg', 'flac', 'm4a'}

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(os.path.join(PROJECT_ROOT, "static", "generated", "spectrograms"), exist_ok=True)

# Initialize databases
init_db()
init_reviews_db()
init_intelligence_db()

# Genuine backend analysis progress tracker (keyed by optional client job_id)
_PREDICT_PROGRESS_LOCK = threading.Lock()
_PREDICT_PROGRESS = {}


def _update_predict_job(job_id, stage_key, stage_label, detail="", status="running"):
    if not job_id:
        return
    now = time.time()
    with _PREDICT_PROGRESS_LOCK:
        # Prune stale completed/abandoned jobs older than 15 minutes
        stale = [k for k, v in _PREDICT_PROGRESS.items() if now - v.get("updated_at", now) > 900]
        for k in stale:
            _PREDICT_PROGRESS.pop(k, None)

        rec = _PREDICT_PROGRESS.get(job_id)
        if not rec:
            rec = {
                "job_id": job_id,
                "status": status,
                "current_stage": stage_key,
                "stage_label": stage_label,
                "detail": detail,
                "completed_stages": [],
                "updated_at": now,
            }
            _PREDICT_PROGRESS[job_id] = rec
        else:
            prev = rec.get("current_stage")
            if prev and prev != stage_key and prev not in rec["completed_stages"]:
                rec["completed_stages"].append(prev)
            rec["status"] = status
            rec["current_stage"] = stage_key
            rec["stage_label"] = stage_label
            rec["detail"] = detail
            rec["updated_at"] = now

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


GENRE_DETAILS = [
    {
        "id": "blues",
        "name": "Blues",
        "description": "Rooted in African-American musical traditions from the Deep South, characterized by 12-bar chord progressions, expressive pitch bending (blue notes), and poignant lyrical narratives.",
        "gradient": "linear-gradient(135deg, #1e3c72 0%, #2a5298 100%)",
        "color": "#2a5298",
        "instruments": ["Electric Guitar", "Harmonica", "Bass", "Drums", "Piano"]
    },
    {
        "id": "classical",
        "name": "Classical",
        "description": "Rooted in Western art music traditions spanning the Baroque, Classical, and Romantic eras, distinguished by complex orchestral arrangements, acoustic instrumentation, and formal symphonic structures.",
        "gradient": "linear-gradient(135deg, #434343 0%, #000000 100%)",
        "color": "#e0a96d",
        "instruments": ["Violin", "Cello", "Piano", "Flute", "Orchestra"]
    },
    {
        "id": "country",
        "name": "Country",
        "description": "Originating in rural southern and western American folk traditions, featuring acoustic instruments like fiddles and steel guitars with storytelling lyrics centered around everyday life.",
        "gradient": "linear-gradient(135deg, #8a2387 0%, #e94057 50%, #f27121 100%)",
        "color": "#f27121",
        "instruments": ["Acoustic Guitar", "Banjo", "Fiddle", "Pedal Steel", "Harmonica"]
    },
    {
        "id": "disco",
        "name": "Disco",
        "description": "High-energy dance music developed in 1970s nightlife, driven by four-on-the-floor bass drums, syncopated electric basslines, orchestral strings, and infectious dance tempos.",
        "gradient": "linear-gradient(135deg, #f12711 0%, #f5af19 100%)",
        "color": "#ff007f",
        "instruments": ["Synthesizer", "Drum Machine", "Bass Guitar", "Brass", "Strings"]
    },
    {
        "id": "hiphop",
        "name": "Hip-Hop",
        "description": "Born in the Bronx in the 1970s, defined by rhythmic speech (rapping), looped sampling, syncopated boom-bap or 808 drum patterns, DJing, and dynamic sub-bass.",
        "gradient": "linear-gradient(135deg, #0f2027 0%, #203a43 50%, #2c5364 100%)",
        "color": "#00f2fe",
        "instruments": ["Sampler", "Drum Machine (808)", "Synthesizer", "Turntables", "Vocals"]
    },
    {
        "id": "jazz",
        "name": "Jazz",
        "description": "An American art form rooted in New Orleans, celebrated for complex swing rhythms, improvisation, altered chords, polyphony, and emotional instrumental solos.",
        "gradient": "linear-gradient(135deg, #3a1c71 0%, #d76d77 50%, #ffaf7b 100%)",
        "color": "#d76d77",
        "instruments": ["Saxophone", "Trumpet", "Upright Bass", "Piano", "Drums"]
    },
    {
        "id": "metal",
        "name": "Metal",
        "description": "Subgenre of rock defined by highly distorted electric guitars, emphatic rhythm sections, intense tempos, technical guitar solos, and aggressive vocal dynamics.",
        "gradient": "linear-gradient(135deg, #141e30 0%, #243b55 100%)",
        "color": "#fa2d48",
        "instruments": ["Distorted Guitar", "Bass", "Double-Kick Drums", "Vocals"]
    },
    {
        "id": "pop",
        "name": "Pop",
        "description": "Mainstream popular music emphasizing catchy melodic hooks, verse-chorus song structures, polished contemporary electronic production, and danceable beats.",
        "gradient": "linear-gradient(135deg, #ff0844 0%, #ffb199 100%)",
        "color": "#fc3c44",
        "instruments": ["Synthesizer", "Digital Drums", "Vocals", "Bass", "Keyboards"]
    },
    {
        "id": "reggae",
        "name": "Reggae",
        "description": "Jamaican musical style characterized by offbeat staccato guitar or piano chords ('skank'), prominent melodic basslines, socially conscious lyrics, and relaxed tempos.",
        "gradient": "linear-gradient(135deg, #11998e 0%, #38ef7d 100%)",
        "color": "#38ef7d",
        "instruments": ["Bass Guitar", "Electric Guitar", "Drums", "Organ", "Percussion"]
    },
    {
        "id": "rock",
        "name": "Rock",
        "description": "Classic genre centered around the electric guitar, driving 4/4 rhythm section, driving riffs, and expressive vocals exploring diverse subgenres from classic to alternative.",
        "gradient": "linear-gradient(135deg, #c31432 0%, #240b36 100%)",
        "color": "#ff3b30",
        "instruments": ["Electric Guitar", "Acoustic Guitar", "Bass", "Drums", "Vocals"]
    }
]


# ==========================================
# PAGE ROUTES
# ==========================================

@app.route('/')
def index():
    return render_template('index.html')


# ==========================================
# API ENDPOINTS
# ==========================================

@app.route('/api/health', methods=['GET'])
def health():
    service = PredictionService.get_instance()
    metrics_path = os.path.join(PROJECT_ROOT, "evaluation", "generated_metrics", "metrics.json")
    has_metrics = os.path.exists(metrics_path)
    from services.groq_service import GroqService
    groq_ready = GroqService.get_instance().is_configured()

    return jsonify({
        "status": "healthy",
        "service": "Music Genre Classification API",
        "version": "1.0.0",
        "model_loaded": service.is_ready(),
        "device": str(service.device),
        "groq_ai_configured": groq_ready,
        "metrics_available": has_metrics,
        "supported_genres": [g.capitalize() for g in GENRES]
    })


EXTENDED_GENRE_DETAILS = [
    {"id": "rap", "name": "Rap / Trap", "category": "Extended AudioSet & Catalog Taxonomy", "description": "Rhythmic rhymed vocal delivery anchored by heavy 808 sub-bass and crisp hi-hat programming.", "color": "#a855f7", "instruments": ["808 Sub", "Drum Machine", "Sampler", "Vocals"]},
    {"id": "electronic", "name": "Electronic", "category": "Extended AudioSet & Catalog Taxonomy", "description": "Synthesizer-driven composition spanning ambient electronics, synthwave, and modular production.", "color": "#06b6d4", "instruments": ["Analog Synth", "Modular", "Drum Machine", "Sub Bass"]},
    {"id": "edm", "name": "EDM / House", "category": "Extended AudioSet & Catalog Taxonomy", "description": "High-energy dance music featuring four-on-the-floor kick patterns, risers, and drop structures.", "color": "#22d3ee", "instruments": ["Synthesizer", "Electronic Drums", "Sub Bass", "FX Sweeps"]},
    {"id": "folk", "name": "Folk / Acoustic", "category": "Extended AudioSet & Catalog Taxonomy", "description": "Traditional storytelling grounded in acoustic stringed instruments and natural vocal timbre.", "color": "#f59e0b", "instruments": ["Acoustic Guitar", "Fiddle", "Mandolin", "Harmonica"]},
    {"id": "rnb", "name": "R&B", "category": "Extended AudioSet & Catalog Taxonomy", "description": "Rhythm and Blues combining lush chords, syncopated grooves, and emotive melismatic vocals.", "color": "#ec4899", "instruments": ["Electric Piano", "Bass Guitar", "Drums", "Vocals"]},
    {"id": "soul", "name": "Soul", "category": "Extended AudioSet & Catalog Taxonomy", "description": "Expressive gospel-rooted vocal phrasing backed by horn sections, warm organ, and tight groove.", "color": "#f97316", "instruments": ["Hammond Organ", "Brass", "Bass", "Vocals"]},
    {"id": "indian_classical", "name": "Indian Classical", "category": "World & Regional Taxonomy", "description": "Raga- and tala-based improvisation preserving microtonal gamakas, tanpura drone, and intricate percussive cycles.", "color": "#eab308", "instruments": ["Sitar", "Sarod", "Tabla", "Tanpura", "Flute"]},
    {"id": "carnatic", "name": "Carnatic", "category": "World & Regional Taxonomy", "description": "South Indian classical tradition centered around kriti compositions, mridangam rhythms, and ornate gamakas.", "color": "#84cc16", "instruments": ["Veena", "Violin", "Mridangam", "Flute", "Vocals"]},
    {"id": "hindustani", "name": "Hindustani", "category": "World & Regional Taxonomy", "description": "North Indian classical music featuring slow alap explorations building into fast drut taan passages.", "color": "#14b8a6", "instruments": ["Sitar", "Tabla", "Bansuri", "Sarangi", "Harmonium"]},
    {"id": "bollywood", "name": "Bollywood / Filmi", "category": "World & Regional Taxonomy", "description": "Indian cinema soundtrack fusion blending regional classical motifs with orchestral strings and modern pop rhythms.", "color": "#f43f5e", "instruments": ["Strings", "Tabla", "Dhol", "Synthesizer", "Vocals"]},
    {"id": "other", "name": "Other / Spoken & Ambient", "category": "Non-Musical & Custom Audio", "description": "Spoken word, podcasts, acoustic soundscapes, field recordings, or uncategorized experimental audio.", "color": "#94a3b8", "instruments": ["Voice / Natural Soundscape"]}
]


@app.route('/api/genres', methods=['GET'])
def get_genres():
    q = request.args.get("q", "").strip()
    macro = request.args.get("macro", "").strip()
    region = request.args.get("region", "").strip()
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 48, type=int)

    tax = GenreTaxonomy14K.get_instance()
    tax_res = tax.search_genres(query=q, macro=macro, region=region, page=page, per_page=per_page)

    return jsonify({
        "success": True,
        "count": len(GENRE_DETAILS),
        "genres": GENRE_DETAILS,
        "extended_genres": EXTENDED_GENRE_DETAILS,
        "total_taxonomy_count": tax_res["total_taxonomy_count"],
        "matched_count": tax_res["matched_count"],
        "page": tax_res["page"],
        "per_page": tax_res["per_page"],
        "total_pages": tax_res["total_pages"],
        "catalog_genres": tax_res["genres"],
        "macro_counts": tax_res["macro_counts"]
    })


def _build_predict_payload(intel_res, entry_id, original_name, file_url):
    """Formats MusicIntelligenceOrchestrator output into the unified REST + Dashboard JSON shape."""
    notes_list = intel_res.get("notes_list", [])
    note_preview = intel_res.get("note_sequence_preview") or [n.get("note", "") for n in notes_list[:20] if n.get("note")]
    is_comm = bool(intel_res.get("is_commercial", True))

    rec_track = {
        "id": intel_res.get("id", ""),
        "title": intel_res.get("song_title", original_name),
        "artist": intel_res.get("artist", "Featured Artist"),
        "primary_artist": intel_res.get("primary_artist", intel_res.get("artist", "")),
        "featured_artists": intel_res.get("featured_artists", ""),
        "album": intel_res.get("album", "Studio Master"),
        "film_movie": intel_res.get("film_movie", ""),
        "composer": intel_res.get("composer", ""),
        "lyricist": intel_res.get("lyricist", ""),
        "starring": intel_res.get("starring", ""),
        "producer_label": intel_res.get("producer_label", ""),
        "language": intel_res.get("language", ""),
        "version_type": intel_res.get("version_type", "Original Recording"),
        "audio_type": intel_res.get("audio_type", "Musical Recording"),
        "release_date": intel_res.get("release_date", "Digital Master"),
        "artwork_url": intel_res.get("artwork_url", ""),
        "thumbnail": intel_res.get("artwork_url", ""),
        "artwork_source": intel_res.get("artwork_source", "Acoustic Cover"),
        "subgenre": intel_res.get("subgenre", ""),
        "youtube_url": intel_res.get("youtube_url", ""),
        "duration": intel_res.get("duration", 0.0),
        "sample_rate": intel_res.get("sample_rate", 22050),
        "matched_catalog": is_comm,
        "match_type": "Deep Acoustic & Live Catalog Match" if is_comm else intel_res.get("audio_type", "Custom Audio"),
        "provider_comparison": intel_res.get("provider_comparison", []),
        "provider_agreement": intel_res.get("provider_agreement", ""),
        "key": intel_res.get("key_signature", "Unknown"),
        "scale": intel_res.get("scale", "Unknown"),
        "tempo": f"{intel_res.get('bpm', 120.0):.1f} BPM",
        "fingerprint": intel_res.get("fingerprint", "AFP-CUSTOM"),
        "engine_used": intel_res.get("engine_used", "AI Music Intelligence Engine"),
        "description": intel_res.get("song_description", ""),
        "notes_motif_analysis": intel_res.get("notes_motif_analysis", ""),
        "detected_notes": note_preview
    }

    freq_bands = intel_res.get("frequency_bands", {})
    inst_list = intel_res.get("detected_instruments", [])
    inst_analysis = {
        "detected_instruments": inst_list,
        "section_intervals": intel_res.get("instrument_sections", []),
        "orchestration_type": intel_res.get("orchestration_type") or ("Orchestral / Instrumental Ensemble" if inst_list else "Acoustic Audio"),
        "uncertainty_notice": intel_res.get("uncertainty_message"),
        "uncertainty_message": intel_res.get("uncertainty_message"),
        "frequency_bands": freq_bands,
        "frequency_energy_distribution": freq_bands
    }

    return sanitize_for_json({
        "success": True,
        "id": entry_id,
        "analysis_id": intel_res["id"],
        "filename": original_name,
        "file_url": file_url,
        "segment_label": intel_res.get("segment_label", "Full Track (100%)"),
        "predicted_genre": intel_res["genre"],
        "confidence": intel_res["genre_confidence"],
        "base_gtzan_genre": intel_res.get("base_gtzan_genre", intel_res["genre"]),
        "base_gtzan_confidence": intel_res.get("base_gtzan_confidence", intel_res["genre_confidence"]),
        "probabilities": intel_res["probabilities"],
        "secondary_genres": intel_res.get("secondary_genres", []),
        "taxonomy_14k": intel_res.get("taxonomy_14k", {}),
        "genre_explanation": intel_res.get("genre_explanation", ""),
        "spectrogram_url": intel_res["spectrogram_url"],
        "audio_metadata": {
            "duration": intel_res.get("duration", 0.0),
            "sample_rate": intel_res.get("sample_rate", 22050),
            "bpm": intel_res.get("bpm", 120.0),
            "beat_count": intel_res.get("beat_count", 0),
            "beat_times": intel_res.get("beat_times", []),
            "rhythm_stability_pct": intel_res.get("rhythm_stability_pct", 65.0),
            "meter_estimate": intel_res.get("meter_estimate", "4/4 Standard Time"),
            "rms_energy": intel_res.get("rms_energy", 0.14),
            "key": intel_res.get("key_signature", "Unknown"),
            "scale": intel_res.get("scale", "Unknown"),
            "acoustic_dna": intel_res.get("acoustic_dna", {})
        },
        "acoustic_dna": intel_res.get("acoustic_dna", {}),
        "audio_lab": intel_res.get("audio_lab", {}),
        "structure_and_mood": intel_res.get("structure_and_mood", {}),
        "num_slices_evaluated": intel_res.get("num_slices_evaluated") or len(intel_res.get("timeline", [])) or 1,
        "coverage_percent": 100.0,
        "timeline": intel_res.get("timeline", []),
        "recognized_track": rec_track,
        "instruments_analysis": inst_analysis,
        "platform_matches": intel_res.get("platform_matches", []),
        "music_notes": notes_list,
        "pitch_contour_samples": intel_res.get("pitch_contour_samples", []),
        "polyphonic_pitch_profile": intel_res.get("polyphonic_pitch_profile", []),
        "chords": intel_res.get("chords_timeline", []),
        "reviews_summary": intel_res.get("sentiment_summary", {}),
        "reviews_list": intel_res.get("all_reviews", []),
        "platform_counts": intel_res.get("platform_counts", {}),
        "ai_insights": intel_res.get("ai_insights", {}),
        "processing_time_ms": intel_res.get("processing_time_ms", 0.0),
        "disclaimer": intel_res.get("disclaimer", "")
    })


def _parse_segment_bounds(source_dict):
    try:
        raw_start = source_dict.get("start_sec")
        raw_end = source_dict.get("end_sec")
        s_start = float(raw_start) if raw_start not in (None, "", "null") else None
        s_end = float(raw_end) if raw_end not in (None, "", "null") else None
        if s_start is not None and s_start <= 0 and s_end is None:
            s_start = None
        return s_start, s_end
    except (TypeError, ValueError):
        return None, None


@app.route('/api/predict/progress/<job_id>', methods=['GET'])
def get_predict_progress(job_id):
    with _PREDICT_PROGRESS_LOCK:
        rec = _PREDICT_PROGRESS.get(job_id)
        if not rec:
            return jsonify({"success": True, "status": "pending", "current_stage": "preparing", "stage_label": "Preparing audio", "completed_stages": []})
        return jsonify({"success": True, **rec})


@app.route('/api/predict', methods=['POST'])
def predict():
    if 'audio' not in request.files:
        return jsonify({"success": False, "error": "No audio file provided in request."}), 400

    file = request.files['audio']
    if file.filename == '':
        return jsonify({"success": False, "error": "No file selected."}), 400

    if not allowed_file(file.filename):
        return jsonify({
            "success": False,
            "error": f"Invalid audio format. Supported formats: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
        }), 400

    job_id = (request.form.get("job_id") or "").strip()[:48]
    _update_predict_job(job_id, "preparing", "Preparing audio", "Uploading and validating audio stream")

    original_name = file.filename
    clean_name = secure_filename(original_name)
    file_id = uuid.uuid4().hex[:12]
    saved_filename = f"{file_id}_{clean_name}"
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], saved_filename)
    file.save(file_path)
    file_url = f"/uploads/{saved_filename}"

    orchestrator = MusicIntelligenceOrchestrator.get_instance()
    seg_start, seg_end = _parse_segment_bounds(request.form)
    try:
        intel_res = orchestrator.analyze_audio(
            audio_path=file_path,
            original_filename=original_name,
            file_url=file_url,
            segment_start=seg_start,
            segment_end=seg_end,
            progress_callback=(lambda sk, sl, dt="": _update_predict_job(job_id, sk, sl, dt, "running")) if job_id else None
        )

        entry_id = add_history(
            filename=original_name,
            file_url=file_url,
            predicted_genre=intel_res["genre"],
            confidence=intel_res["genre_confidence"],
            probabilities=intel_res["probabilities"],
            spectrogram_url=intel_res["spectrogram_url"],
            duration=intel_res.get("duration", 0.0),
            sample_rate=intel_res.get("sample_rate", 22050),
            bpm=intel_res.get("bpm", 120.0)
        )

        payload = _build_predict_payload(intel_res, entry_id, original_name, file_url)
        _update_predict_job(job_id, "done", "Complete", "Analysis finished", status="done")
        return jsonify(payload)

    except Exception as e:
        _update_predict_job(job_id, "error", "Analysis failed", str(e), status="error")
        return jsonify({
            "success": False,
            "error": f"Error processing audio: {str(e)}"
        }), 500


# -------------------------------------------------------------
# ADVANCED AI MUSIC INTELLIGENCE REST ENDPOINTS (Section 9)
# -------------------------------------------------------------

@app.route('/api/analyze-song', methods=['POST'])
def analyze_song_endpoint():
    if 'audio' not in request.files:
        return jsonify({"success": False, "error": "No audio file provided in request."}), 400

    file = request.files['audio']
    if file.filename == '':
        return jsonify({"success": False, "error": "No file selected."}), 400

    if not allowed_file(file.filename):
        return jsonify({
            "success": False,
            "error": f"Invalid audio format. Supported formats: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
        }), 400

    original_name = file.filename
    clean_name = secure_filename(original_name)
    file_id = uuid.uuid4().hex[:12]
    saved_filename = f"{file_id}_{clean_name}"
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], saved_filename)
    file.save(file_path)
    file_url = f"/uploads/{saved_filename}"

    orchestrator = MusicIntelligenceOrchestrator.get_instance()
    seg_start, seg_end = _parse_segment_bounds(request.form)
    try:
        intel_res = orchestrator.analyze_audio(
            audio_path=file_path,
            original_filename=original_name,
            file_url=file_url,
            segment_start=seg_start,
            segment_end=seg_end
        )
        return jsonify(sanitize_for_json({
            "success": True,
            "analysis_id": intel_res["id"],
            "message": "Complete audio analysis finished successfully.",
            "data": intel_res
        }))
    except Exception as e:
        return jsonify({"success": False, "error": f"Analysis failed: {str(e)}"}), 500


@app.route('/api/analysis/<analysis_id>', methods=['GET'])
def get_analysis_endpoint(analysis_id):
    analysis = get_full_analysis(analysis_id)
    if not analysis:
        return jsonify({"success": False, "error": f"Analysis ID '{analysis_id}' not found."}), 404
    return jsonify(sanitize_for_json({
        "success": True,
        "analysis_id": analysis_id,
        "analysis": analysis
    }))


@app.route('/api/platform-matches/<analysis_id>', methods=['GET'])
def get_platform_matches_endpoint(analysis_id):
    matches = get_platform_matches_by_id(analysis_id)
    return jsonify({
        "success": True,
        "analysis_id": analysis_id,
        "matched_count": len(matches),
        "platform_matches": matches
    })


@app.route('/api/reviews/<analysis_id>', methods=['GET'])
def get_reviews_by_analysis_id(analysis_id):
    res = get_reviews_by_id(analysis_id)
    if res and res.get("total_reviews", 0) > 0:
        return jsonify({
            "success": True,
            "analysis_id": analysis_id,
            "total_reviews": res["total_reviews"],
            "platform_counts": res["platform_counts"],
            "reviews_by_platform": res["reviews_by_platform"],
            "all_reviews": res["all_reviews"],
            "summary": res["summary"]
        })
    reviews = get_song_reviews(analysis_id)
    sent_svc = SentimentService.get_instance()
    summary = sent_svc.compute_aggregate_sentiment(reviews, analysis_id)
    return jsonify({
        "success": True,
        "song_query": analysis_id,
        "total_reviews": len(reviews),
        "summary": summary,
        "reviews": reviews
    })


@app.route('/api/instruments/<analysis_id>', methods=['GET'])
def get_instruments_endpoint(analysis_id):
    data = get_instruments_by_id(analysis_id)
    return jsonify({
        "success": True,
        "analysis_id": analysis_id,
        "total_instruments": data["total_instruments"],
        "instruments": data["instruments"]
    })


@app.route('/api/music-notes/<analysis_id>', methods=['GET'])
def get_music_notes_endpoint(analysis_id):
    data = get_music_notes_by_id(analysis_id)
    return jsonify({
        "success": True,
        "analysis_id": analysis_id,
        "key_signature": data["key_signature"],
        "scale": data["scale"],
        "bpm": data["bpm"],
        "total_notes": data["total_notes"],
        "notes": data["notes"],
        "chord_progression": data["chord_progression"]
    })


@app.route('/api/history', methods=['GET'])
def history():
    limit = request.args.get('limit', 50, type=int)
    records = get_all_history(limit=limit)
    return jsonify({
        "success": True,
        "count": len(records),
        "history": records
    })


@app.route('/api/history/<int:entry_id>/reanalyze', methods=['POST'])
def reanalyze_history_item(entry_id):
    records = get_all_history(limit=500)
    target = next((r for r in records if r["id"] == entry_id), None)
    if not target:
        return jsonify({"success": False, "error": "History entry not found."}), 404

    filename = os.path.basename(target["file_url"])
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    if not os.path.exists(file_path):
        return jsonify({"success": False, "error": "Source audio file no longer exists on server."}), 404

    req_body = request.get_json(silent=True) or {}
    seg_start, seg_end = _parse_segment_bounds(req_body if req_body else request.args)
    force_flag = bool(req_body.get("force", False))

    orchestrator = MusicIntelligenceOrchestrator.get_instance()
    try:
        intel_res = orchestrator.analyze_audio(
            audio_path=file_path,
            original_filename=target["filename"],
            file_url=target["file_url"],
            force_reanalyze=force_flag,
            segment_start=seg_start,
            segment_end=seg_end
        )
        update_history(
            entry_id=entry_id,
            predicted_genre=intel_res["genre"],
            confidence=intel_res["genre_confidence"],
            probabilities=intel_res["probabilities"],
            spectrogram_url=intel_res["spectrogram_url"]
        )
        return jsonify(_build_predict_payload(intel_res, entry_id, target["filename"], target["file_url"]))
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


def _resolve_analysis_by_any_id(item_id):
    item_str = str(item_id).strip()
    if item_str.isdigit():
        records = get_all_history(limit=500)
        target = next((r for r in records if int(r["id"]) == int(item_str)), None)
        if not target:
            return None
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], os.path.basename(target["file_url"]))
        if os.path.exists(file_path):
            return MusicIntelligenceOrchestrator.get_instance().analyze_audio(
                audio_path=file_path,
                original_filename=target["filename"],
                file_url=target["file_url"]
            )
        return None
    return get_full_analysis(item_str)


@app.route('/api/export/<analysis_id>', methods=['GET'])
def export_analysis_report(analysis_id):
    import json
    from flask import Response
    analysis = _resolve_analysis_by_any_id(analysis_id)
    if not analysis:
        return jsonify({"success": False, "error": f"Analysis '{analysis_id}' not found."}), 404

    fmt = (request.args.get("format") or "json").lower().strip()
    safe_name = secure_filename(analysis.get("song_title") or analysis.get("filename") or "report") or "report"
    if fmt in ("md", "markdown", "txt"):
        mood = (analysis.get("structure_and_mood") or {}).get("primary_mood", "Balanced")
        attrs = (analysis.get("structure_and_mood") or {}).get("attributes", {})
        inst_lines = "\n".join(
            f"- {i.get('name')}: {i.get('presence_pct') or i.get('confidence')}% ({i.get('frequency_range') or i.get('frequency_band')})"
            for i in (analysis.get("detected_instruments") or [])
        ) or "- None detected"
        sec_lines = "\n".join(
            f"- {s.get('timestamp')}: {s.get('label')} (Energy {s.get('energy_pct')}%)"
            for s in ((analysis.get("structure_and_mood") or {}).get("sections") or [])
        ) or "- Full Track"
        md_body = f"""# AI Music Intelligence Analysis Report
- **Track**: {analysis.get('song_title', analysis.get('filename'))}
- **Artist**: {analysis.get('artist', 'Unknown')}
- **Album / Film**: {analysis.get('album', 'N/A')}{' / ' + analysis.get('film_movie') if analysis.get('film_movie') else ''}
- **Overall Genre**: {analysis.get('genre')} ({analysis.get('genre_confidence')}%)
- **Genre Explanation**: {analysis.get('genre_explanation', '')}
- **Key & Tempo**: {analysis.get('key_signature')} ({analysis.get('scale')}) @ {analysis.get('bpm')} BPM
- **Duration & Segment**: {analysis.get('duration')}s ({analysis.get('segment_label', 'Full Track')})
- **Primary Estimated Mood**: {mood} (Energy: {attrs.get('energy_pct', '--')}%, Danceability: {attrs.get('danceability_pct', '--')}%, Valence: {attrs.get('valence_pct', '--')}%, Acousticness: {attrs.get('acousticness_pct', '--')}%)

## Detected Instruments
{inst_lines}

## Estimated Song Structure
{sec_lines}

## Analysis Notice
{analysis.get('disclaimer', '')}
"""
        return Response(
            md_body,
            mimetype="text/markdown",
            headers={"Content-Disposition": f"attachment; filename={safe_name}_report.md"}
        )

    return Response(
        json.dumps(sanitize_for_json(analysis), indent=2),
        mimetype="application/json",
        headers={"Content-Disposition": f"attachment; filename={safe_name}_analysis.json"}
    )


@app.route('/api/compare', methods=['GET'])
def compare_tracks_endpoint():
    id1 = request.args.get("id1", "").strip()
    id2 = request.args.get("id2", "").strip()
    if not id1 or not id2:
        return jsonify({"success": False, "error": "Both id1 and id2 are required."}), 400
    a1 = _resolve_analysis_by_any_id(id1)
    a2 = _resolve_analysis_by_any_id(id2)
    if not a1 or not a2:
        return jsonify({"success": False, "error": "One or both selected analyses could not be found."}), 404

    def _summarize(a):
        sm = a.get("structure_and_mood") or {}
        return {
            "id": a.get("id"),
            "title": a.get("song_title") or a.get("filename"),
            "artist": a.get("artist", ""),
            "genre": a.get("genre"),
            "confidence": a.get("genre_confidence"),
            "probabilities": a.get("probabilities", {}),
            "bpm": a.get("bpm"),
            "duration": a.get("duration"),
            "key_signature": a.get("key_signature"),
            "mood": sm.get("primary_mood", "Balanced"),
            "attributes": sm.get("attributes", {}),
            "top_instruments": [i.get("name") for i in (a.get("detected_instruments") or [])[:5]],
            "top_chords": list(dict.fromkeys([c.get("chord") for c in (a.get("chords_timeline") or []) if c.get("chord") and "Rest" not in c.get("chord")]))[:6]
        }

    return jsonify(sanitize_for_json({"success": True, "track_a": _summarize(a1), "track_b": _summarize(a2)}))


@app.route('/api/reviews/<path:song_id_or_title>', methods=['GET'])
def get_reviews_endpoint(song_id_or_title):
    reviews = get_song_reviews(song_id_or_title)
    sent_svc = SentimentService.get_instance()
    summary = sent_svc.compute_aggregate_sentiment(reviews, song_id_or_title)
    return jsonify({
        "success": True,
        "song_query": song_id_or_title,
        "summary": summary,
        "reviews": reviews
    })


@app.route('/api/reviews', methods=['POST'])
def add_review_endpoint():
    data = request.get_json(force=True, silent=True)
    if not data:
        return jsonify({"success": False, "error": "Invalid JSON body."}), 400

    analysis_id = (data.get("analysis_id") or "").strip()
    song_id = (data.get("song_id") or analysis_id or "general-track").strip()
    song_title = (data.get("song_title") or "Unknown Track").strip()
    username = (data.get("username") or "Listener").strip() or "Listener"
    rating = int(data.get("rating", 5))
    review_text = (data.get("review_text") or "").strip()

    if not review_text:
        return jsonify({"success": False, "error": "Review text cannot be empty."}), 400

    clamped_rating = max(1, min(5, rating))
    entry_id, sent = add_user_review(
        song_id=song_id,
        song_title=song_title,
        username=username,
        rating=clamped_rating,
        review_text=review_text,
        source="Verified Listener"
    )

    # Combine real live web reviews for this analysis_id with website user reviews
    combined_reviews = []
    if analysis_id:
        intel_rev = get_reviews_by_id(analysis_id)
        if intel_rev and intel_rev.get("all_reviews"):
            combined_reviews.extend(intel_rev["all_reviews"])
    user_reviews = get_song_reviews(song_id, song_title=song_title)
    seen = {r.get("review_text", "").strip().lower() for r in combined_reviews}
    for ur in user_reviews:
        if ur.get("review_text", "").strip().lower() not in seen:
            combined_reviews.insert(0, ur)
            seen.add(ur.get("review_text", "").strip().lower())

    from modules.sentiment_analysis import SentimentAnalysisModule
    summary = SentimentAnalysisModule.get_instance().compute_aggregate_sentiment(combined_reviews, song_title)

    return jsonify({
        "success": True,
        "id": entry_id,
        "sentiment": sent,
        "summary": summary,
        "reviews": combined_reviews,
        "message": f"Review recorded successfully! AI classified your review as {sent['label'].upper()} ({sent['score']:+.2f})."
    })


@app.route('/api/history/<int:entry_id>', methods=['DELETE'])
def delete_history_item(entry_id):
    success = delete_history(entry_id)
    if success:
        return jsonify({"success": True, "message": f"History entry {entry_id} deleted."})
    else:
        return jsonify({"success": False, "error": "History entry not found."}), 404


@app.route('/api/model-metrics', methods=['GET'])
def model_metrics():
    metrics_path = os.path.join(PROJECT_ROOT, "evaluation", "generated_metrics", "metrics.json")
    if not os.path.exists(metrics_path):
        return jsonify({
            "success": False,
            "error": "Model evaluation metrics not yet generated. Please run model evaluation first."
        }), 404

    import json
    with open(metrics_path, "r") as f:
        metrics_data = json.load(f)

    history_path = os.path.join(PROJECT_ROOT, "evaluation", "generated_metrics", "training_history.json")
    if os.path.exists(history_path):
        try:
            with open(history_path, "r") as hf:
                metrics_data["training_history"] = json.load(hf)
        except Exception:
            metrics_data["training_history"] = {}

    metrics_data["model_comparison"] = [
        {"name": "MusicGenreCNN (4-Stage 2D CNN)", "metric_type": "Best Val Slice Acc", "score_pct": round(metrics_data.get("best_validation_accuracy", 0.0) * 100.0, 2)},
        {"name": "LightGBM DCT-MFCC (818 Features)", "metric_type": "Val Slice Acc", "score_pct": 79.40},
        {"name": "Hybrid Ensemble (0.65 CNN + 0.35 LightGBM)", "metric_type": "Held-Out Test Slice Acc", "score_pct": round(metrics_data.get("test_accuracy", 0.0) * 100.0, 2)},
        {"name": "Hybrid Ensemble (Full-Song Voted)", "metric_type": "Held-Out Track Test Acc", "score_pct": round(metrics_data.get("track_test_accuracy", 0.0) * 100.0, 2)}
    ]

    # Include paths to generated visual assets
    metrics_data["confusion_matrix_url"] = "/static/generated/metrics/confusion_matrix.png"
    metrics_data["training_curves_url"] = "/static/generated/metrics/training_curves.png"

    return jsonify({
        "success": True,
        "metrics": metrics_data
    })


# Static uploads serving
@app.route('/uploads/<path:filename>')
def serve_upload(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)


# Authorized GTZAN reference dataset audio streaming
@app.route('/dataset-audio/<path:filename>')
def serve_dataset_audio(filename):
    ds_dir = os.path.join(PROJECT_ROOT, "dataset", "GTZAN", "genres_original")
    return send_from_directory(ds_dir, filename)


# Static metrics images serving
@app.route('/static/generated/metrics/<path:filename>')
def serve_metric_image(filename):
    metrics_dir = os.path.join(PROJECT_ROOT, "evaluation", "generated_metrics")
    return send_from_directory(metrics_dir, filename)


# Project Reference Guide PDF / Word Download
@app.route('/api/download-guide/<fmt>', methods=['GET'])
def download_project_guide(fmt):
    clean_fmt = (fmt or "").lower().strip()
    guide_map = {
        "pdf": ("AI_Music_Intelligence_Project_Guide.pdf", "application/pdf"),
        "docx": (
            "AI_Music_Intelligence_Project_Guide.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ),
    }
    entry = guide_map.get(clean_fmt)
    if not entry:
        return jsonify({"success": False, "error": "Unsupported format. Use 'pdf' or 'docx'."}), 404
    filename, mimetype = entry
    full_path = os.path.join(PROJECT_ROOT, filename)
    if not os.path.isfile(full_path):
        return jsonify({"success": False, "error": f"Guide file '{filename}' is not available."}), 404
    return send_from_directory(
        PROJECT_ROOT,
        filename,
        mimetype=mimetype,
        as_attachment=True,
        download_name=filename
    )


# -------------------------------------------------------------
# LOUDLY-ONLY EMOTION AI & DIRECT MP3 STREAMING ROUTES
# -------------------------------------------------------------
@app.route('/api/emotion-chat', methods=['POST'])
def emotion_chat_recommend():
    payload = request.get_json(silent=True) or {}
    user_msg = str(payload.get("message") or "").strip()
    if not user_msg:
        return jsonify({"success": False, "error": "Please tell the AI how you feel or what vibe you want."}), 400
    lang = str(payload.get("language") or "").strip()
    current_song = payload.get("current_song") if isinstance(payload.get("current_song"), dict) else None
    try:
        limit = max(4, min(48, int(payload.get("limit", 16))))
    except Exception:
        limit = 16
    engine = EmotionRecommenderEngine.get_instance()
    return jsonify(engine.chat_recommend(user_msg, explicit_lang=lang, current_song_context=current_song, limit=limit))


@app.route('/api/songs/search', methods=['GET'])
def global_song_search():
    q = (request.args.get("q") or "").strip()
    emotion = (request.args.get("emotion") or "").strip()
    lang = (request.args.get("language") or "").strip()
    auto_gen = (request.args.get("auto_generate") or "").strip().lower() in ("1", "true", "yes")
    try:
        limit = max(4, min(120, int(request.args.get("limit", 48))))
    except Exception:
        limit = 48
    try:
        page = max(1, int(request.args.get("page", 1)))
    except Exception:
        page = 1
    engine = EmotionRecommenderEngine.get_instance()
    return jsonify(engine.search_songs(query=q, emotion_key=emotion, language=lang, limit=limit, auto_generate=auto_gen, page=page))


@app.route('/api/youtube-music/search', methods=['GET'])
def youtube_music_search_route():
    from integrations.web_intel import search_youtube_music
    q = (request.args.get("q") or "trending top songs").strip()
    lang = (request.args.get("language") or "").strip()
    try:
        limit = max(4, min(30, int(request.args.get("limit", 16))))
    except Exception:
        limit = 16
    results = search_youtube_music(q, limit=limit, language=lang)
    try:
        if results:
            EmotionRecommenderEngine.get_instance()._cache_federated_items(results, emotion_key="chill_drive")
    except Exception:
        pass
    return jsonify({"success": True, "query": q, "count": len(results), "results": results})


@app.route('/api/songs/full-stream', methods=['GET'])
def resolve_full_song_stream():
    from integrations.web_intel import resolve_full_song_youtube
    title = (request.args.get("title") or "").strip()
    artist = (request.args.get("artist") or "").strip()
    lang = (request.args.get("language") or "").strip()
    if not title:
        return jsonify({"success": False, "error": "Song title is required"}), 400
    cands = resolve_full_song_youtube(title=title, artist=artist, language=lang)
    return jsonify({"success": True, "mode": "youtube", "candidates": cands})


@app.route('/api/loudly/status', methods=['GET'])
def loudly_status():
    from integrations.loudly_client import get_loudly_api_key
    key, source = get_loudly_api_key()
    return jsonify({"success": True, "configured": bool(key), "source": source})


@app.route('/api/loudly/configure', methods=['POST'])
def loudly_configure():
    from integrations.loudly_client import save_loudly_api_key, verify_loudly_key, search_loudly_catalog
    payload = request.get_json(silent=True) or {}
    api_key = str(payload.get("api_key") or "").strip()
    if not api_key:
        return jsonify({"success": False, "error": "Please enter a valid Loudly API key."}), 400
    check = verify_loudly_key(api_key=api_key)
    if not check.get("success"):
        return jsonify(check), 400
    save_loudly_api_key(api_key)
    cached_count = 0
    try:
        hits = search_loudly_catalog("", limit=30)
        if hits:
            EmotionRecommenderEngine.get_instance()._cache_federated_items(hits, emotion_key="chill_drive")
            cached_count = len(hits)
    except Exception:
        pass
    return jsonify({
        "success": True,
        "configured": True,
        "genres_count": check.get("genres_count", 0),
        "catalog_loaded": cached_count,
        "genres": check.get("genres", [])[:20],
    })


@app.route('/api/loudly/generate', methods=['POST'])
def loudly_generate():
    from integrations.loudly_client import generate_loudly_track
    payload = request.get_json(silent=True) or {}
    prompt = str(payload.get("prompt") or "").strip()
    emotion_key = str(payload.get("emotion") or "chill_drive").strip()
    genre = str(payload.get("genre") or "").strip()
    language = str(payload.get("language") or "").strip()
    try:
        duration = max(30, min(180, int(payload.get("duration", 120))))
    except Exception:
        duration = 120
    if not prompt:
        return jsonify({"success": False, "error": "Please describe the mood or song prompt to generate."}), 400

    res = generate_loudly_track(prompt=prompt, duration=duration, genre=genre, mood=emotion_key, language=language)
    if not res.get("success"):
        return jsonify(res), 400

    track = res["track"]
    try:
        engine = EmotionRecommenderEngine.get_instance()
        engine._cache_federated_items([track], emotion_key=emotion_key)
    except Exception:
        pass
    return jsonify({"success": True, "track": track})


# -------------------------------------------------------------
# EMOTUNE VOICE EMOTION, CONTEXT & YOUTUBE PERSONALIZATION API
# -------------------------------------------------------------
VOICE_ALLOWED_EXT = {"wav", "webm", "ogg", "mp3", "m4a", "flac"}
MAX_VOICE_BYTES = 15 * 1024 * 1024


@app.route('/api/emotune/status', methods=['GET'])
def emotune_status():
    from services.emotune_voice_service import EmotuneVoiceService
    from modules.emotune_engine import EmotuneRecommendationEngine
    vs = EmotuneVoiceService.get_instance()
    eng = EmotuneRecommendationEngine.get_instance()
    aff = eng.get_feedback_affinity()
    return jsonify({
        "success": True,
        "voice": vs.get_capabilities(),
        "youtube": eng.get_youtube_status(),
        "saved_feedback_events": aff["total_events"],
        "playlists": eng.list_playlists(),
    })


@app.route('/api/emotune/analyze-voice', methods=['POST'])
def emotune_analyze_voice():
    from services.emotune_voice_service import EmotuneVoiceService
    if "audio" not in request.files:
        return jsonify({"success": False, "error": "No voice recording uploaded."}), 400
    f = request.files["audio"]
    fname = secure_filename(f.filename or "recording.wav")
    ext = os.path.splitext(fname)[1].lstrip(".").lower() or "wav"
    if ext not in VOICE_ALLOWED_EXT:
        return jsonify({"success": False, "error": f"Unsupported voice format '.{ext}'."}), 400

    raw_bytes = f.read(MAX_VOICE_BYTES + 1)
    if len(raw_bytes) > MAX_VOICE_BYTES:
        return jsonify({"success": False, "error": "Voice recording exceeds 15 MB limit."}), 413
    if len(raw_bytes) < 256:
        return jsonify({"success": False, "error": "Voice recording is too short or silent. Speak clearly for at least 2 seconds."}), 400

    override_lang = str(request.form.get("language") or "").strip()
    try:
        vs = EmotuneVoiceService.get_instance()
        analysis = vs.analyze_voice(raw_bytes, filename=fname, override_language=override_lang)
        return jsonify(analysis)
    except Exception as e:
        return jsonify({"success": False, "error": f"Voice analysis failed cleanly: {e}"}), 400


@app.route('/api/emotune/analyze-text', methods=['POST'])
def emotune_analyze_text():
    from services.emotune_voice_service import EmotuneVoiceService
    payload = request.get_json(silent=True) or {}
    text = str(payload.get("transcript") or payload.get("text") or "").strip()
    if not text:
        return jsonify({"success": False, "error": "Please speak or enter how you are feeling."}), 400
    vocal_emo = str(payload.get("vocal_emotion") or "Neutral").strip()
    lang = str(payload.get("language") or "English").strip()
    vs = EmotuneVoiceService.get_instance()
    ctx = vs.analyze_text_context(text, vocal_emotion=vocal_emo, detected_language=lang)
    return jsonify({
        "success": True,
        "transcript": text,
        "vocal_emotion": vocal_emo,
        "detected_language": ctx["preferred_language_hint"],
        "textual_sentiment": ctx["textual_sentiment"],
        "identified_context": ctx["identified_context"],
        "emotional_direction": ctx["emotional_direction"],
        "context_summary": ctx["context_summary"],
        "nlp_backend": ctx["nlp_backend"],
        "wellness_disclaimer": ctx["wellness_disclaimer"],
        "suggested_preferences": {
            "preferred_language": ctx["preferred_language_hint"],
            "emotional_state": ctx["suggested_emotional_state"],
            "experience": ctx["identified_context"],
            "desired_outcome": ctx["recommended_goal"],
        },
    })


@app.route('/api/emotune/recommend', methods=['POST'])
def emotune_recommend():
    from modules.emotune_engine import EmotuneRecommendationEngine
    payload = request.get_json(silent=True) or {}
    preferences = payload.get("preferences") if isinstance(payload.get("preferences"), dict) else payload
    voice_data = payload.get("voice_analysis") if isinstance(payload.get("voice_analysis"), dict) else None
    exclude_vid = str(payload.get("exclude_video_id") or "").strip()
    try:
        limit = max(4, min(24, int(payload.get("limit", 12))))
    except Exception:
        limit = 12
    eng = EmotuneRecommendationEngine.get_instance()
    return jsonify(eng.recommend_songs(preferences=preferences, voice_data=voice_data, limit=limit, exclude_video_id=exclude_vid))


@app.route('/api/emotune/feedback', methods=['POST'])
def emotune_feedback():
    from modules.emotune_engine import EmotuneRecommendationEngine
    payload = request.get_json(silent=True) or {}
    eng = EmotuneRecommendationEngine.get_instance()
    return jsonify(eng.record_feedback(payload))


@app.route('/api/emotune/privacy/clear', methods=['POST'])
def emotune_privacy_clear():
    from modules.emotune_engine import EmotuneRecommendationEngine
    eng = EmotuneRecommendationEngine.get_instance()
    return jsonify(eng.clear_privacy_data())


@app.route('/api/emotune/unavailable', methods=['POST'])
def emotune_report_unavailable():
    from modules.emotune_engine import EmotuneRecommendationEngine
    from integrations.web_intel import resolve_full_song_youtube
    payload = request.get_json(silent=True) or {}
    vid = str(payload.get("youtube_id") or "").strip()
    title = str(payload.get("title") or "").strip()
    artist = str(payload.get("artist") or "").strip()
    lang = str(payload.get("language") or "").strip()
    reason = str(payload.get("reason") or "embed_error").strip()

    eng = EmotuneRecommendationEngine.get_instance()
    if vid:
        eng.mark_video_unavailable(vid, reason=reason)
    unavail = eng.get_unavailable_video_ids()
    alts = []
    if title:
        try:
            alts = resolve_full_song_youtube(
                title=title,
                artist=artist,
                language=lang,
                timeout=3.5,
                exclude_ids=unavail,
            )
        except Exception:
            alts = []
    return jsonify({"success": True, "marked": vid, "alternatives": alts})


@app.route('/api/emotune/playlists', methods=['GET', 'POST'])
def emotune_playlists():
    from modules.emotune_engine import EmotuneRecommendationEngine
    eng = EmotuneRecommendationEngine.get_instance()
    if request.method == 'POST':
        payload = request.get_json(silent=True) or {}
        try:
            pl = eng.create_playlist(payload.get("name"), payload.get("description", ""))
            return jsonify({"success": True, "playlist": pl, "playlists": eng.list_playlists()})
        except Exception as e:
            return jsonify({"success": False, "error": str(e)}), 400
    return jsonify({"success": True, "playlists": eng.list_playlists()})


@app.route('/api/emotune/playlists/items', methods=['POST', 'DELETE'])
def emotune_playlist_items():
    from modules.emotune_engine import EmotuneRecommendationEngine
    eng = EmotuneRecommendationEngine.get_instance()
    payload = request.get_json(silent=True) or {}
    if request.method == 'POST':
        try:
            pls = eng.add_track_to_playlist(payload.get("playlist_id", 1), payload.get("track") or {})
            return jsonify({"success": True, "playlists": pls})
        except Exception as e:
            return jsonify({"success": False, "error": str(e)}), 400
    try:
        pls = eng.remove_playlist_item(payload.get("playlist_id", 1), payload.get("item_id"))
        return jsonify({"success": True, "playlists": pls})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 400


# -------------------------------------------------------------
# SONICPLAY VOICE-ACTIVATED RECORDING & MUSIC ANALYSIS API
# -------------------------------------------------------------
@app.route('/api/sonicplay/status', methods=['GET'])
def sonicplay_status():
    from services.sonicplay_analyzer import SonicPlayAnalyzerService
    svc = SonicPlayAnalyzerService.get_instance()
    return jsonify({"success": True, "capabilities": svc.get_capabilities()})


@app.route('/api/sonicplay/wake-check', methods=['POST'])
def sonicplay_wake_check():
    from services.sonicplay_analyzer import SonicPlayAnalyzerService
    if "audio" not in request.files:
        return jsonify({"success": False, "error": "No wake check audio supplied."}), 400
    f = request.files["audio"]
    raw_bytes = f.read(4 * 1024 * 1024 + 1)
    if len(raw_bytes) > 4 * 1024 * 1024:
        return jsonify({"success": False, "error": "Wake buffer exceeds 4 MB limit."}), 413
    try:
        svc = SonicPlayAnalyzerService.get_instance()
        return jsonify(svc.verify_wake_word_bytes(raw_bytes, filename=secure_filename(f.filename or "wake.wav")))
    except Exception as e:
        return jsonify({"success": False, "wake_detected": False, "error": str(e)}), 400


@app.route('/api/sonicplay/analyze', methods=['POST'])
def sonicplay_analyze():
    from services.sonicplay_analyzer import SonicPlayAnalyzerService
    if "audio" not in request.files:
        return jsonify({"success": False, "error": "No captured audio file uploaded."}), 400
    f = request.files["audio"]
    fname = secure_filename(f.filename or "sonicplay_capture.wav")
    ext = os.path.splitext(fname)[1].lstrip(".").lower() or "wav"
    if ext not in VOICE_ALLOWED_EXT:
        return jsonify({"success": False, "error": f"Unsupported audio format '.{ext}'."}), 400

    max_bytes = 20 * 1024 * 1024
    raw_bytes = f.read(max_bytes + 1)
    if len(raw_bytes) > max_bytes:
        return jsonify({"success": False, "error": "Audio capture exceeds 20 MB limit."}), 413
    if len(raw_bytes) < 512:
        return jsonify({"success": False, "error": "Captured audio is empty or too short (<0.5s)."}), 400

    trigger_src = str(request.form.get("trigger_source") or "wake_word").strip()
    try:
        svc = SonicPlayAnalyzerService.get_instance()
        result = svc.analyze_audio_bytes(raw_bytes, filename=fname, trigger_source=trigger_src)
        return jsonify(result)
    except ValueError as ve:
        return jsonify({"success": False, "error": str(ve)}), 400
    except Exception as e:
        return jsonify({"success": False, "error": f"SonicPlay audio analysis failed: {e}"}), 500


# -------------------------------------------------------------
# REAL-TIME FACIAL EMOTION RECOGNITION, FAVORITES & SETTINGS API
# -------------------------------------------------------------
@app.route('/api/facial/status', methods=['GET'])
def facial_emotion_status():
    from services.facial_emotion_service import FacialEmotionService
    svc = FacialEmotionService.get_instance()
    return jsonify({"success": True, "capabilities": svc.get_capabilities()})


@app.route('/api/facial/analyze', methods=['POST'])
def facial_emotion_analyze():
    from services.facial_emotion_service import FacialEmotionService
    svc = FacialEmotionService.get_instance()
    img_bytes = None
    img_b64 = None
    if "frame" in request.files:
        f = request.files["frame"]
        img_bytes = f.read(6 * 1024 * 1024 + 1)
        if len(img_bytes) > 6 * 1024 * 1024:
            return jsonify({"success": False, "error": "Camera frame exceeds 6 MB limit."}), 413
    else:
        payload = request.get_json(silent=True) or {}
        img_b64 = payload.get("image") or payload.get("frame")
    if not img_bytes and not img_b64:
        return jsonify({"success": False, "error": "No camera frame supplied."}), 400
    try:
        return jsonify(svc.analyze_frame(image_bytes=img_bytes, image_b64=img_b64))
    except ValueError as ve:
        return jsonify({"success": False, "error": str(ve)}), 400
    except Exception as e:
        return jsonify({"success": False, "error": f"Facial emotion analysis failed: {e}"}), 500


@app.route('/api/facial/recommend', methods=['POST'])
def facial_emotion_recommend():
    from modules.emotune_engine import EmotuneRecommendationEngine
    payload = request.get_json(silent=True) or {}
    eng = EmotuneRecommendationEngine.get_instance()
    return jsonify(eng.recommend_for_facial_emotion(payload))


@app.route('/api/facial/sessions', methods=['GET', 'POST'])
def facial_emotion_sessions():
    from modules.emotune_engine import EmotuneRecommendationEngine
    eng = EmotuneRecommendationEngine.get_instance()
    if request.method == 'POST':
        payload = request.get_json(silent=True) or {}
        return jsonify(eng.save_emotion_session(payload))
    return jsonify({"success": True, "sessions": eng.get_emotion_sessions(limit=25)})


@app.route('/api/favorites', methods=['GET', 'POST', 'DELETE'])
def favorites_route():
    from modules.emotune_engine import EmotuneRecommendationEngine
    eng = EmotuneRecommendationEngine.get_instance()
    if request.method == 'POST':
        payload = request.get_json(silent=True) or {}
        try:
            favs = eng.add_favorite(payload.get("track") or payload)
            return jsonify({"success": True, "favorites": favs})
        except Exception as e:
            return jsonify({"success": False, "error": str(e)}), 400
    if request.method == 'DELETE':
        payload = request.get_json(silent=True) or {}
        favs = eng.remove_favorite(
            track_key=payload.get("track_key", ""),
            youtube_id=payload.get("youtube_id", "") or request.args.get("youtube_id", ""),
            fav_id=payload.get("id"),
        )
        return jsonify({"success": True, "favorites": favs})
    return jsonify({"success": True, "favorites": eng.list_favorites()})


@app.route('/api/listening-history', methods=['GET', 'POST'])
def listening_history_route():
    from modules.emotune_engine import EmotuneRecommendationEngine
    eng = EmotuneRecommendationEngine.get_instance()
    if request.method == 'POST':
        payload = request.get_json(silent=True) or {}
        hist = eng.record_listening_event(payload.get("track") or payload)
        return jsonify({"success": True, "history": hist})
    return jsonify({"success": True, "history": eng.get_listening_history(limit=40)})


@app.route('/api/preferences', methods=['GET', 'POST'])
def user_preferences_route():
    from modules.emotune_engine import EmotuneRecommendationEngine
    eng = EmotuneRecommendationEngine.get_instance()
    if request.method == 'POST':
        payload = request.get_json(silent=True) or {}
        return jsonify({"success": True, "preferences": eng.update_user_preferences(payload)})
    return jsonify({"success": True, "preferences": eng.get_user_preferences()})


if __name__ == "__main__":
    try:
        GenreTaxonomy14K.get_instance()
        EmotionRecommenderEngine.get_instance()
        PredictionService.get_instance()
        from services.universal_audio_tagger import UniversalAudioTagger
        UniversalAudioTagger.get_instance()
        from modules.emotune_engine import EmotuneRecommendationEngine
        EmotuneRecommendationEngine.get_instance()
        from services.emotune_voice_service import EmotuneVoiceService
        from services.sonicplay_analyzer import SonicPlayAnalyzerService
        from services.facial_emotion_service import FacialEmotionService
        threading.Thread(
            target=lambda: (
                EmotuneVoiceService.get_instance()._ensure_neural_ser_loaded(),
                SonicPlayAnalyzerService.get_instance()._ensure_clap_loaded(),
                FacialEmotionService.get_instance()._ensure_model_loaded(),
            ),
            daemon=True,
        ).start()
    except Exception:
        pass
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "5000"))
    try:
        import socket
        s_ip = socket.gethostbyname(socket.gethostname())
    except Exception:
        s_ip = "127.0.0.1"
    print(f" * Primary URL: http://localhost:{port} (best YouTube embed & webcam compatibility)", flush=True)
    print(f" * Local IP:    http://127.0.0.1:{port}", flush=True)
    print(f" * Network URL: http://{s_ip}:{port} (accessible on your LAN/Wi-Fi)", flush=True)
    app.run(host=host, port=port, debug=False, threaded=True, use_reloader=False)

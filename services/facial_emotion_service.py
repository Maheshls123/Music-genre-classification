"""
Real-Time Facial Emotion Recognition Service (OpenCV Face Detection + FER-2013 ViT/CNN)
----------------------------------------------------------------------------------------
Detects faces cleanly with OpenCV Haar cascades, crops and normalizes RGB face regions,
and classifies all 7 standard FER-2013 expression classes:
  Happy, Sad, Angry, Fearful, Disgusted, Surprised, Neutral

Privacy & Integrity:
- Processes frames strictly in memory; never stores facial images to disk.
- Clearly communicates estimate nature and uncertainty when confidence is low.
"""

import io
import os
import re
import base64
import logging
import threading
import numpy as np
import cv2
import torch
from PIL import Image

logger = logging.getLogger("FacialEmotionService")

FER_MODEL_ID = os.environ.get("FER_MODEL_ID", "trpakov/vit-face-expression").strip()

CANONICAL_EMOTIONS = [
    "Happy",
    "Sad",
    "Angry",
    "Fearful",
    "Disgusted",
    "Surprised",
    "Neutral",
]

RAW_LABEL_MAP = {
    "happy": "Happy",
    "happiness": "Happy",
    "sad": "Sad",
    "sadness": "Sad",
    "angry": "Angry",
    "anger": "Angry",
    "fear": "Fearful",
    "fearful": "Fearful",
    "disgust": "Disgusted",
    "disgusted": "Disgusted",
    "surprise": "Surprised",
    "surprised": "Surprised",
    "neutral": "Neutral",
}


class FacialEmotionService:
    _instance = None
    _singleton_lock = threading.Lock()

    def __init__(self):
        self._load_lock = threading.Lock()
        self._model_loaded = False
        self._processor = None
        self._model = None
        self._model_error = ""

        # Local models directory (MediaPipe BlazeFace + OpenCV Haar Cascades)
        cv_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "models", "cv"))
        haar_dir = getattr(cv2.data, "haarcascades", "")
        self._face_cascade = (
            self._load_cascade(os.path.join(cv_dir, "haarcascade_frontalface_default.xml"))
            or self._load_cascade(os.path.join(haar_dir, "haarcascade_frontalface_default.xml"))
        )
        self._alt_cascade = self._load_cascade(os.path.join(haar_dir, "haarcascade_frontalface_alt2.xml"))

        self._mp_detector = None
        self._mp_lock = threading.Lock()
        mp_model = os.path.join(cv_dir, "blaze_face_short_range.tflite")
        if os.path.exists(mp_model):
            try:
                import mediapipe as mp
                opts = mp.tasks.vision.FaceDetectorOptions(
                    base_options=mp.tasks.BaseOptions(model_asset_path=mp_model),
                    min_detection_confidence=0.45,
                )
                self._mp_detector = mp.tasks.vision.FaceDetector.create_from_options(opts)
                logger.info("Loaded MediaPipe BlazeFace neural face detector cleanly.")
            except Exception as e:
                logger.warning(f"MediaPipe FaceDetector init fallback to OpenCV Haar: {e}")

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            with cls._singleton_lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    @staticmethod
    def _load_cascade(path):
        try:
            if path and os.path.exists(path):
                clf = cv2.CascadeClassifier(path)
                if not clf.empty():
                    return clf
        except Exception:
            pass
        return None

    def _ensure_model_loaded(self):
        if self._model_loaded and self._model is not None:
            return True
        with self._load_lock:
            if self._model_loaded and self._model is not None:
                return True
            try:
                from transformers import AutoImageProcessor, AutoModelForImageClassification

                try:
                    self._processor = AutoImageProcessor.from_pretrained(FER_MODEL_ID, local_files_only=True)
                    self._model = AutoModelForImageClassification.from_pretrained(FER_MODEL_ID, local_files_only=True).eval()
                except Exception:
                    self._processor = AutoImageProcessor.from_pretrained(FER_MODEL_ID)
                    self._model = AutoModelForImageClassification.from_pretrained(FER_MODEL_ID).eval()
                self._model_loaded = True
                self._model_error = ""
                logger.info(f"Loaded FER-2013 deep learning classifier: {FER_MODEL_ID}")
                return True
            except Exception as e:
                self._model_error = str(e)
                logger.warning(f"Could not load FER-2013 model ({FER_MODEL_ID}): {e}")
                return False

    def get_capabilities(self):
        ready = self._ensure_model_loaded()
        det_parts = []
        if self._mp_detector is not None:
            det_parts.append("MediaPipe BlazeFace")
        if self._face_cascade is not None:
            det_parts.append("OpenCV Haar Cascade")
        return {
            "fer_model_ready": ready,
            "fer_model_id": FER_MODEL_ID,
            "fer_error": self._model_error,
            "face_detector": " + ".join(det_parts) if det_parts else "Unavailable",
            "supported_emotions": CANONICAL_EMOTIONS,
            "frame_retention": "zero_disk_storage_in_memory_only",
            "privacy_notice": (
                "Webcam frames are analyzed strictly in memory and discarded immediately. "
                "Facial expression predictions are visual estimates, not definitive measurements of your actual feelings."
            ),
        }

    @staticmethod
    def _decode_image(image_bytes=None, image_b64=None):
        raw = image_bytes
        if not raw and image_b64:
            cleaned = re.sub(r"^data:image/[a-zA-Z0-9.+-]+;base64,", "", str(image_b64).strip())
            raw = base64.b64decode(cleaned)
        if not raw or len(raw) < 64:
            raise ValueError("Empty or invalid camera frame.")
        arr = np.frombuffer(raw, dtype=np.uint8)
        bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if bgr is None or bgr.size == 0:
            raise ValueError("Could not decode image frame cleanly.")
        return bgr

    def detect_largest_face(self, bgr):
        img_h, img_w = bgr.shape[:2]
        faces = []

        # 1. Primary neural detector: MediaPipe BlazeFace
        if self._mp_detector is not None:
            try:
                import mediapipe as mp
                rgb = np.ascontiguousarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
                mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                with self._mp_lock:
                    res = self._mp_detector.detect(mp_img)
                for det in (res.detections or []):
                    bb = det.bounding_box
                    if bb and bb.width > 20 and bb.height > 20:
                        faces.append((int(bb.origin_x), int(bb.origin_y), int(bb.width), int(bb.height)))
            except Exception as e:
                logger.debug(f"MediaPipe face detection pass skipped: {e}")

        # 2. Fallback: OpenCV Haar Cascade
        if not faces:
            gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            gray_eq = cv2.equalizeHist(gray)
            for clf in (self._face_cascade, self._alt_cascade):
                if clf is None:
                    continue
                found = clf.detectMultiScale(
                    gray_eq,
                    scaleFactor=1.12,
                    minNeighbors=5,
                    minSize=(48, 48),
                )
                if len(found) > 0:
                    faces = [tuple(map(int, r)) for r in found]
                    break

        if not faces:
            return None

        # Pick largest face box (x, y, w, h)
        x, y, w, h = max(faces, key=lambda r: int(r[2]) * int(r[3]))

        # Expand crop slightly (~14%) to capture full forehead/chin expression context
        pad_x = int(w * 0.14)
        pad_y = int(h * 0.14)
        x1 = max(0, int(x) - pad_x)
        y1 = max(0, int(y) - pad_y)
        x2 = min(img_w, int(x + w) + pad_x)
        y2 = min(img_h, int(y + h) + pad_y)

        crop_bgr = bgr[y1:y2, x1:x2]
        return {
            "crop_bgr": crop_bgr,
            "bbox": {
                "x": round(float(x) / max(1, img_w), 4),
                "y": round(float(y) / max(1, img_h), 4),
                "w": round(float(w) / max(1, img_w), 4),
                "h": round(float(h) / max(1, img_h), 4),
                "pixel_w": int(w),
                "pixel_h": int(h),
            },
        }

    def analyze_frame(self, image_bytes=None, image_b64=None, allow_full_frame_fallback=False):
        bgr = self._decode_image(image_bytes=image_bytes, image_b64=image_b64)
        face_info = self.detect_largest_face(bgr)

        if face_info is None and not allow_full_frame_fallback:
            return {
                "success": True,
                "face_detected": False,
                "bbox": None,
                "detected_emotion": None,
                "confidence_pct": 0.0,
                "probabilities": {e: 0.0 for e in CANONICAL_EMOTIONS},
                "message": "No clear frontal face detected in frame. Look toward the camera with good lighting.",
                "disclaimer": (
                    "Facial expression predictions are visual estimates, not definitive measurements of actual feelings."
                ),
            }

        if not self._ensure_model_loaded():
            raise RuntimeError(
                f"Pretrained FER-2013 model '{FER_MODEL_ID}' could not be loaded: {self._model_error}. "
                "See training/train_fer.py to download or fine-tune FER-2013 weights."
            )

        target_bgr = face_info["crop_bgr"] if face_info else bgr
        rgb = cv2.cvtColor(target_bgr, cv2.COLOR_BGR2RGB)
        pil_img = Image.fromarray(rgb)

        inputs = self._processor(images=pil_img, return_tensors="pt")
        with torch.no_grad():
            logits = self._model(**inputs).logits.squeeze(0)
            probs = torch.softmax(logits, dim=-1).cpu().numpy()

        id2label = self._model.config.id2label
        scores = {e: 0.0 for e in CANONICAL_EMOTIONS}
        for idx, pv in enumerate(probs):
            raw = str(id2label.get(idx, "")).strip().lower()
            canon = RAW_LABEL_MAP.get(raw)
            if canon:
                scores[canon] = round(float(pv) * 100.0, 2)

        ranked = sorted(scores.items(), key=lambda x: -x[1])
        top_emotion, top_conf = ranked[0]
        second_conf = ranked[1][1] if len(ranked) > 1 else 0.0
        is_uncertain = top_conf < 40.0 or (top_conf - second_conf) < 6.0

        return {
            "success": True,
            "face_detected": face_info is not None,
            "bbox": face_info["bbox"] if face_info else None,
            "detected_emotion": top_emotion,
            "confidence_pct": round(top_conf, 1),
            "second_candidate": ranked[1][0] if len(ranked) > 1 else "",
            "is_uncertain": is_uncertain,
            "probabilities": {k: round(v, 1) for k, v in scores.items()},
            "model_used": f"FER-2013 ({FER_MODEL_ID}) + OpenCV Face Crop",
            "disclaimer": (
                "Facial expression predictions are AI estimates based on visual cues, "
                "not definitive measurements of your internal feelings."
            ),
        }

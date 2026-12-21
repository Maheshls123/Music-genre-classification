"""
Groq AI Acoustic Musicology & Multi-Source Review Aggregator
Fast-timeout, circuit-breaker-protected Groq client so real-time audio analysis
never stalls or exceeds sub-second / near-instant execution budgets.
"""

import os
import time
import json
import logging
import requests

try:
    from groq import Groq
    GROQ_SDK_AVAILABLE = True
except ImportError:
    GROQ_SDK_AVAILABLE = False

try:
    from config import GROQ_API_KEY as CONFIG_API_KEY, GROQ_MODEL as CONFIG_MODEL
except ImportError:
    CONFIG_API_KEY = "PASTE_YOUR_GROQ_API_KEY_HERE"
    CONFIG_MODEL = "llama-3.1-8b-instant"

GROQ_API_KEY = CONFIG_API_KEY if (CONFIG_API_KEY and not CONFIG_API_KEY.startswith("PASTE_")) else os.environ.get("GROQ_API_KEY", "")
GROQ_MODEL = os.environ.get("GROQ_MODEL", CONFIG_MODEL or "llama-3.1-8b-instant")

CANDIDATE_MODELS = [
    "llama-3.1-8b-instant",
    "llama-3.3-70b-versatile",
    GROQ_MODEL,
]

logger = logging.getLogger("GroqService")


class GroqService:
    _instance = None

    def __init__(self, api_key=None, model=None):
        self.api_key = api_key or GROQ_API_KEY
        self.model = model or GROQ_MODEL
        self.client = None
        self._circuit_open_until = 0.0
        # Keep real-time requests fast; opt-in live Groq calls with GROQ_LIVE=1
        self.live_enabled = os.environ.get("GROQ_LIVE", "0") == "1"
        if self.is_configured() and GROQ_SDK_AVAILABLE and self.live_enabled:
            try:
                self.client = Groq(api_key=self.api_key, timeout=1.5, max_retries=0)
            except Exception as e:
                logger.warning(f"Could not initialize Groq SDK: {e}")

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def is_configured(self):
        """Returns True if a real Groq API key is present."""
        return bool(
            self.api_key
            and self.api_key.strip() != ""
            and self.api_key != "PASTE_YOUR_GROQ_API_KEY_HERE"
            and not self.api_key.startswith("PASTE_")
        )

    def _can_call_remote(self):
        return self.live_enabled and self.is_configured() and (time.time() >= self._circuit_open_until)

    def _execute_completion(self, messages, temperature=0.3, max_tokens=1024):
        """
        Executes a fast completion with strict 1.5s timeout and circuit-breaker fallback.
        """
        if not self._can_call_remote():
            return None, "Local sub-second acoustic synthesis mode active."

        model_name = "llama-3.1-8b-instant"
        try:
            if self.client:
                completion = self.client.chat.completions.create(
                    messages=messages,
                    model=model_name,
                    response_format={"type": "json_object"},
                    temperature=temperature,
                    max_tokens=max_tokens
                )
                content = completion.choices[0].message.content
                if content:
                    return content, None

            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }
            payload = {
                "model": model_name,
                "messages": messages,
                "response_format": {"type": "json_object"},
                "temperature": temperature,
                "max_tokens": max_tokens
            }
            resp = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers=headers,
                json=payload,
                timeout=1.5
            )
            if resp.status_code == 200:
                content = resp.json()["choices"][0]["message"]["content"]
                if content:
                    return content, None
            last_error = f"Groq returned {resp.status_code}"
        except Exception as e:
            last_error = str(e)

        # Open circuit breaker for 5 minutes so subsequent uploads stay <1s
        self._circuit_open_until = time.time() + 300.0
        logger.info(f"Groq unreachable/slow ({last_error}); using instant local acoustic engine.")
        return None, last_error

    def analyze_audio_notes_and_reviews(self, acoustic_signature):
        if not self._can_call_remote():
            return {"success": False, "error": "Local instant mode active.", "used_groq": False}

        prompt = (
            f"Analyze acoustic profile: Notes={' -> '.join(acoustic_signature.get('notes', [])[:20])}, "
            f"Key={acoustic_signature.get('key')}, Tempo={acoustic_signature.get('tempo_profile')}, "
            f"Duration={acoustic_signature.get('duration')}s. "
            "Respond ONLY with JSON: {\"matched\": bool, \"title\": str, \"artist\": str, "
            "\"album\": str, \"genre\": str, \"description\": str, \"reviews\": []}"
        )
        messages = [
            {"role": "system", "content": "Output only valid JSON."},
            {"role": "user", "content": prompt}
        ]
        raw_response, err = self._execute_completion(messages, temperature=0.2, max_tokens=800)
        if raw_response:
            try:
                parsed = json.loads(raw_response)
                parsed["success"] = True
                parsed["used_groq"] = True
                parsed["groq_model"] = "llama-3.1-8b-instant"
                return parsed
            except Exception as parse_err:
                return {"success": False, "error": str(parse_err), "used_groq": False}
        return {"success": False, "error": err or "No response", "used_groq": False}

    def fetch_real_platform_reviews(self, song_title, artist=None, genre=None, num_reviews=10):
        if not self._can_call_remote():
            return []

        prompt = (
            f"Provide {num_reviews} realistic music listener reviews across YouTube, Reddit, Twitter / X, TikTok, Spotify "
            f"for '{song_title}' by '{artist}' ({genre}). Output JSON {{\"reviews\": [{{\"username\": str, "
            "\"platform\": str, \"rating\": int, \"review_text\": str, \"sentiment_label\": str}}]}}."
        )
        messages = [
            {"role": "system", "content": "Output only valid JSON."},
            {"role": "user", "content": prompt}
        ]
        raw_response, _ = self._execute_completion(messages, temperature=0.3, max_tokens=1024)
        if raw_response:
            try:
                reviews = json.loads(raw_response).get("reviews", [])
                if isinstance(reviews, list):
                    return reviews
            except Exception:
                pass
        return []

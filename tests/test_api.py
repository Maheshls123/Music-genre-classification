"""
Comprehensive End-to-End Test Suite for Flask API & Deep Learning Pipeline
Tests health, genre listing, real-time prediction, history CRUD, and ML metrics endpoints.
"""

import os
import sys
import unittest
import json
import io

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app import app


class APITestCase(unittest.TestCase):
    def setUp(self):
        self.app = app.test_client()
        self.app.testing = True

    def test_01_health_endpoint(self):
        response = self.app.get('/api/health')
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data['status'], 'healthy')
        self.assertTrue(data['model_loaded'])
        self.assertTrue(data['metrics_available'])
        self.assertEqual(len(data['supported_genres']), 10)
        print(" [PASS] /api/health check verified successfully")

    def test_02_genres_endpoint(self):
        response = self.app.get('/api/genres')
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data['success'])
        self.assertEqual(len(data['genres']), 10)
        self.assertGreaterEqual(data.get('total_taxonomy_count', 0), 14000)
        self.assertGreater(len(data.get('catalog_genres', [])), 0)
        genre_names = [g['name'].lower() for g in data['genres']]
        self.assertIn('classical', genre_names)
        self.assertIn('jazz', genre_names)
        self.assertIn('rock', genre_names)
        print(f" [PASS] /api/genres returns 10 GTZAN genres + {data['total_taxonomy_count']} total taxonomy genres")

    def test_03_model_metrics_endpoint(self):
        response = self.app.get('/api/model-metrics')
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data['success'])
        metrics = data['metrics']
        self.assertIn('test_accuracy', metrics)
        self.assertIn('track_test_accuracy', metrics)
        self.assertIn('confusion_matrix', metrics)
        self.assertIn('classification_report', metrics)
        self.assertGreater(metrics['test_accuracy'], 0.50)
        print(f" [PASS] /api/model-metrics verified: Test Acc = {metrics['test_accuracy']*100:.2f}%, Track Acc = {metrics['track_test_accuracy']*100:.2f}%")

    def test_04_predict_real_audio(self):
        test_audio_path = os.path.join(PROJECT_ROOT, "dataset", "GTZAN", "genres_original", "classical", "classical.00085.wav")
        self.assertTrue(os.path.exists(test_audio_path), f"Audio file not found: {test_audio_path}")

        with open(test_audio_path, 'rb') as f:
            audio_bytes = f.read()

        data = {
            'audio': (io.BytesIO(audio_bytes), 'classical.00085.wav')
        }
        response = self.app.post('/api/predict', data=data, content_type='multipart/form-data')
        self.assertEqual(response.status_code, 200)
        res_data = response.get_json()
        self.assertTrue(res_data['success'])
        self.assertIn('predicted_genre', res_data)
        self.assertIn('confidence', res_data)
        self.assertIn('probabilities', res_data)
        self.assertIn('spectrogram_url', res_data)
        self.assertEqual(len(res_data['probabilities']), 10)
        self.assertIn('audio_lab', res_data)
        self.assertIn('structure_and_mood', res_data)
        self.assertIn('genre_explanation', res_data)
        self.assertIn('secondary_genres', res_data)
        t14 = res_data.get('taxonomy_14k', {})
        self.assertGreaterEqual(t14.get('total_genres_evaluated', 0), 14000)
        self.assertGreaterEqual(t14.get('matching_genres_count', 0), 1)
        self.assertGreaterEqual(len(t14.get('top_classified_genres', [])), 30)
        mean_dist = t14.get('mean_distribution', {})
        self.assertGreaterEqual(len(mean_dist), 5)
        self.assertAlmostEqual(sum(mean_dist.values()), 100.0, delta=0.2)
        lab = res_data['audio_lab']
        self.assertGreaterEqual(len(lab.get('waveform_peaks', [])), 30)
        self.assertEqual(len(res_data['timeline']), len(res_data['music_notes']))
        self.assertEqual(len(res_data['music_notes']), len(res_data['chords']))
        aid = res_data.get('analysis_id')
        if aid:
            exp_json = self.app.get(f'/api/export/{aid}?format=json')
            self.assertEqual(exp_json.status_code, 200)
            exp_md = self.app.get(f'/api/export/{aid}?format=md')
            self.assertEqual(exp_md.status_code, 200)
            cmp_resp = self.app.get(f'/api/compare?id1={aid}&id2={aid}')
            self.assertEqual(cmp_resp.status_code, 200)
            self.assertTrue(cmp_resp.get_json().get('success'))
        print(f" [PASS] /api/predict: Input 'classical.00085.wav' -> Predicted: {res_data['predicted_genre']} ({res_data['confidence']}%) [30s per-second + Audio Lab + Structure/Mood + Export/Compare]")

        # Save entry ID for history test
        self.__class__.created_id = res_data.get('id')

    def test_05_history_and_delete(self):
        response = self.app.get('/api/history')
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data['success'])
        self.assertGreater(len(data['history']), 0)
        print(f" [PASS] /api/history returns {len(data['history'])} record(s)")

        # Test delete
        if hasattr(self.__class__, 'created_id') and self.__class__.created_id:
            entry_id = self.__class__.created_id
            del_resp = self.app.delete(f'/api/history/{entry_id}')
            self.assertEqual(del_resp.status_code, 200)
            print(f" [PASS] DELETE /api/history/{entry_id} succeeded")


if __name__ == '__main__':
    unittest.main()

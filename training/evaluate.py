"""
Model Evaluation Script for Music Genre Classification
Evaluates the best checkpoint on the held-out test split (leakage-free).
Computes slice-level and track-level metrics, generates confusion matrix heatmap via PIL,
and outputs evaluation/generated_metrics/metrics.json.
"""

import os
import sys
import json
import numpy as np
import torch
from PIL import Image, ImageDraw

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from models.cnn_model import MusicGenreCNN
from training.dataset_loader import get_dataloaders
from training.metrics_utils import compute_classification_metrics, compute_confusion_matrix
from preprocessing.audio_processor import GENRES, MAGMA_LUT, extract_dct_spectral_features


def plot_confusion_matrix_pil(cm, class_names, output_path):
    """Renders a high-resolution Apple Music-styled Confusion Matrix heatmap using PIL."""
    canvas_w, canvas_h = 920, 840
    im = Image.new("RGB", (canvas_w, canvas_h), color=(18, 18, 22))
    draw = ImageDraw.Draw(im)

    # Title
    draw.text((40, 24), "CONFUSION MATRIX — GTZAN HELD-OUT TEST SPLIT", fill=(255, 255, 255))
    draw.text((40, 48), "Values indicate raw count and normalized row recall (%)", fill=(134, 134, 139))

    grid_x0, grid_y0 = 120, 95
    grid_size = 620
    n = len(class_names)
    cell_size = grid_size // n

    row_sums = cm.sum(axis=1)[:, np.newaxis]
    cm_norm = np.zeros_like(cm, dtype=float)
    for i in range(n):
        if row_sums[i, 0] > 0:
            cm_norm[i] = cm[i] / row_sums[i, 0]

    # Draw cells
    for r in range(n):
        for c in range(n):
            x1 = grid_x0 + c * cell_size
            y1 = grid_y0 + r * cell_size
            x2 = x1 + cell_size
            y2 = y1 + cell_size

            val_norm = float(cm_norm[r, c])
            lut_idx = int(np.clip(val_norm * 255, 0, 255))
            color = tuple(int(x) for x in MAGMA_LUT[lut_idx])

            draw.rectangle([x1, y1, x2, y2], fill=color, outline=(34, 34, 38))

            # Cell text
            count = int(cm[r, c])
            pct = int(round(val_norm * 100))
            text_color = (255, 255, 255) if val_norm < 0.65 else (10, 10, 15)
            draw.text((x1 + 14, y1 + 12), f"{count}", fill=text_color)
            draw.text((x1 + 14, y1 + 32), f"{pct}%", fill=text_color)

    # Labels
    for i, name in enumerate(class_names):
        # Y-axis (True Genre)
        y = grid_y0 + i * cell_size + 20
        draw.text((grid_x0 - 95, y), name.capitalize()[:8], fill=(245, 245, 247))

        # X-axis (Predicted Genre)
        x = grid_x0 + i * cell_size + 8
        draw.text((x, grid_y0 + grid_size + 14), name.capitalize()[:8], fill=(245, 245, 247))

    draw.text((grid_x0 + 200, grid_y0 + grid_size + 42), "Predicted Genre (Test Slices)", fill=(161, 161, 166))
    draw.text((15, grid_y0 - 24), "True Genre", fill=(161, 161, 166))

    # Colorbar on Right
    cb_x = grid_x0 + grid_size + 30
    cb_y = grid_y0
    cb_w = 16
    cb_h = grid_size
    cbar_grad = np.repeat(np.arange(255, -1, -1)[:, np.newaxis], cb_w, axis=1)
    cbar_rgb = MAGMA_LUT[cbar_grad]
    cbar_img = Image.fromarray(cbar_rgb).resize((cb_w, cb_h))
    im.paste(cbar_img, (cb_x, cb_y))
    draw.text((cb_x + 24, cb_y), "100%", fill=(134, 134, 139))
    draw.text((cb_x + 24, cb_y + cb_h // 2), "50%", fill=(134, 134, 139))
    draw.text((cb_x + 24, cb_y + cb_h - 14), "0%", fill=(134, 134, 139))

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    im.save(output_path, format="PNG")
    print(f"Saved confusion matrix plot to: {output_path}")


def evaluate():
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Running evaluation on: {device}")

    best_model_path = os.path.join(PROJECT_ROOT, "models", "best_model.pth")
    if not os.path.exists(best_model_path):
        raise FileNotFoundError(f"Model checkpoint not found at {best_model_path}. Run training first.")

    # Load dataset test split
    _, val_loader, test_loader, data = get_dataloaders(batch_size=128)

    model = MusicGenreCNN(num_classes=len(GENRES))
    model.load_state_dict(torch.load(best_model_path, map_location=device, weights_only=True))
    model.to(device)
    model.eval()

    all_preds = []
    all_targets = []
    all_probs = []

    with torch.no_grad():
        for inputs, labels in test_loader:
            inputs = inputs.to(device)
            probs = model.predict_proba(inputs).cpu().numpy()
            preds = np.argmax(probs, axis=1)

            all_probs.append(probs)
            all_preds.extend(preds)
            all_targets.extend(labels.numpy())

    all_preds = np.array(all_preds)
    all_targets = np.array(all_targets)
    all_probs = np.vstack(all_probs)

    lgbm_path = os.path.join(PROJECT_ROOT, "models", "lgbm_genre.joblib")
    if os.path.exists(lgbm_path):
        import joblib
        clf = joblib.load(lgbm_path)
        lgb_feats = extract_dct_spectral_features(data["X_test"])
        lgb_probs = clf.predict_proba(lgb_feats)
        all_probs = 0.65 * all_probs + 0.35 * lgb_probs
        all_preds = np.argmax(all_probs, axis=1)
        print("Evaluated CNN (0.65) + LightGBM DCT-MFCC (0.35) ensemble.")

    # 1. Slice-level metrics
    report, cm = compute_classification_metrics(all_targets, all_preds, target_names=GENRES)
    slice_acc = report["accuracy"]

    # 2. Track-level aggregated metrics
    tracks_test = data["tracks_test"]
    unique_tracks = sorted(list(set(tracks_test)))
    track_preds = []
    track_targets = []

    for trk in unique_tracks:
        indices = [idx for idx, t in enumerate(tracks_test) if t == trk]
        trk_probs = all_probs[indices]
        mean_probs = np.mean(trk_probs, axis=0)
        track_preds.append(int(np.argmax(mean_probs)))
        track_targets.append(int(all_targets[indices[0]]))

    track_report, track_cm = compute_classification_metrics(track_targets, track_preds, target_names=GENRES)
    track_acc = track_report["accuracy"]

    # Training history lookup
    history_file = os.path.join(PROJECT_ROOT, "evaluation", "generated_metrics", "training_history.json")
    final_train_acc = 0.0
    best_val_acc = 0.0
    if os.path.exists(history_file):
        with open(history_file, "r") as f:
            hist = json.load(f)
            if hist.get("train_acc"):
                final_train_acc = hist["train_acc"][-1]
            if hist.get("val_acc"):
                best_val_acc = max(hist["val_acc"])

    metrics = {
        "test_accuracy": round(slice_acc, 4),
        "track_test_accuracy": round(track_acc, 4),
        "best_validation_accuracy": round(best_val_acc, 4),
        "final_train_accuracy": round(final_train_acc, 4),
        "total_test_slices": len(all_preds),
        "total_test_tracks": len(unique_tracks),
        "genres": GENRES,
        "classification_report": report,
        "track_classification_report": track_report,
        "confusion_matrix": cm.tolist(),
        "track_confusion_matrix": track_cm.tolist(),
        "model_parameters": sum(p.numel() for p in model.parameters()),
        "dataset_splits": {
            "train_slices": len(data["X_train"]),
            "val_slices": len(data["X_val"]),
            "test_slices": len(data["X_test"]),
            "train_tracks": len(set(data["tracks_train"])),
            "val_tracks": len(set(data["tracks_val"])),
            "test_tracks": len(set(data["tracks_test"]))
        }
    }

    metrics_dir = os.path.join(PROJECT_ROOT, "evaluation", "generated_metrics")
    metrics_file = os.path.join(metrics_dir, "metrics.json")
    with open(metrics_file, "w") as f:
        json.dump(metrics, f, indent=2)
    print(f"\nSaved comprehensive metrics to: {metrics_file}")

    cm_path = os.path.join(metrics_dir, "confusion_matrix.png")
    plot_confusion_matrix_pil(cm, GENRES, cm_path)

    print("\n" + "="*70)
    print("EVALUATION RESULTS SUMMARY")
    print(f"Slice-level Test Accuracy: {slice_acc*100:.2f}% ({len(all_preds)} slices)")
    print(f"Track-level Test Accuracy: {track_acc*100:.2f}% ({len(unique_tracks)} songs)")
    print(f"Best Validation Accuracy:  {best_val_acc*100:.2f}%")
    print(f"Macro F1-Score:            {report['macro avg']['f1-score']*100:.2f}%")
    print(f"Weighted F1-Score:         {report['weighted avg']['f1-score']*100:.2f}%")
    print("="*70)

    return metrics


if __name__ == "__main__":
    evaluate()

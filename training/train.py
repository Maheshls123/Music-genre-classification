"""
Model Training Script for Music Genre Classification CNN
Trains the Multi-Branch PyTorch MusicGenreCNN on GTZAN with SpecAugment,
Random Time-Roll, Spectral EQ-Tilt invariance, Mixup, CosineAnnealingLR,
checkpoint saving, and visual curve generation using PIL.
"""

import os
import sys
import json
import time
import argparse
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.optim import AdamW
from torch.optim.lr_scheduler import CosineAnnealingLR
from PIL import Image, ImageDraw

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from models.cnn_model import MusicGenreCNN
from training.dataset_loader import prepare_dataset_splits
from preprocessing.audio_processor import GENRES, extract_dct_spectral_features


def _augment_batch(xb, eq_tilt_vec):
    """Applies time-roll, SpecAugment frequency/time masking, and subtle EQ tilt."""
    shift = int(torch.randint(0, xb.shape[3], (1,)).item())
    xb = torch.roll(xb, shifts=shift, dims=3)

    if torch.rand(1).item() < 0.55:
        slope = float((torch.rand(1).item() * 2.0 - 1.0) * 0.30)
        xb = xb + eq_tilt_vec * slope

    if torch.rand(1).item() < 0.60:
        f0 = int(torch.randint(0, 114, (1,)).item())
        fw = int(torch.randint(4, 14, (1,)).item())
        xb[:, :, f0:f0 + fw, :] = 0.0

    if torch.rand(1).item() < 0.60:
        t0 = int(torch.randint(0, 112, (1,)).item())
        tw = int(torch.randint(4, 18, (1,)).item())
        xb[:, :, :, t0:t0 + tw] = 0.0

    return xb


def train_epoch_tensors(model, X_tr, y_tr, batch_size, optimizer, device, eq_tilt_vec):
    model.train()
    running_loss = 0.0
    correct = 0
    total = 0

    n = X_tr.shape[0]
    perm = torch.randperm(n)

    for i in range(0, n - batch_size + 1, batch_size):
        idx = perm[i:i + batch_size]
        inputs = _augment_batch(X_tr[idx].clone().to(device), eq_tilt_vec)
        labels = y_tr[idx].to(device)

        optimizer.zero_grad()
        if torch.rand(1).item() < 0.40:
            lam = float(np.random.beta(0.4, 0.4))
            p2 = torch.randperm(batch_size, device=device)
            mixed = lam * inputs + (1.0 - lam) * inputs[p2]
            labels2 = labels[p2]
            outputs = model(mixed)
            loss = (
                lam * F.cross_entropy(outputs, labels, label_smoothing=0.05)
                + (1.0 - lam) * F.cross_entropy(outputs, labels2, label_smoothing=0.05)
            )
        else:
            outputs = model(inputs)
            loss = F.cross_entropy(outputs, labels, label_smoothing=0.05)

        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=5.0)
        optimizer.step()

        running_loss += float(loss.item()) * batch_size
        preds = outputs.argmax(dim=1)
        correct += int((preds == labels).sum().item())
        total += batch_size

    return running_loss / max(1, total), correct / max(1, total)


def validate_tensors(model, X_va, y_va, batch_size, device):
    model.eval()
    running_loss = 0.0
    correct = 0
    total = 0
    n = X_va.shape[0]

    with torch.no_grad():
        for i in range(0, n, batch_size):
            inputs = X_va[i:i + batch_size].to(device)
            labels = y_va[i:i + batch_size].to(device)
            outputs = model(inputs)
            loss = F.cross_entropy(outputs, labels)
            bs_cur = labels.size(0)
            running_loss += float(loss.item()) * bs_cur
            correct += int((outputs.argmax(dim=1) == labels).sum().item())
            total += bs_cur

    return running_loss / max(1, total), correct / max(1, total)


def plot_training_curves(history, output_path):
    """Generates an Apple Music dark-aesthetic 2-panel chart (Loss & Accuracy) using PIL."""
    width, height = 1100, 480
    im = Image.new("RGB", (width, height), color=(18, 18, 22))
    draw = ImageDraw.Draw(im)

    draw.text((40, 20), "CNN MODEL TRAINING HISTORY (GTZAN DATASET)", fill=(255, 255, 255))

    epochs = len(history["train_loss"])
    if epochs < 2:
        im.save(output_path)
        return

    p1_x1, p1_y1, p1_x2, p1_y2 = 70, 75, 520, 420
    draw.rectangle([p1_x1, p1_y1, p1_x2, p1_y2], fill=(24, 24, 28), outline=(44, 44, 46))
    draw.text((p1_x1, p1_y1 - 22), "Cross-Entropy Loss", fill=(245, 245, 247))

    max_loss = max(max(history["train_loss"]), max(history["val_loss"])) * 1.15 + 1e-4
    min_loss = 0.0

    p2_x1, p2_y1, p2_x2, p2_y2 = 590, 75, 1040, 420
    draw.rectangle([p2_x1, p2_y1, p2_x2, p2_y2], fill=(24, 24, 28), outline=(44, 44, 46))
    draw.text((p2_x1, p2_y1 - 22), "Accuracy Percentage (%)", fill=(245, 245, 247))

    for i in range(5):
        frac = i / 4.0
        y = p1_y2 - frac * (p1_y2 - p1_y1)
        val = min_loss + frac * (max_loss - min_loss)
        draw.line([(p1_x1, y), (p1_x2, y)], fill=(34, 34, 38))
        draw.text((p1_x1 - 42, y - 6), f"{val:.2f}", fill=(134, 134, 139))

        y2 = p2_y2 - frac * (p2_y2 - p2_y1)
        acc_val = frac * 100.0
        draw.line([(p2_x1, y2), (p2_x2, y2)], fill=(34, 34, 38))
        draw.text((p2_x1 - 38, y2 - 6), f"{acc_val:.0f}%", fill=(134, 134, 139))

    def map_p1(ep_idx, val):
        x = p1_x1 + (ep_idx / (epochs - 1)) * (p1_x2 - p1_x1)
        y = p1_y2 - ((val - min_loss) / (max_loss - min_loss)) * (p1_y2 - p1_y1)
        return (x, y)

    def map_p2(ep_idx, acc):
        x = p2_x1 + (ep_idx / (epochs - 1)) * (p2_x2 - p2_x1)
        y = p2_y2 - (acc) * (p2_y2 - p2_y1)
        return (x, y)

    train_loss_pts = [map_p1(i, v) for i, v in enumerate(history["train_loss"])]
    val_loss_pts = [map_p1(i, v) for i, v in enumerate(history["val_loss"])]
    for i in range(len(train_loss_pts) - 1):
        draw.line([train_loss_pts[i], train_loss_pts[i + 1]], fill=(250, 45, 72), width=3)
        draw.line([val_loss_pts[i], val_loss_pts[i + 1]], fill=(255, 149, 0), width=3)

    train_acc_pts = [map_p2(i, v) for i, v in enumerate(history["train_acc"])]
    val_acc_pts = [map_p2(i, v) for i, v in enumerate(history["val_acc"])]
    for i in range(len(train_acc_pts) - 1):
        draw.line([train_acc_pts[i], train_acc_pts[i + 1]], fill=(48, 209, 88), width=3)
        draw.line([val_acc_pts[i], val_acc_pts[i + 1]], fill=(10, 132, 255), width=3)

    draw.rectangle([p1_x2 - 190, p1_y1 + 15, p1_x2 - 15, p1_y1 + 65], fill=(18, 18, 22), outline=(44, 44, 46))
    draw.line([(p1_x2 - 180, p1_y1 + 30), (p1_x2 - 150, p1_y1 + 30)], fill=(250, 45, 72), width=3)
    draw.text((p1_x2 - 140, p1_y1 + 22), "Train Loss", fill=(245, 245, 247))
    draw.line([(p1_x2 - 180, p1_y1 + 50), (p1_x2 - 150, p1_y1 + 50)], fill=(255, 149, 0), width=3)
    draw.text((p1_x2 - 140, p1_y1 + 42), "Val Loss", fill=(245, 245, 247))

    draw.rectangle([p2_x2 - 190, p2_y1 + 15, p2_x2 - 15, p2_y1 + 65], fill=(18, 18, 22), outline=(44, 44, 46))
    draw.line([(p2_x2 - 180, p2_y1 + 30), (p2_x2 - 150, p2_y1 + 30)], fill=(48, 209, 88), width=3)
    draw.text((p2_x2 - 140, p2_y1 + 22), "Train Acc", fill=(245, 245, 247))
    draw.line([(p2_x2 - 180, p2_y1 + 50), (p2_x2 - 150, p2_y1 + 50)], fill=(10, 132, 255), width=3)
    draw.text((p2_x2 - 140, p2_y1 + 42), "Val Acc", fill=(245, 245, 247))

    draw.text((p1_x1, p1_y2 + 8), "Epoch 1", fill=(134, 134, 139))
    draw.text((p1_x2 - 50, p1_y2 + 8), f"Epoch {epochs}", fill=(134, 134, 139))
    draw.text((p2_x1, p2_y2 + 8), "Epoch 1", fill=(134, 134, 139))
    draw.text((p2_x2 - 50, p2_y2 + 8), f"Epoch {epochs}", fill=(134, 134, 139))

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    im.save(output_path, format="PNG")
    print(f"Saved training curves to: {output_path}")


def train_lgbm_ensemble(data, models_dir):
    """Trains the complementary LightGBM classifier on 818 DCT-MFCC & band-contrast features."""
    try:
        import joblib
        import lightgbm as lgb

        print("\nExtracting 818 DCT-MFCC & spectral contrast features for ensemble classifier...", flush=True)
        t0 = time.time()
        F_tr = extract_dct_spectral_features(data["X_train"])
        F_va = extract_dct_spectral_features(data["X_val"])
        y_tr = data["y_train"]
        y_va = data["y_val"]

        clf = lgb.LGBMClassifier(
            n_estimators=500,
            learning_rate=0.05,
            num_leaves=31,
            colsample_bytree=0.5,
            subsample=0.8,
            subsample_freq=1,
            reg_alpha=0.5,
            reg_lambda=1.5,
            n_jobs=min(8, os.cpu_count() or 4),
            random_state=42,
            verbose=-1
        )
        clf.fit(F_tr, y_tr, eval_set=[(F_va, y_va)], callbacks=[lgb.early_stopping(35, verbose=False)])
        va_acc = float((clf.predict(F_va) == y_va).mean())
        lgbm_path = os.path.join(models_dir, "lgbm_genre.joblib")
        joblib.dump(clf, lgbm_path)
        print(f"Saved LightGBM ensemble classifier ({time.time() - t0:.1f}s | Val Slice Acc: {va_acc * 100:.2f}%) -> {lgbm_path}", flush=True)
    except Exception as e:
        print(f"Skipping LightGBM ensemble step: {e}", flush=True)


def main():
    parser = argparse.ArgumentParser(description="Train Multi-Branch CNN for Music Genre Classification")
    parser.add_argument("--epochs", type=int, default=22, help="Number of training epochs")
    parser.add_argument("--batch-size", type=int, default=128, help="Batch size")
    parser.add_argument("--lr", type=float, default=0.0015, help="Initial learning rate")
    parser.add_argument("--force-reprocess", action="store_true", help="Force re-extraction of dataset features")
    parser.add_argument("--lgbm-only", action="store_true", help="Only train/refresh the LightGBM DCT-MFCC ensemble")
    args = parser.parse_args()

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if device.type == "cpu":
        torch.set_num_threads(min(12, os.cpu_count() or 4))
    print(f"Training on device: {device} with {torch.get_num_threads()} threads", flush=True)

    data = prepare_dataset_splits(force_reprocess=args.force_reprocess)
    models_dir = os.path.join(PROJECT_ROOT, "models")
    os.makedirs(models_dir, exist_ok=True)
    if args.lgbm_only:
        train_lgbm_ensemble(data, models_dir)
        return
    X_tr = torch.tensor(data["X_train"], dtype=torch.float32).unsqueeze(1)
    y_tr = torch.tensor(data["y_train"], dtype=torch.long)
    X_va = torch.tensor(data["X_val"], dtype=torch.float32).unsqueeze(1)
    y_va = torch.tensor(data["y_val"], dtype=torch.long)

    eq_tilt_vec = torch.linspace(-1.0, 1.0, 128, device=device).view(1, 1, 128, 1)

    model = MusicGenreCNN(num_classes=len(GENRES)).to(device)
    optimizer = AdamW(model.parameters(), lr=args.lr, weight_decay=8e-4)
    scheduler = CosineAnnealingLR(optimizer, T_max=args.epochs, eta_min=5e-5)

    best_val_acc = 0.0
    models_dir = os.path.join(PROJECT_ROOT, "models")
    best_model_path = os.path.join(models_dir, "best_model.pth")
    metrics_dir = os.path.join(PROJECT_ROOT, "evaluation", "generated_metrics")
    os.makedirs(models_dir, exist_ok=True)
    os.makedirs(metrics_dir, exist_ok=True)

    history = {"train_loss": [], "train_acc": [], "val_loss": [], "val_acc": [], "lr": []}

    print("\n" + "=" * 70)
    print("STARTING DEEP LEARNING MODEL TRAINING (MusicGenreCNN v2)")
    print(f"Target Genres (10): {', '.join(GENRES)}")
    print(f"Epochs: {args.epochs} | Batch Size: {args.batch_size} | Initial LR: {args.lr}")
    print("=" * 70, flush=True)

    start_train_time = time.time()

    for epoch in range(1, args.epochs + 1):
        epoch_start = time.time()
        current_lr = optimizer.param_groups[0]['lr']

        train_loss, train_acc = train_epoch_tensors(
            model, X_tr, y_tr, args.batch_size, optimizer, device, eq_tilt_vec
        )
        val_loss, val_acc = validate_tensors(model, X_va, y_va, args.batch_size * 2, device)
        scheduler.step()

        epoch_duration = time.time() - epoch_start

        history["train_loss"].append(round(train_loss, 4))
        history["train_acc"].append(round(train_acc, 4))
        history["val_loss"].append(round(val_loss, 4))
        history["val_acc"].append(round(val_acc, 4))
        history["lr"].append(round(current_lr, 6))

        badge = ""
        if val_acc > best_val_acc:
            best_val_acc = val_acc
            torch.save(model.state_dict(), best_model_path)
            badge = " [★ BEST CHECKPOINT SAVED]"

        print(
            f"Epoch [{epoch:02d}/{args.epochs:02d}] ({epoch_duration:.1f}s) | "
            f"Train Loss: {train_loss:.4f} | Train Acc: {train_acc * 100:5.2f}% | "
            f"Val Loss: {val_loss:.4f} | Val Acc: {val_acc * 100:5.2f}%{badge}",
            flush=True
        )

    total_time = time.time() - start_train_time
    print("=" * 70)
    print(f"Training completed in {total_time / 60:.2f} minutes.")
    print(f"Best Validation Accuracy: {best_val_acc * 100:.2f}%")
    print(f"Saved best model checkpoint to: {best_model_path}")

    history_path = os.path.join(metrics_dir, "training_history.json")
    with open(history_path, "w") as f:
        json.dump(history, f, indent=2)
    print(f"Saved training history to: {history_path}")

    curves_path = os.path.join(metrics_dir, "training_curves.png")
    plot_training_curves(history, curves_path)
    train_lgbm_ensemble(data, models_dir)


if __name__ == "__main__":
    main()

"""
FER-2013 Convolutional Neural Network Training Pipeline
-----------------------------------------------------
Real PyTorch training pipeline for custom training or fine-tuning a 4-stage CNN
on the FER-2013 facial expression dataset (48x48 grayscale images across 7 classes:
angry, disgust, fear, happy, neutral, sad, surprise).

Usage:
  1. Download FER-2013 folder dataset organized as:
       data/fer2013/train/<class_name>/*.jpg
       data/fer2013/test/<class_name>/*.jpg
  2. Run:
       python training/train_fer.py --data_dir data/fer2013 --epochs 25
  3. Saves checkpoint to models/fer2013_cnn.pth cleanly.

Note: Runtime inference in services/facial_emotion_service.py uses the official
pretrained FER-2013 model (`trpakov/vit-face-expression`) when available.
"""

import os
import argparse
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import DataLoader
from torchvision import datasets, transforms


class FER2013CNN(nn.Module):
    """4-Stage Compact CNN matching FER-2013 48x48 grayscale facial crops."""

    def __init__(self, num_classes=7):
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv2d(1, 32, kernel_size=3, padding=1),
            nn.BatchNorm2d(32),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(2),
            nn.Dropout2d(0.15),

            nn.Conv2d(32, 64, kernel_size=3, padding=1),
            nn.BatchNorm2d(64),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(2),
            nn.Dropout2d(0.20),

            nn.Conv2d(64, 128, kernel_size=3, padding=1),
            nn.BatchNorm2d(128),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(2),
            nn.Dropout2d(0.25),

            nn.Conv2d(128, 256, kernel_size=3, padding=1),
            nn.BatchNorm2d(256),
            nn.ReLU(inplace=True),
            nn.AdaptiveAvgPool2d((1, 1)),
        )
        self.classifier = nn.Sequential(
            nn.Flatten(),
            nn.Dropout(0.35),
            nn.Linear(256, 128),
            nn.ReLU(inplace=True),
            nn.Linear(128, num_classes),
        )

    def forward(self, x):
        return self.classifier(self.features(x))


def train_fer(data_dir, out_path="models/fer2013_cnn.pth", epochs=25, batch_size=64, lr=1e-3):
    train_dir = os.path.join(data_dir, "train")
    val_dir = os.path.join(data_dir, "test")
    if not os.path.isdir(train_dir) or not os.path.isdir(val_dir):
        raise FileNotFoundError(
            f"Expected FER-2013 folder structure '{train_dir}' and '{val_dir}'. "
            "Download FER-2013 (7 class folders: angry, disgust, fear, happy, neutral, sad, surprise)."
        )

    train_tf = transforms.Compose([
        transforms.Grayscale(num_output_channels=1),
        transforms.Resize((48, 48)),
        transforms.RandomHorizontalFlip(),
        transforms.RandomRotation(10),
        transforms.ToTensor(),
        transforms.Normalize((0.5,), (0.5,)),
    ])
    val_tf = transforms.Compose([
        transforms.Grayscale(num_output_channels=1),
        transforms.Resize((48, 48)),
        transforms.ToTensor(),
        transforms.Normalize((0.5,), (0.5,)),
    ])

    train_ds = datasets.ImageFolder(train_dir, transform=train_tf)
    val_ds = datasets.ImageFolder(val_dir, transform=val_tf)
    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True, num_workers=0)
    val_loader = DataLoader(val_ds, batch_size=batch_size, shuffle=False, num_workers=0)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = FER2013CNN(num_classes=len(train_ds.classes)).to(device)
    criterion = nn.CrossEntropyLoss()
    optimizer = optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)

    best_acc = 0.0
    for ep in range(1, epochs + 1):
        model.train()
        for imgs, labels in train_loader:
            imgs, labels = imgs.to(device), labels.to(device)
            optimizer.zero_grad()
            loss = criterion(model(imgs), labels)
            loss.backward()
            optimizer.step()

        model.eval()
        correct, total = 0, 0
        with torch.no_grad():
            for imgs, labels in val_loader:
                imgs, labels = imgs.to(device), labels.to(device)
                preds = model(imgs).argmax(dim=-1)
                correct += int((preds == labels).sum().item())
                total += int(labels.size(0))
        acc = correct / max(1, total)
        print(f"Epoch {ep}/{epochs} — Val Accuracy: {acc:.4f}")
        if acc > best_acc:
            best_acc = acc
            os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
            torch.save({"model_state": model.state_dict(), "classes": train_ds.classes, "val_acc": best_acc}, out_path)
    print(f"Best checkpoint saved to {out_path} (Val Acc: {best_acc:.4f})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train 4-Stage FER-2013 CNN")
    parser.add_argument("--data_dir", default="data/fer2013")
    parser.add_argument("--out_path", default="models/fer2013_cnn.pth")
    parser.add_argument("--epochs", type=int, default=25)
    args = parser.parse_args()
    train_fer(args.data_dir, args.out_path, args.epochs)

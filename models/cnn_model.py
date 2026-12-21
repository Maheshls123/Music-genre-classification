"""
Multi-Branch Convolutional Neural Network (CNN) for Music Genre Classification
Combines:
1. 3-Channel Spectro-Temporal 2D CNN (Log-Mel, Time-Delta, Freq-Delta) with
   Frequency-Preserving 4-Band Mean+Max Spatial Pooling.
2. 1D Spectral Envelope Branch (per-band mean, std, delta-std, peak across 128 Mel bins).
3. 1D Multi-Band Rhythm Branch (energy & transient dynamics across Bass, Mid, High bands).
Input: (B, 1, 128, 130) -> Normalized Log-Mel Spectrogram
Output: (B, 10) -> Logits for 10 music genres
"""

import torch
import torch.nn as nn
import torch.nn.functional as F


class MusicGenreCNN(nn.Module):
    def __init__(self, num_classes=10, in_channels=1):
        super().__init__()
        self.num_classes = num_classes

        # 2D Spectro-Temporal Backbone (expanded internally to 3 channels: Mel, dTime, dFreq)
        self.stage1 = nn.Sequential(
            nn.Conv2d(in_channels * 3, 24, kernel_size=3, stride=2, padding=1, bias=False),
            nn.BatchNorm2d(24),
            nn.SiLU()
        )
        self.stage2 = nn.Sequential(
            nn.Conv2d(24, 48, kernel_size=3, stride=2, padding=1, bias=False),
            nn.BatchNorm2d(48),
            nn.SiLU(),
            nn.Dropout2d(p=0.10)
        )
        self.stage3 = nn.Sequential(
            nn.Conv2d(48, 96, kernel_size=3, stride=2, padding=1, bias=False),
            nn.BatchNorm2d(96),
            nn.SiLU(),
            nn.Dropout2d(p=0.15)
        )
        self.stage4 = nn.Sequential(
            nn.Conv2d(96, 144, kernel_size=3, stride=2, padding=1, bias=False),
            nn.BatchNorm2d(144),
            nn.SiLU(),
            nn.Dropout2d(p=0.20)
        )

        # 1D Spectral Profile Branch (preserves frequency register timbre across 128 Mel bins)
        self.spec1d = nn.Sequential(
            nn.Conv1d(4, 32, kernel_size=5, padding=2, bias=False),
            nn.BatchNorm1d(32),
            nn.SiLU(),
            nn.MaxPool1d(2),
            nn.Conv1d(32, 64, kernel_size=5, padding=2, bias=False),
            nn.BatchNorm1d(64),
            nn.SiLU(),
            nn.AdaptiveAvgPool1d(4),
            nn.Flatten()
        )

        # 1D Multi-Band Rhythm Branch (total, onset flux, bass 0:24, mid 24:72, high 72:128)
        self.rhy1d = nn.Sequential(
            nn.Conv1d(5, 32, kernel_size=7, padding=3, bias=False),
            nn.BatchNorm1d(32),
            nn.SiLU(),
            nn.MaxPool1d(2),
            nn.Conv1d(32, 64, kernel_size=5, padding=2, bias=False),
            nn.BatchNorm1d(64),
            nn.SiLU(),
            nn.AdaptiveAvgPool1d(2),
            nn.Flatten()
        )

        fused_dim = 144 * 4 * 2 + 64 * 4 + 64 * 2
        self.classifier = nn.Sequential(
            nn.LayerNorm(fused_dim),
            nn.Dropout(p=0.45),
            nn.Linear(fused_dim, 224, bias=False),
            nn.BatchNorm1d(224),
            nn.SiLU(),
            nn.Dropout(p=0.30),
            nn.Linear(224, num_classes)
        )

    def forward(self, x):
        dt = F.pad(x[:, :, :, 1:] - x[:, :, :, :-1], (1, 0))
        df = F.pad(x[:, :, 1:, :] - x[:, :, :-1, :], (0, 0, 1, 0))
        x3 = torch.cat([x, dt, df], dim=1)

        h = self.stage4(self.stage3(self.stage2(self.stage1(x3))))
        p_avg = F.adaptive_avg_pool2d(h, (4, 1)).flatten(1)
        p_max = F.adaptive_max_pool2d(h, (4, 1)).flatten(1)

        s = x[:, 0]
        sdt = dt[:, 0]
        spec_stats = torch.stack([s.mean(-1), s.std(-1), sdt.std(-1), s.amax(-1)], dim=1)
        rhy_stats = torch.stack([
            s.mean(1),
            sdt.abs().mean(1),
            s[:, :24, :].mean(1),
            s[:, 24:72, :].mean(1),
            s[:, 72:, :].mean(1)
        ], dim=1)

        fused = torch.cat([p_avg, p_max, self.spec1d(spec_stats), self.rhy1d(rhy_stats)], dim=1)
        return self.classifier(fused)

    def predict_proba(self, x):
        """Returns softmax probabilities across the 10 classes."""
        self.eval()
        with torch.no_grad():
            logits = self.forward(x)
            probabilities = F.softmax(logits, dim=1)
        return probabilities


def get_model(num_classes=10, pretrained_weights=None, device='cpu'):
    model = MusicGenreCNN(num_classes=num_classes)
    if pretrained_weights:
        state_dict = torch.load(pretrained_weights, map_location=device, weights_only=True)
        model.load_state_dict(state_dict)
    model.to(device)
    return model


if __name__ == "__main__":
    dummy = torch.randn(2, 1, 128, 130)
    model = MusicGenreCNN(num_classes=10)
    out = model(dummy)
    probs = model.predict_proba(dummy)
    print("Output shape:", out.shape)
    print("Probabilities shape:", probs.shape)
    total_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
    print(f"Total trainable parameters: {total_params:,}")

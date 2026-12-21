"""
GTZAN Dataset Loader with Leakage-Free Deterministic Track-Level Splitting & Caching
Ensures that all slices from any audio track reside exclusively in one split (Train, Val, or Test),
while deterministically shuffling tracks per genre (seed=42) so sub-styles and eras are fairly
represented across splits.
"""

import os
import sys
import numpy as np
import torch
from torch.utils.data import Dataset, DataLoader
import joblib

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from preprocessing.audio_processor import (
    AudioProcessor, GENRES, GENRE_TO_IDX, IDX_TO_GENRE
)

CACHE_FILE = os.path.join(os.path.dirname(__file__), "..", "dataset", "processed_data_cache.joblib")


class GenreDataset(Dataset):
    """PyTorch Dataset wrapping 2D Mel Spectrograms and genre class indices."""
    def __init__(self, features, labels, track_ids=None):
        self.features = torch.tensor(features, dtype=torch.float32).unsqueeze(1)
        self.labels = torch.tensor(labels, dtype=torch.long)
        self.track_ids = track_ids

    def __len__(self):
        return len(self.labels)

    def __getitem__(self, idx):
        return self.features[idx], self.labels[idx]


def _repartition_track_shuffled(data, train_ratio=0.70, val_ratio=0.15, seed=42):
    """
    Re-partitions cached track slices using deterministic seed=42 track-level stratified splitting.
    Guarantees zero slice leakage across splits while balancing styles across train/val/test.
    """
    X_all = np.concatenate([data["X_train"], data["X_val"], data["X_test"]], axis=0)
    y_all = np.concatenate([data["y_train"], data["y_val"], data["y_test"]], axis=0)
    t_all = list(data["tracks_train"]) + list(data["tracks_val"]) + list(data["tracks_test"])

    rng = np.random.RandomState(seed)
    train_x, train_y, train_t = [], [], []
    val_x, val_y, val_t = [], [], []
    test_x, test_y, test_t = [], [], []

    for g_idx in range(len(GENRES)):
        g_indices = [i for i, y in enumerate(y_all) if y == g_idx]
        unique_tracks = sorted(set(t_all[i] for i in g_indices))
        rng.shuffle(unique_tracks)

        n_total = len(unique_tracks)
        n_train = int(n_total * train_ratio)
        n_val = int(n_total * val_ratio)

        tr_set = set(unique_tracks[:n_train])
        va_set = set(unique_tracks[n_train:n_train + n_val])

        for idx in g_indices:
            trk = t_all[idx]
            if trk in tr_set:
                train_x.append(X_all[idx])
                train_y.append(g_idx)
                train_t.append(trk)
            elif trk in va_set:
                val_x.append(X_all[idx])
                val_y.append(g_idx)
                val_t.append(trk)
            else:
                test_x.append(X_all[idx])
                test_y.append(g_idx)
                test_t.append(trk)

    return {
        "X_train": np.array(train_x, dtype=np.float32),
        "y_train": np.array(train_y, dtype=np.int64),
        "tracks_train": train_t,
        "X_val": np.array(val_x, dtype=np.float32),
        "y_val": np.array(val_y, dtype=np.int64),
        "tracks_val": val_t,
        "X_test": np.array(test_x, dtype=np.float32),
        "y_test": np.array(test_y, dtype=np.int64),
        "tracks_test": test_t,
        "genres": GENRES,
        "genre_to_idx": GENRE_TO_IDX,
        "idx_to_genre": IDX_TO_GENRE,
        "split_version": "track_shuffled_v2_seed42"
    }


def prepare_dataset_splits(dataset_dir=None, train_ratio=0.70, val_ratio=0.15, test_ratio=0.15, force_reprocess=False):
    """
    Scans the GTZAN audio directory, performs deterministic shuffled track-level stratified splitting,
    extracts 3-second slices, and returns train, val, and test splits.
    """
    if dataset_dir is None:
        dataset_dir = os.path.join(os.path.dirname(__file__), "..", "dataset", "GTZAN", "genres_original")

    if not force_reprocess and os.path.exists(CACHE_FILE):
        print(f"Loading preprocessed features from cache: {CACHE_FILE}")
        cached_data = joblib.load(CACHE_FILE)
        if cached_data.get("split_version") != "track_shuffled_v2_seed42":
            print("Updating cached splits to deterministic seed=42 track-shuffled leakage-free partition...")
            cached_data = _repartition_track_shuffled(cached_data, train_ratio=train_ratio, val_ratio=val_ratio, seed=42)
            joblib.dump(cached_data, CACHE_FILE)
        return cached_data

    print(f"Extracting features from audio files in: {dataset_dir}")
    processor = AudioProcessor()
    rng = np.random.RandomState(42)

    train_features, train_labels, train_tracks = [], [], []
    val_features, val_labels, val_tracks = [], [], []
    test_features, test_labels, test_tracks = [], [], []
    corrupted_count = 0

    for genre in GENRES:
        genre_folder = os.path.join(dataset_dir, genre)
        if not os.path.exists(genre_folder):
            print(f"Warning: genre directory not found: {genre_folder}")
            continue

        wav_files = sorted([f for f in os.listdir(genre_folder) if f.endswith('.wav')])
        rng.shuffle(wav_files)
        genre_idx = GENRE_TO_IDX[genre]

        n_total = len(wav_files)
        n_train = int(n_total * train_ratio)
        n_val = int(n_total * val_ratio)

        train_files = wav_files[:n_train]
        val_files = wav_files[n_train:n_train + n_val]
        test_files = wav_files[n_train + n_val:]

        split_map = [
            (train_files, train_features, train_labels, train_tracks, "train"),
            (val_files, val_features, val_labels, val_tracks, "val"),
            (test_files, test_features, test_labels, test_tracks, "test")
        ]

        print(f"Processing genre '{genre}' ({n_total} tracks) -> {len(train_files)} train, {len(val_files)} val, {len(test_files)} test")

        for file_list, feat_list, label_list, track_list, _ in split_map:
            for fname in file_list:
                fpath = os.path.join(genre_folder, fname)
                try:
                    y, sr = processor.load_audio(fpath)
                    slices = processor.extract_slices_from_audio(y, sr=sr, num_slices=10)
                    for slc in slices:
                        feat_list.append(slc)
                        label_list.append(genre_idx)
                        track_list.append(fname)
                except Exception as e:
                    corrupted_count += 1
                    print(f"Skipping problematic file {fname}: {e}")

    data = {
        "X_train": np.array(train_features, dtype=np.float32),
        "y_train": np.array(train_labels, dtype=np.int64),
        "tracks_train": train_tracks,
        "X_val": np.array(val_features, dtype=np.float32),
        "y_val": np.array(val_labels, dtype=np.int64),
        "tracks_val": val_tracks,
        "X_test": np.array(test_features, dtype=np.float32),
        "y_test": np.array(test_labels, dtype=np.int64),
        "tracks_test": test_tracks,
        "genres": GENRES,
        "genre_to_idx": GENRE_TO_IDX,
        "idx_to_genre": IDX_TO_GENRE,
        "split_version": "track_shuffled_v2_seed42"
    }

    print("\nDataset extraction complete:")
    print(f"  Train: {len(data['X_train'])} slices from {len(set(data['tracks_train']))} tracks")
    print(f"  Val:   {len(data['X_val'])} slices from {len(set(data['tracks_val']))} tracks")
    print(f"  Test:  {len(data['X_test'])} slices from {len(set(data['tracks_test']))} tracks")
    if corrupted_count > 0:
        print(f"  Ignored corrupted files: {corrupted_count}")

    os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
    joblib.dump(data, CACHE_FILE)
    print(f"Saved dataset cache to: {CACHE_FILE}")

    return data


def get_dataloaders(batch_size=128, force_reprocess=False):
    """Returns PyTorch DataLoaders for Train, Validation, and Test."""
    data = prepare_dataset_splits(force_reprocess=force_reprocess)

    train_ds = GenreDataset(data["X_train"], data["y_train"], data["tracks_train"])
    val_ds = GenreDataset(data["X_val"], data["y_val"], data["tracks_val"])
    test_ds = GenreDataset(data["X_test"], data["y_test"], data["tracks_test"])

    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True, drop_last=True)
    val_loader = DataLoader(val_ds, batch_size=batch_size, shuffle=False)
    test_loader = DataLoader(test_ds, batch_size=batch_size, shuffle=False)

    return train_loader, val_loader, test_loader, data


if __name__ == "__main__":
    print("Pre-extracting and caching GTZAN dataset...")
    prepare_dataset_splits(force_reprocess=True)

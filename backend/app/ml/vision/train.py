"""Offline reproducible PyTorch transfer-learning training script for CivicSense Vision.

Usage (requires a properly licensed, manually curated dataset split into train/val/test):
    python -m app.ml.vision.train \
        --data-dir /path/to/verified_dataset \
        --arch mobilenet_v3_small \
        --epochs 10 \
        --batch-size 16 \
        --dataset-name "your-dataset-name-and-license" \
        --output-name vision_mobilenet_v1.pt
"""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import cast

import torch
import torch.nn as nn
from torch.utils.data import DataLoader

from app.ml.config import get_model_dir, set_global_seed
from app.ml.evaluation.metrics import compute_classification_metrics
from app.ml.vision.dataset import load_image_split, validate_dataset_layout
from app.ml.vision.model import VisionArch, build_vision_model
from app.ml.vision.preprocessing import get_training_transforms


def train_vision_classifier(
    *,
    data_dir: Path,
    arch: VisionArch = "mobilenet_v3_small",
    epochs: int = 10,
    batch_size: int = 16,
    learning_rate: float = 3e-4,
    seed: int = 42,
    dataset_name: str = "unspecified",
    output_name: str = "vision_classifier.pt",
    pretrained: bool = True,
) -> dict:
    """Train a transfer-learning CNN on a verified train/val/test dataset and save checkpoint."""
    if epochs < 1:
        raise ValueError("epochs must be at least 1.")
    set_global_seed(seed)
    layout = validate_dataset_layout(data_dir)
    train_tf, eval_tf = get_training_transforms()

    train_ds = load_image_split(data_dir / "train", train_tf)
    val_ds = load_image_split(data_dir / "val", eval_tf)
    test_ds = load_image_split(data_dir / "test", eval_tf)
    class_names = list(train_ds.classes)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = build_vision_model(arch=arch, num_classes=len(class_names), pretrained=pretrained).to(device)
    criterion = nn.CrossEntropyLoss()
    optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate)

    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True)
    val_loader = DataLoader(val_ds, batch_size=batch_size, shuffle=False)
    test_loader = DataLoader(test_ds, batch_size=batch_size, shuffle=False)

    best_val_acc = -1.0
    model_dir = get_model_dir()
    model_dir.mkdir(parents=True, exist_ok=True)
    ckpt_path = model_dir / output_name

    for epoch in range(1, epochs + 1):
        model.train()
        for inputs, targets in train_loader:
            inputs, targets = inputs.to(device), targets.to(device)
            optimizer.zero_grad()
            loss = criterion(model(inputs), targets)
            loss.backward()
            optimizer.step()

        model.eval()
        val_correct = 0
        val_total = 0
        with torch.no_grad():
            for inputs, targets in val_loader:
                inputs, targets = inputs.to(device), targets.to(device)
                preds = model(inputs).argmax(dim=1)
                val_correct += int((preds == targets).sum().item())
                val_total += int(targets.size(0))
        val_acc = val_correct / max(1, val_total)
        if val_acc > best_val_acc:
            best_val_acc = val_acc
            torch.save(
                {
                    "arch": arch,
                    "classes": class_names,
                    "state_dict": model.state_dict(),
                },
                ckpt_path,
            )

    # Evaluate best saved checkpoint on untouched test split.
    ckpt = torch.load(ckpt_path, map_location=device)
    model.load_state_dict(ckpt["state_dict"])
    model.eval()
    y_true: list[str] = []
    y_pred: list[str] = []
    with torch.no_grad():
        for inputs, targets in test_loader:
            inputs = inputs.to(device)
            preds = model(inputs).argmax(dim=1).cpu().tolist()
            y_true.extend(class_names[i] for i in targets.tolist())
            y_pred.extend(class_names[i] for i in preds)

    metrics = compute_classification_metrics(y_true, y_pred, labels=class_names)
    meta = {
        "component": "vision",
        "architecture": arch,
        "model_version": f"{arch}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}",
        "dataset_name": dataset_name,
        "split_counts": layout,
        "classes": class_names,
        "seed": seed,
        "epochs": epochs,
        "best_val_accuracy": round(best_val_acc, 4),
        "test_metrics": metrics,
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }
    Path(f"{ckpt_path}.meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def main() -> None:
    parser = argparse.ArgumentParser(description="Train CivicSense PyTorch vision classifier.")
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--arch", choices=["mobilenet_v3_small", "resnet18"], default="mobilenet_v3_small")
    parser.add_argument("--epochs", type=int, default=10)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--lr", type=float, default=3e-4)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--dataset-name", type=str, required=True)
    parser.add_argument("--output-name", type=str, default="vision_classifier.pt")
    parser.add_argument("--no-pretrained", action="store_true")
    args = parser.parse_args()

    meta = train_vision_classifier(
        data_dir=args.data_dir,
        arch=cast(VisionArch, args.arch),
        epochs=args.epochs,
        batch_size=args.batch_size,
        learning_rate=args.lr,
        seed=args.seed,
        dataset_name=args.dataset_name,
        output_name=args.output_name,
        pretrained=not args.no_pretrained,
    )
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()

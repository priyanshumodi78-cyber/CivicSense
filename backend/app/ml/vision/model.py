"""Lightweight PyTorch CNN architectures for transfer learning (MobileNetV3 / ResNet18)."""

from typing import Literal

import torch.nn as nn
from torchvision import models

from app.ml.config import CIVIC_CATEGORIES

VisionArch = Literal["mobilenet_v3_small", "resnet18"]


def build_vision_model(
    arch: VisionArch = "mobilenet_v3_small",
    *,
    num_classes: int = len(CIVIC_CATEGORIES),
    pretrained: bool = False,
) -> nn.Module:
    """Construct a transfer-learning-ready lightweight CNN classifier.

    Note: `pretrained=False` avoids unexpected runtime weight downloads in offline
    inference/testing. Pass `pretrained=True` explicitly during supervised training.
    """
    if arch == "mobilenet_v3_small":
        weights = models.MobileNet_V3_Small_Weights.DEFAULT if pretrained else None
        model = models.mobilenet_v3_small(weights=weights)
        last_layer = model.classifier[-1]
        if not isinstance(last_layer, nn.Linear):
            raise TypeError(
                f"Expected nn.Linear at MobileNetV3 classifier[-1], got {type(last_layer).__name__}."
            )
        model.classifier[-1] = nn.Linear(last_layer.in_features, num_classes)
        return model

    if arch == "resnet18":
        weights = models.ResNet18_Weights.DEFAULT if pretrained else None
        model = models.resnet18(weights=weights)
        fc_layer = model.fc
        if not isinstance(fc_layer, nn.Linear):
            raise TypeError(
                f"Expected nn.Linear at ResNet18 fc, got {type(fc_layer).__name__}."
            )
        model.fc = nn.Linear(fc_layer.in_features, num_classes)
        return model

    raise ValueError(f"Unsupported vision architecture: {arch!r}")

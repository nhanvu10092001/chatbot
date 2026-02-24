"""
Patch ultralytics to work with PyTorch 2.6+ weights_only security change

This module monkey-patches torch.load to disable weights_only by default.
Import this BEFORE using any YOLO models.

Usage:
    import yolo_torch_patch  # Import first
    from ultralytics import YOLOv10
    model = YOLOv10('model.pt')  # Works!
"""

import functools

import torch

_original_torch_load = torch.load


@functools.wraps(_original_torch_load)
def patched_torch_load(*args, **kwargs):
    """Patched torch.load that sets weights_only=False by default"""
    # Only override if not explicitly set
    if 'weights_only' not in kwargs:
        kwargs['weights_only'] = False
    return _original_torch_load(*args, **kwargs)


torch.load = patched_torch_load
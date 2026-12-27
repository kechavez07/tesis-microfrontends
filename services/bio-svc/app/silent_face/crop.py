"""Modified from src/generate_patches.py of Silent-Face-Anti-Spoofing. See NOTICE."""

import cv2
import numpy as np


def _new_box(src_w, src_h, bbox, scale):
    x, y, box_w, box_h = bbox
    scale = min((src_h - 1) / box_h, min((src_w - 1) / box_w, scale))

    new_width = box_w * scale
    new_height = box_h * scale
    center_x, center_y = box_w / 2 + x, box_h / 2 + y

    left = center_x - new_width / 2
    top = center_y - new_height / 2
    right = center_x + new_width / 2
    bottom = center_y + new_height / 2

    if left < 0:
        right -= left
        left = 0
    if top < 0:
        bottom -= top
        top = 0
    if right > src_w - 1:
        left -= right - src_w + 1
        right = src_w - 1
    if bottom > src_h - 1:
        top -= bottom - src_h + 1
        bottom = src_h - 1

    return int(left), int(top), int(right), int(bottom)


def crop(image: np.ndarray, bbox, scale: float, size: tuple[int, int]) -> np.ndarray:
    """The face box scaled around its centre, kept inside the image and resized to `size`."""
    src_h, src_w = image.shape[:2]
    left, top, right, bottom = _new_box(src_w, src_h, bbox, scale)
    return cv2.resize(image[top : bottom + 1, left : right + 1], size)

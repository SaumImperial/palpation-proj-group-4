"""Turning numbers into colours for the map overlays."""

from __future__ import annotations

import numpy as np

from .. import config

SKIN = np.array([236, 204, 182], float)


def rgb(hex_colour: str) -> tuple[int, int, int]:
    h = hex_colour.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _ramp(a: np.ndarray, low, high) -> np.ndarray:
    return np.asarray(low, float) + a[..., None] * (np.asarray(high, float) - np.asarray(low, float))


def recent_rgba(dwell: np.ndarray, full_at: float = 1.0) -> np.ndarray:
    """Yellow to red by seconds of recent contact; clear where untouched."""
    a = np.clip(dwell / full_at, 0, 1)
    out = np.zeros(dwell.shape + (4,), np.uint8)
    out[..., :3] = _ramp(a, (255, 225, 70), (215, 25, 28))
    out[..., 3] = np.where(dwell > 0, 120 + 110 * a, 0)
    return out


def coverage_rgba(dwell: np.ndarray, breast: np.ndarray, show_missed: bool, full_at: float = 1.5) -> np.ndarray:
    """Pale to dark green where examined; blue where a breast cell was missed."""
    a = np.clip(dwell / full_at, 0, 1)
    out = np.zeros(dwell.shape + (4,), np.uint8)
    out[..., :3] = _ramp(a, (186, 228, 179), (0, 109, 44))
    out[..., 3] = np.where(dwell > 0, 200, 0)
    if show_missed:
        missed = breast & ~(dwell > 0)
        out[missed] = (*rgb(config.MISSED_COLOUR), 150)
    return out


def hillshade(height: np.ndarray, x: np.ndarray, z: np.ndarray, body: np.ndarray | None) -> np.ndarray:
    """Skin-coloured shaded picture of the model surface, lit from the head end."""
    gx = np.gradient(height, x, axis=0)
    gz = np.gradient(height, z, axis=1)
    light = np.array([-0.55, 0.70, -0.45])
    light /= np.linalg.norm(light)
    shade = (-gx * light[0] + light[1] - gz * light[2]) / np.sqrt(gx ** 2 + 1 + gz ** 2)
    shade = np.clip(shade, 0, 1)
    out = np.zeros(height.shape + (4,), np.uint8)
    out[..., :3] = SKIN * (0.50 + 0.50 * shade[..., None])
    out[..., 3] = 255 if body is None else np.where(body, 255, 0)
    return out


def pad_rgba(rise: np.ndarray) -> np.ndarray:
    """Pale to dark purple by how far each pad sensor has risen; clear where it has not."""
    a = np.clip(rise / config.PAD_DISPLAY_MAX, 0, 1)
    out = np.zeros(rise.shape + (4,), np.uint8)
    out[..., :3] = _ramp(a, rgb(config.PAD_COLOURS[0]), rgb(config.PAD_COLOURS[1]))
    out[..., 3] = np.where(rise > 0, 110 + 130 * a, 0)
    return out

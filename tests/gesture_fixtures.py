"""Geometrically constructed hands, explicitly separate from accuracy datasets."""

from math import cos, sin

import numpy as np

from client.vision.hand_tracker import Landmark, TrackedHand


def hand(
    pose="fist", *, x=0.5, y=0.7, scale=0.12, label="Left", aspect=4 / 3, rotation=0.0, world=True
):
    points = np.zeros((21, 3), dtype=float)
    points[1:5] = [(-0.35, -0.1, 0), (-0.65, -0.3, 0), (-0.85, -0.45, 0), (-1.0, -0.6, 0)]
    for index, (px, py) in enumerate([(-0.45, -0.75), (-0.15, -0.95), (0.15, -0.9), (0.45, -0.7)]):
        mcp = 5 + index * 4
        points[mcp] = (px, py, 0)
        if pose == "palm" or (pose == "unknown" and index == 0):
            points[mcp + 1 : mcp + 4] = [(px, py - 0.4, 0), (px, py - 0.7, 0), (px, py - 1, 0)]
        else:
            points[mcp + 1 : mcp + 4] = [
                (px, py - 0.35, 0),
                (px, py - 0.30, -0.35),
                (px, py + 0.02, -0.4),
            ]
    matrix = np.array(
        [[cos(rotation), -sin(rotation), 0], [sin(rotation), cos(rotation), 0], [0, 0, 1]]
    )
    points = points @ matrix.T
    image = points * scale
    image[:, 0] = image[:, 0] / aspect + x
    image[:, 1] += y
    image[:, 2] /= aspect
    return TrackedHand(
        label,
        0.99,
        tuple(Landmark(*point) for point in image),
        tuple(Landmark(*(point * 0.05)) for point in points) if world else (),
    )

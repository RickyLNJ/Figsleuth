"""Split multi-panel figures at white gutters (recursive XY-cut) and roughly classify panels as photo vs. chart."""
from __future__ import annotations
from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class Panel:
    fig_id: int
    pid: int
    bbox: tuple          # (x, y, w, h) in figure coords
    image: np.ndarray    # RGB
    kind: str            # "photo" or "graphic"


def _cuts(blank: np.ndarray, min_gap: int):
    """blank: whether each row/column is all white. Returns non-white segments [(start, end)]."""
    segs, start, run = [], None, 0
    n = len(blank)
    i = 0
    while i < n:
        if not blank[i]:
            if start is None:
                start = i
            i += 1
            continue
        j = i
        while j < n and blank[j]:
            j += 1
        if start is not None and (j - i >= min_gap or j == n):
            segs.append((start, i))
            start = None
        elif start is not None:
            pass  # gap too narrow, do not cut
        i = j
    if start is not None:
        segs.append((start, n))
    return segs


def _xycut(white: np.ndarray, x0, y0, min_gap, min_side, depth=0, out=None):
    if out is None:
        out = []
    h, w = white.shape
    rows = white.all(axis=1)
    cols = white.all(axis=0)
    rsegs = _cuts(rows, min_gap)
    csegs = _cuts(cols, min_gap)
    if depth > 8 or (len(rsegs) <= 1 and len(csegs) <= 1):
        if rsegs and csegs:
            (r0, r1), (c0, c1) = rsegs[0], csegs[0]
            if r1 - r0 >= min_side and c1 - c0 >= min_side:
                out.append((x0 + c0, y0 + r0, c1 - c0, r1 - r0))
        return out
    if len(rsegs) > 1:
        for r0, r1 in rsegs:
            _xycut(white[r0:r1], x0, y0 + r0, min_gap, min_side, depth + 1, out)
    else:
        r0, r1 = rsegs[0] if rsegs else (0, h)
        for c0, c1 in csegs:
            _xycut(white[r0:r1, c0:c1], x0 + c0, y0 + r0, min_gap, min_side, depth + 1, out)
    return out


def classify(rgb: np.ndarray) -> str:
    """Charts/diagrams: mostly pure white, and the non-white parts are flat fills with almost no noise.
    Photos/blots/micrographs have sensor noise. Over-exposed white-background blots count as photos."""
    g = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    near_white = (g >= 248).mean()
    nw = g < 245
    if not nw.any():
        return "graphic"
    lap = np.abs(cv2.Laplacian(g.astype(np.float32), cv2.CV_32F))
    flat = float((lap[nw] <= 1).mean())   # share of perfectly flat non-white pixels: high for flat fills, low for noisy photos
    if near_white > 0.4 and flat >= 0.3:
        return "graphic"
    return "photo"


def split(fig_id: int, rgb: np.ndarray, white_thr: int = 245, min_gap: int = 3, min_side: int = 48) -> list[Panel]:
    g = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    white = g >= white_thr
    boxes = _xycut(white, 0, 0, min_gap, min_side)
    if not boxes:
        boxes = [(0, 0, rgb.shape[1], rgb.shape[0])]
    panels = []
    covered = np.zeros(g.shape, bool)
    for i, (x, y, w, h) in enumerate(boxes):
        crop = rgb[y:y + h, x:x + w]
        covered[y:y + h, x:x + w] = True
        panels.append(Panel(fig_id, i, (x, y, w, h), crop, classify(crop)))
    # panels with pure-white backgrounds get cut into thin strips and dropped; collect leftover content into one extra region
    content = ~white
    left = content & ~covered
    if left.sum() > max(1500, 0.01 * content.sum()):
        ys, xs = np.where(left)
        x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        if x1 - x0 >= min_side and y1 - y0 >= min_side:
            crop = rgb[y0:y1, x0:x1].copy()
            crop[covered[y0:y1, x0:x1]] = 255
            panels.append(Panel(fig_id, len(panels), (int(x0), int(y0), int(x1 - x0), int(y1 - y0)), crop, classify(crop)))
    return panels

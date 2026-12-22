"""Find duplicated / near-duplicated regions: SIFT keypoints + RANSAC similarity transform + correlation check after alignment.

Handles: exact copies, horizontal/vertical flips, rotation (any angle), scaling, cropping/partial overlap,
brightness/contrast changes, and clones inside one panel (copy-move).
"""
from __future__ import annotations
import math
from dataclasses import dataclass

import cv2
import numpy as np

MAX_SIDE = 1000
MIN_SIDE = 200


@dataclass
class Feat:
    gray: np.ndarray       # preprocessed grayscale image
    scale: float           # preprocessing scale (original coords = preprocessed coords / scale)
    kp: np.ndarray         # (N,2)
    desc: np.ndarray | None
    kp_f: np.ndarray       # keypoints on the mirrored image (mirrored coords)
    desc_f: np.ndarray | None


@dataclass
class Finding:
    a: tuple               # (panel_key, Nx2 points in original coords)
    b: tuple
    flipped: bool
    angle: float
    scale: float
    inliers: int
    ncc: float
    gain: float
    offset: float
    area_a: float          # share of panel A covered by the matched region
    area_b: float
    self_match: bool
    level: str = ""
    score: float = 0.0
    note: str = ""


_sift = None


def _get_sift():
    global _sift
    if _sift is None:
        _sift = cv2.SIFT_create(nfeatures=0, contrastThreshold=0.02)
    return _sift


def features(rgb: np.ndarray) -> Feat:
    g = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    h, w = g.shape
    s = 1.0
    if max(h, w) > MAX_SIDE:
        s = MAX_SIDE / max(h, w)
    elif min(h, w) < MIN_SIDE:
        s = min(MIN_SIDE / min(h, w), MAX_SIDE / max(h, w))
    if s != 1.0:
        g = cv2.resize(g, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    det = clahe.apply(g)
    sift = _get_sift()
    kp, d = sift.detectAndCompute(det, None)
    kpf, df = sift.detectAndCompute(cv2.flip(det, 1), None)
    arr = lambda ks: np.array([k.pt for k in ks], np.float32).reshape(-1, 2)
    return Feat(g, s, arr(kp), d, arr(kpf), df)


_bf = cv2.BFMatcher(cv2.NORM_L2)


def _ratio_matches(da, db, ratio=0.75):
    if da is None or db is None or len(da) < 2 or len(db) < 2:
        return []
    out = []
    for m in _bf.knnMatch(da, db, k=2):
        if len(m) == 2 and m[0].distance < ratio * m[1].distance:
            out.append((m[0].queryIdx, m[0].trainIdx))
    return out


def _self_matches(d, pts_a, pts_b, same_frame, min_dist, ratio=0.75):
    """Matching inside one panel. same_frame=True means pts_b is the same point set as pts_a (skip self-matches)."""
    if d[0] is None or d[1] is None or len(d[0]) < 3 or len(d[1]) < 3:
        return []
    out = []
    k = 3 if same_frame else 2
    for m in _bf.knnMatch(d[0], d[1], k=k):
        cand = [x for x in m if not (same_frame and x.trainIdx == x.queryIdx)]
        if len(cand) < 2:
            continue
        if cand[0].distance < ratio * cand[1].distance:
            i, j = cand[0].queryIdx, cand[0].trainIdx
            pa, pb = pts_a[i], pts_b[j]
            # a clone matches both ways; keep one direction (ordered by y, then x)
            if np.linalg.norm(pa - pb) >= min_dist and (pa[1], pa[0]) < (pb[1], pb[0]):
                out.append((i, j))
    return out


def _region_mask(shape, pts, pad=6):
    mask = np.zeros(shape, np.uint8)
    if len(pts) >= 3:
        hull = cv2.convexHull(pts.astype(np.float32)).astype(np.int32)
        cv2.fillConvexPoly(mask, hull, 1)
        if pad:
            mask = cv2.dilate(mask, np.ones((2 * pad + 1, 2 * pad + 1), np.uint8))
    return mask.astype(bool)


def _verify(ga, gb_src, M, pts_a):
    """Warp B into A's frame with M; compute correlation and brightness gain/offset inside the matched region."""
    h, w = ga.shape
    warped = cv2.warpAffine(gb_src, M, (w, h), flags=cv2.INTER_LINEAR, borderValue=0)
    valid = cv2.warpAffine(np.ones_like(gb_src), M, (w, h), flags=cv2.INTER_NEAREST, borderValue=0).astype(bool)
    valid = cv2.erode(valid.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    region = _region_mask(ga.shape, pts_a) & valid
    if region.sum() < 400:
        return 0.0, 1.0, 0.0, 0.0
    a = cv2.GaussianBlur(ga.astype(np.float32), (0, 0), 1.0)[region]
    b = cv2.GaussianBlur(warped.astype(np.float32), (0, 0), 1.0)[region]
    if a.std() < 2 or b.std() < 2:        # matched region is nearly flat; cannot judge
        return 0.0, 1.0, 0.0, region.mean()
    ncc = float(np.corrcoef(a, b)[0, 1])
    gain, offset = np.polyfit(b, a, 1)    # a ≈ gain*b + offset
    return ncc, float(gain), float(offset), float(region.mean())


def _estimate(src, dst):
    if len(src) < 6:
        return None, None
    M, inl = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=4.0,
                                         maxIters=5000, confidence=0.995)
    if M is None:
        return None, None
    return M, inl.ravel().astype(bool)


def _spread_ok(pts, shape, min_frac=0.004):
    if len(pts) < 3:
        return False
    hull = cv2.convexHull(pts.astype(np.float32))
    return cv2.contourArea(hull) >= min_frac * shape[0] * shape[1]


def compare(fa: Feat, fb: Feat, self_match: bool = False, min_inliers: int = 6, max_rounds: int = 4):
    """Return candidate duplicated regions between A and B (a pair can have several). self_match=True means A and B are the same panel."""
    out = []
    wb = fb.gray.shape[1]
    diag = math.hypot(*fa.gray.shape)
    for flipped in (False, True):
        pb_raw = fb.kp_f if flipped else fb.kp
        db = fb.desc_f if flipped else fb.desc
        # map B keypoints back to un-mirrored coords for distances and drawing
        pb_orig = pb_raw.copy()
        if flipped and len(pb_orig):
            pb_orig[:, 0] = wb - 1 - pb_orig[:, 0]
        if self_match:
            pairs = _self_matches((fa.desc, db), fa.kp, pb_orig, same_frame=not flipped,
                                  min_dist=max(20.0, 0.06 * diag))
        else:
            pairs = _ratio_matches(fa.desc, db)
        if len(pairs) < min_inliers:
            continue
        ia = np.array([p[0] for p in pairs])
        ib = np.array([p[1] for p in pairs])
        alive = np.ones(len(pairs), bool)
        gsrc = cv2.flip(fb.gray, 1) if flipped else fb.gray
        for _ in range(max_rounds):
            if alive.sum() < min_inliers:
                break
            idx = np.where(alive)[0]
            dst = fa.kp[ia[idx]]
            src = pb_raw[ib[idx]]
            M, inl = _estimate(src, dst)
            if M is None or inl.sum() < min_inliers:
                break
            # drop matches used by this region, then look for the next one
            used = idx[inl]
            pa_in, pb_in = dst[inl], pb_orig[ib[idx]][inl]
            ra = _region_mask(fa.gray.shape, pa_in, pad=4)
            ya = np.clip(fa.kp[ia].astype(int), 0, [fa.gray.shape[1] - 1, fa.gray.shape[0] - 1])
            alive[used] = False
            alive &= ~ra[ya[:, 1], ya[:, 0]]
            sc = math.hypot(M[0, 0], M[1, 0])
            if not (0.25 <= sc <= 4.0):
                continue
            ang_r = math.atan2(M[1, 0], M[0, 0])
            if self_match and not flipped and np.hypot(M[0, 2], M[1, 2]) < 0.04 * diag and abs(ang_r) < 0.05:
                continue
            if not (_spread_ok(pa_in, fa.gray.shape) and _spread_ok(pb_in, fb.gray.shape)):
                continue
            ncc, gain, off, area_a = _verify(fa.gray, gsrc, M, pa_in)
            area_b = _region_mask(fb.gray.shape, pb_in).mean()
            true_scale = sc * fb.scale / fa.scale
            out.append(Finding(a=(None, pa_in / fa.scale), b=(None, pb_in / fb.scale), flipped=flipped,
                               angle=math.degrees(ang_r), scale=true_scale, inliers=int(inl.sum()), ncc=ncc,
                               gain=gain, offset=off, area_a=area_a, area_b=float(area_b), self_match=self_match))
    return out


def grade(f: Finding):
    f.score = f.ncc + 0.002 * min(f.inliers, 100)
    if f.ncc >= 0.90 and f.inliers >= 15:
        f.level = "high"
    elif f.ncc >= 0.80 and f.inliers >= 10:
        f.level = "medium"
    elif f.ncc >= 0.65 and f.inliers >= 8:
        f.level = "low"
    else:
        f.level = ""
    return f


def describe(f: Finding) -> str:
    from .i18n import T
    parts = []
    a = f.angle
    if f.flipped:
        # horizontal mirror + 180° rotation = vertical flip
        if abs(abs(a) - 180) < 4:
            parts.append(T("vflip"))
            a = 0
        else:
            parts.append(T("mirror"))
    r = round(a / 90) * 90
    if abs(a) >= 4:
        if abs(a - r) < 4 and r % 360 != 0:
            parts.append(T("rot", a=int(r) % 360))
        else:
            parts.append(T("rot_approx", a=f"{a:.0f}"))
    if abs(f.scale - 1) > 0.08:
        parts.append(T("scale", s=f"{f.scale:.2f}"))
    if min(f.area_a, f.area_b) < 0.7 and not f.self_match:
        parts.append(T("partial"))
    if abs(f.gain - 1) > 0.12 or abs(f.offset) > 12:
        parts.append(T("contrast"))
    if f.self_match:
        parts.insert(0, T("clone"))
    if not parts:
        parts.append(T("near_exact"))
    return T("sep").join(parts)

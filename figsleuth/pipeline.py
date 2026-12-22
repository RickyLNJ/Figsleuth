"""Glue: extract images, split panels, compare, write the report."""
from __future__ import annotations
import os
import time

import numpy as np

from . import extract, panels as P, match as Mt, report
from .i18n import T


def _loc(fig, panel, nfig_panels):
    s = fig.name
    if panel.kind == "whole":
        return s + T("whole")
    if nfig_panels > 1:
        x, y, w, h = panel.bbox
        s += T("panel", n=panel.pid + 1, x=x, y=y, w=w, h=h)
    return s


def _centroid(it, side):
    return np.asarray(it["reg_" + side]).mean(axis=0)


def _inside(pts, reg, pad=15):
    pts = np.asarray(pts)
    lo, hi = np.asarray(reg).min(axis=0) - pad, np.asarray(reg).max(axis=0) + pad
    return ((pts >= lo) & (pts <= hi)).all(axis=1)


def _covered(it, k):
    """Whether both regions of `it` fall inside the regions of kept finding k (another view of the same duplication)."""
    for side in ("a", "b"):
        fig = it["fig_" + side]
        pts = it["reg_" + side]
        ok = np.zeros(len(pts), bool)
        for ks in ("a", "b"):
            if k["fig_" + ks] == fig:
                ok |= _inside(pts, k["reg_" + ks])
        if ok.mean() < 0.6:
            return False
    return True


def _dedupe(items):
    """The same duplication can be found panel-vs-panel and via the whole figure; keep the higher-ranked one."""
    kept = []
    for it in items:
        if it["fig_b"] is None or not any(_covered(it, k) for k in kept if k["fig_b"] is not None):
            kept.append(it)
    return kept


def run(input_path, images_dir=None, include_graphics=False, render_pages=False,
        min_level="low", report_path=None, quiet=False):
    t0 = time.time()
    figs = []
    if input_path and os.path.isdir(input_path):
        figs += extract.from_folder(input_path)
    elif input_path:
        figs += extract.from_pdf(input_path, render_pages=render_pages)
    if images_dir:
        figs += extract.from_folder(images_dir)

    all_panels, per_fig = [], {}
    for fi, fig in enumerate(figs):
        ps = P.split(fi, fig.image)
        per_fig[fi] = len(ps)
        all_panels += ps
    use = [p for p in all_panels if include_graphics or p.kind == "photo"]
    # the whole figure is also a comparison unit: a fallback when panel splitting fails (white backgrounds, no gutters).
    # chart panels are blanked first so same-template charts do not match each other.
    for fi, fig in enumerate(figs):
        if per_fig[fi] <= 1:
            continue
        img = fig.image.copy()
        if not include_graphics:
            for p in all_panels:
                if p.fig_id == fi and p.kind != "photo":
                    x, y, w, h = p.bbox
                    img[y:y + h, x:x + w] = 255
        h, w = img.shape[:2]
        use.append(P.Panel(fi, -1, (0, 0, w, h), img, "whole"))
    if not quiet:
        print(T("cli_found", f=len(figs), p=len(all_panels), c=len(use)))

    feats = [Mt.features(p.image) for p in use]
    findings = []
    n = len(use)
    for i in range(n):
        for f in Mt.compare(feats[i], feats[i], self_match=True):
            findings.append((i, i, f))
        for j in range(i + 1, n):
            for f in Mt.compare(feats[i], feats[j]):
                findings.append((i, j, f))

    order = {"high": 3, "medium": 2, "low": 1, "": 0}
    items = []
    for i, j, f in findings:
        Mt.grade(f)
        if order[f.level] < order[min_level]:
            continue
        pa, pb = use[i], use[j]
        if pa.kind == "whole" and pb.fig_id == pa.fig_id and i != j:
            continue  # a whole figure trivially matches its own panels; skip
        if pb.kind == "whole" and pa.fig_id == pb.fig_id and i != j:
            continue
        fa, fb = figs[pa.fig_id], figs[pb.fig_id]
        items.append(dict(
            finding=f, desc=Mt.describe(f), i=i, j=j,
            loc_a=_loc(fa, pa, per_fig[pa.fig_id]), loc_b=_loc(fb, pb, per_fig[pb.fig_id]),
            img_a=pa.image, img_b=pb.image, poly_a=f.a[1], poly_b=f.b[1],
            page_a=fa.page, page_b=fb.page, fig_a=pa.fig_id, fig_b=pb.fig_id,
            # regions in figure coords (used for evaluation)
            reg_a=f.a[1] + np.array(pa.bbox[:2]), reg_b=f.b[1] + np.array(pb.bbox[:2]),
        ))
    # the same image object placed more than once
    for fi, fig in enumerate(figs):
        for loc in fig.also_at:
            f = Mt.Finding(a=None, b=None, flipped=False, angle=0, scale=1, inliers=999, ncc=1.0,
                           gain=1, offset=0, area_a=1, area_b=1, self_match=False, level="high", score=3)
            h, w = fig.image.shape[:2]
            box = np.array([[0, 0], [w, 0], [w, h], [0, h]], float)
            items.append(dict(finding=f, desc=T("same_object"),
                              loc_a=fig.name, loc_b=loc, img_a=fig.image, img_b=fig.image,
                              poly_a=box, poly_b=box, page_a=fig.page, page_b=None,
                              fig_a=fi, fig_b=None, reg_a=box, reg_b=box))
    items.sort(key=lambda it: (it["finding"].self_match, -it["finding"].score))
    items = _dedupe(items)
    counts = {}
    for it in items:
        counts[it["finding"].level] = counts.get(it["finding"].level, 0) + 1
    meta = dict(input=os.path.basename(input_path or images_dir), figures=len(figs),
                panels=len(all_panels), compared=len(use),
                skipped_graphics=0 if include_graphics else len(all_panels) - len(use),
                counts=counts, seconds=time.time() - t0)
    if report_path:
        report.write(report_path, meta, items)
    return meta, items, figs, all_panels

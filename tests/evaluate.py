"""Run detection on synthetic manuscripts and score recall / false positives against the planted duplications.

Usage: python tests/evaluate.py SYN_DIR [--out results/eval.json]
"""
import argparse
import glob
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from figsleuth.pipeline import run  # noqa: E402


def inside_frac(pts, bbox, pad=10):
    x, y, w, h = bbox
    pts = np.asarray(pts)
    ok = (pts[:, 0] >= x - pad) & (pts[:, 0] <= x + w + pad) & (pts[:, 1] >= y - pad) & (pts[:, 1] <= y + h + pad)
    return ok.mean()


def hit(it, plant):
    a = (it["page_a"], it["reg_a"])
    b = (it["page_b"], it["reg_b"])
    s, d = plant["src"], plant["dst"]

    def m(side, ref):
        return side[0] == ref["page"] and inside_frac(side[1], ref["bbox"]) >= 0.6
    return (m(a, s) and m(b, d)) or (m(a, d) and m(b, s))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("syn")
    ap.add_argument("--out", default=None)
    ap.add_argument("--include-graphics", action="store_true")
    a = ap.parse_args()
    per_kind = {}
    fp = {"high": 0, "medium": 0, "low": 0}
    fp_files = {"high": 0, "medium": 0}
    clean_files, clean_flagged = 0, 0
    rows = []
    t0 = time.time()
    n_panels = 0
    fp_examples = []
    for pdf in sorted(glob.glob(os.path.join(a.syn, "ms*.pdf"))):
        gt = json.load(open(pdf.replace(".pdf", ".json")))["plants"]
        meta, items, figs, panels = run(pdf, include_graphics=a.include_graphics, quiet=True)
        n_panels += meta["panels"]
        found = [False] * len(gt)
        found_level = [None] * len(gt)
        file_fp = {"high": 0, "medium": 0, "low": 0}
        for it in items:
            lv = it["finding"].level
            matched = False
            for k, p in enumerate(gt):
                if hit(it, p):
                    matched = True
                    if lv in ("high", "medium"):
                        found[k] = True
                    if found_level[k] is None or lv == "high":
                        found_level[k] = lv
            if not matched:
                file_fp[lv] += 1
                if lv in ("high", "medium"):
                    fp_examples.append((os.path.basename(pdf), lv, round(it["finding"].ncc, 3), it["finding"].inliers, it["desc"], it["loc_a"], it["loc_b"]))
        for lv in fp:
            fp[lv] += file_fp[lv]
        for lv in fp_files:
            fp_files[lv] += file_fp[lv] > 0
        if not gt:
            clean_files += 1
            clean_flagged += (file_fp["high"] + file_fp["medium"]) > 0
        for k, p in enumerate(gt):
            d = per_kind.setdefault(p["kind"], [0, 0, 0])
            d[0] += 1
            d[1] += found[k]
            d[2] += found_level[k] == "low"
        rows.append(dict(file=os.path.basename(pdf), plants=len(gt), found=sum(found), fp=file_fp, seconds=round(meta["seconds"], 2)))
    tot = sum(v[0] for v in per_kind.values())
    got = sum(v[1] for v in per_kind.values())
    low_only = sum(v[2] for v in per_kind.values())
    res = dict(manuscripts=len(rows), panels=n_panels, plants=tot, detected_medium_or_high=got,
               recall=round(got / max(tot, 1), 3), only_low=low_only, per_kind=per_kind,
               false_positives=fp, files_with_fp=fp_files, clean_files=clean_files,
               clean_files_flagged=clean_flagged, seconds_total=round(time.time() - t0, 1),
               fp_examples=fp_examples, per_file=rows)
    print(json.dumps({k: v for k, v in res.items() if k != "per_file"}, ensure_ascii=False, indent=1))
    if a.out:
        json.dump(res, open(a.out, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()

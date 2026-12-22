# figsleuth

**Check your own manuscript for duplicated images before you submit — fully offline, free, open source.**

figsleuth finds places where the same pixels appear twice in a paper's figures: exact copies, mirrored or rotated panels, rescaled or cropped reuse, brightness/contrast-adjusted copies, and (partly) regions cloned inside one panel. It runs on your own computer and makes **no network calls**, so an unpublished manuscript never leaves your machine.

[中文说明](README.zh.md)

> Most image problems that journals catch are honest mistakes — the wrong panel pasted twice while assembling a figure. figsleuth is meant to catch those before a reviewer or a post-publication sleuth does.

## What it does and does not do

| | |
|---|---|
| ✅ | Duplications **within one manuscript** (across panels, across figures, and inside one panel) |
| ✅ | Flips, rotations (any angle), scaling, cropping/partial overlap, brightness/contrast changes |
| ✅ | Single-file HTML report: matched regions outlined side by side, page/panel location, transform, ranked by confidence |
| ❌ | Matching against **other published papers** (needs a large image database — that is what commercial services sell) |
| ❌ | Judging intent. A zoomed inset of the same sample or a legitimately reused control will also be flagged |

## Install

Python 3.10+.

```bash
pipx install git+https://github.com/RickyLNJ/figsleuth     # until it is on PyPI
# or, from a downloaded copy of this repository:
pip install .
```

## Use

```bash
figsleuth manuscript.pdf                      # writes figsleuth_report.html
figsleuth figures_folder/ -o report.html      # a folder of png/jpg/tif images
figsleuth manuscript.pdf --images raw/        # PDF plus the raw image files
figsleuth manuscript.pdf --lang zh            # Chinese report
```

| Option | Effect |
|---|---|
| `--include-graphics` | also compare bar charts / diagrams (skipped by default: same-template charts match each other) |
| `--render-pages` | also render each PDF page to an image, for figures stored as vector graphics |
| `--min-level medium` | show only medium and high findings |

Open the HTML report in any browser. Images are embedded, so the file can be sent to co-authors as is. Example: [`results/sample_report_en.html`](results/sample_report_en.html).

## How it works

1. Extract embedded bitmap images from the PDF (pypdf).
2. Split multi-panel figures at white gutters (recursive XY-cut). Whole figures are also compared, as a fallback when splitting fails (no gutters, white-background blots).
3. Compute SIFT keypoints for each panel and for its mirror image (so flips are caught).
4. Match every pair of panels — and each panel against itself — and fit a rotation + scale + translation with RANSAC.
5. Warp one region onto the other and compute the correlation inside the matched area. This rejects regions that merely look alike (two different blots with similar bands) and keeps regions that are the same pixels.

Charts and diagrams are detected (mostly white, flat fills, no sensor noise) and skipped by default.

## Accuracy — synthetic data, honestly reported

`tests/make_synthetic.py` generates labelled fake manuscripts: 2–4 figures each, 2–6 panels per figure (western-blot-style bands, fluorescence micrographs, histology, bar charts). Panels in one figure come from the "same experiment" (same layout, different content) to make hard negatives; 15% of figures have no gutters; all figures are JPEG-compressed inside the PDF.

On a set **not used for tuning** (seed 99: 40 manuscripts, 10 of them clean, 370 panels, 62 planted duplications):

| Planted duplication | Found (medium/high) |
|---|---|
| Exact copy | 6/6 |
| Horizontal flip | 6/6 |
| Vertical flip | 5/5 |
| Rotation 90° | 5/5 |
| Rotation 180° | 5/5 |
| Crop | 3/5 |
| Crop + enlarge | 5/5 |
| Brightness/contrast | 3/5 |
| Gamma | 4/5 |
| Shrink | 4/5 |
| Flip + crop + contrast | 3/5 |
| Small clone inside one panel | 0/5 |
| **Total** | **49/62 (79%)** |

- False positives at medium/high level: **0**. Clean manuscripts flagged: **0 of 10**. "Low" level (worth a quick look): 4 false positives.
- Two other sets: tuning set (seed 7) 53/60 (88%), held-out set (seed 2027) 51/62 (82%), both with 0 medium/high false positives.
- Speed: about 1 s for a manuscript with 3–4 figures; 34 s for 39 figures / 136 comparison units on a laptop CPU.
- Raw numbers: `results/eval_*.json`.

**These are synthetic results.** Real manuscripts are harder (real noise, screenshots, composites, text overlays). `tests/real/validate_real.py` runs the tool on PLOS ONE papers retracted for image duplication and on control papers; results will be added here.

## Known limitations

1. **Small clones are mostly missed** — one or two cells, or a few bands copied inside a panel: smooth content gives too few keypoints (0/5 in the synthetic test).
2. Heavy cropping or contrast changes on **low-texture** content (blurry bands, over-exposed blots) can be missed.
3. No comparison with other papers.
4. Figures stored as **vector graphics** are not extracted by default; `--render-pages` helps but is untested.
5. Charts are skipped by default.
6. Not handled: inverted images, local non-linear edits, AI-generated images.

## Privacy

The `figsleuth` package contains no networking code. You can check: `grep -rnE "urllib|requests|socket|http" figsleuth/` returns nothing. Only the optional validation script in `tests/real/` downloads papers.

## Dependencies and licence

figsleuth is released under the **Apache-2.0** licence. All runtime dependencies are permissively licensed:

| Package | Licence |
|---|---|
| numpy | BSD-3-Clause |
| opencv-python-headless | Apache-2.0 (SIFT patent expired in 2020) |
| pypdf | BSD-3-Clause |
| pypdfium2 | Apache-2.0 / BSD-3-Clause |
| Pillow | MIT-CMU |
| reportlab (tests only) | BSD |

PyMuPDF (AGPL) is deliberately not used.

## Reproduce the tests

```bash
pip install ".[dev]"
python tests/test_smoke.py
python tests/make_synthetic.py /tmp/syn --n 40 --clean 10 --seed 99
python tests/evaluate.py /tmp/syn
```

## Related work

Commercial services (Proofig, Imagetwin) check uploaded manuscripts and also match against published literature. Research code exists for image forensics and single-image copy-move detection, but we did not find a maintained, installable open-source tool that reads a manuscript PDF and checks all its panels against each other. Contributions and comparisons are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).

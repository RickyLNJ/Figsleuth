"""Generate synthetic manuscripts (PDF + ground-truth JSON) with planted image duplications. Testing only.

Usage: python tests/make_synthetic.py OUT_DIR [--n 40] [--seed 7]
"""
import argparse
import json
import os

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def _font(size):
    """DejaVu if present (Linux), else Pillow's built-in font, so tests also run on Windows/macOS."""
    for path in (FONT, "DejaVuSans.ttf", "Arial.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _noise(rng, h, w, sigma):
    return rng.normal(0, sigma, (h, w))


def blot(rng, w, h, layout=None):
    lanes = layout["lanes"] if layout else rng.integers(4, 11)
    rows = layout["rows"] if layout else rng.integers(1, 4)
    bg = rng.uniform(195, 225)
    img = np.full((h, w), bg) + np.linspace(0, rng.uniform(-15, 15), w)[None, :]
    lw = w / lanes
    for r in range(rows):
        cy = h * (r + 1) / (rows + 1) + rng.normal(0, 3)
        for L in range(lanes):
            if rng.random() < 0.12:
                continue
            cx = lw * (L + 0.5) + rng.normal(0, 1.5)
            band = np.zeros((h, w))
            ax = (lw * rng.uniform(0.32, 0.42), rng.uniform(3, 7))
            cv2.ellipse(band, (int(cx), int(cy)), (int(ax[0]), int(ax[1])), rng.normal(0, 2), 0, 360, 1, -1)
            band = cv2.GaussianBlur(band, (0, 0), rng.uniform(1.5, 3.5))
            img -= band * rng.uniform(40, 170)
    img = cv2.GaussianBlur(img, (0, 0), 0.8) + _noise(rng, h, w, rng.uniform(3, 7))
    g = np.clip(img, 0, 255).astype(np.uint8)
    return np.dstack([g, g, g])


def fluo(rng, w, h, layout=None):
    ch = layout["ch"] if layout else rng.integers(0, 4)
    n = layout["n"] if layout else rng.integers(12, 50)
    out = np.zeros((h, w, 3))
    colors = [(0, 1, 0), (1, 0, 0), (0, 0.4, 1), (1, 1, 1)]
    col = colors[ch]
    m = np.zeros((h, w))
    for _ in range(n):
        c = (int(rng.uniform(0, w)), int(rng.uniform(0, h)))
        ax = (int(rng.uniform(5, 18)), int(rng.uniform(5, 14)))
        cv2.ellipse(m, c, ax, rng.uniform(0, 180), 0, 360, rng.uniform(0.4, 1.0), -1)
    tex = cv2.GaussianBlur(rng.random((h, w)), (0, 0), 2)
    m = cv2.GaussianBlur(m, (0, 0), 2.0) * (0.6 + 0.8 * tex)
    for k in range(3):
        out[..., k] = m * col[k] * 230
    out += np.abs(_noise(rng, h, w, 4))[..., None]
    return np.clip(out, 0, 255).astype(np.uint8)


def histo(rng, w, h, layout=None):
    base = cv2.GaussianBlur(rng.random((h, w)), (0, 0), rng.uniform(3, 8))
    base = (base - base.min()) / (np.ptp(base) + 1e-6)
    img = np.zeros((h, w, 3))
    img[..., 0] = 235 - 50 * base
    img[..., 1] = 190 - 90 * base
    img[..., 2] = 210 - 50 * base
    nuc = np.zeros((h, w))
    for _ in range(int(rng.uniform(40, 120))):
        c = (int(rng.uniform(0, w)), int(rng.uniform(0, h)))
        cv2.ellipse(nuc, c, (int(rng.uniform(2, 6)), int(rng.uniform(2, 5))), rng.uniform(0, 180), 0, 360, 1, -1)
    nuc = cv2.GaussianBlur(nuc, (0, 0), 1.0)
    img -= nuc[..., None] * np.array([110, 140, 40])
    img += _noise(rng, h, w, 5)[..., None]
    return np.clip(img, 0, 255).astype(np.uint8)


def chart(rng, w, h, layout=None):
    im = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(im)
    f = _font(12)
    d.line([(40, 10), (40, h - 30), (w - 10, h - 30)], fill="black", width=2)
    k = int(rng.integers(2, 6))
    labels = ["Ctrl", "KO", "WT", "siRNA", "Drug", "Veh"]
    bw = (w - 60) / k
    for i in range(k):
        v = rng.uniform(0.2, 0.95)
        x0 = 50 + i * bw
        d.rectangle([x0, h - 30 - v * (h - 50), x0 + bw * 0.6, h - 30], fill=(60, 90, 160) if i % 2 else (180, 180, 180), outline="black")
        d.text((x0, h - 25), labels[i], fill="black", font=f)
    d.text((5, 5), "Relative level", fill="black", font=f)
    return np.array(im)


GENS = {"blot": blot, "fluo": fluo, "histo": histo, "chart": chart}


# ---------- planted transformations ----------
def t_contrast(rng, img):
    g = rng.choice([rng.uniform(0.6, 0.8), rng.uniform(1.2, 1.4)])
    return np.clip(img.astype(float) * g + rng.uniform(-15, 15), 0, 255).astype(np.uint8)


def t_gamma(rng, img):
    gm = rng.choice([0.7, 1.4])
    return np.clip(255 * (img / 255.0) ** gm, 0, 255).astype(np.uint8)


def crop_box(rng, img, lo=0.62, hi=0.8):
    h, w = img.shape[:2]
    cw, chh = int(w * rng.uniform(lo, hi)), int(h * rng.uniform(lo, hi))
    x, y = int(rng.uniform(0, w - cw)), int(rng.uniform(0, h - chh))
    return x, y, cw, chh


def transform(kind, rng, img):
    """Return (new image, region of the source used (x, y, w, h))."""
    h, w = img.shape[:2]
    full = (0, 0, w, h)
    if kind == "exact":
        return img.copy(), full
    if kind == "hflip":
        return img[:, ::-1].copy(), full
    if kind == "vflip":
        return img[::-1].copy(), full
    if kind == "rot90":
        return np.ascontiguousarray(np.rot90(img)), full
    if kind == "rot180":
        return img[::-1, ::-1].copy(), full
    if kind == "contrast":
        return t_contrast(rng, img), full
    if kind == "gamma":
        return t_gamma(rng, img), full
    if kind == "scale":
        s = rng.uniform(0.7, 0.85)
        return cv2.resize(img, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA), full
    if kind in ("crop", "crop_scale", "combo"):
        x, y, cw, chh = crop_box(rng, img)
        out = img[y:y + chh, x:x + cw].copy()
        if kind == "crop_scale":
            s = rng.uniform(1.25, 1.5)
            out = cv2.resize(out, (int(cw * s), int(chh * s)), interpolation=cv2.INTER_CUBIC)
        if kind == "combo":
            out = t_contrast(rng, out[:, ::-1].copy())
        return out, (x, y, cw, chh)
    raise ValueError(kind)


KINDS = ["exact", "hflip", "vflip", "rot90", "rot180", "crop", "crop_scale", "contrast", "gamma", "scale", "combo", "clone"]


def compose(panels, rng, gutter):
    """panels: one list per row. Returns (figure, bbox of every panel)."""
    f = _font(12)
    lab_h = 20 if gutter else 0
    rows_h = [max(p.shape[0] for p in row) for row in panels]
    rows_w = [sum(p.shape[1] for p in row) + gutter * (len(row) - 1) for row in panels]
    W = max(rows_w) + 20
    H = sum(rows_h) + lab_h * len(panels) + gutter * (len(panels) - 1) + 20
    canvas_ = np.full((H, W, 3), 255, np.uint8)
    pil_labels = []
    boxes = []
    y = 10
    letter_i = 0
    for row, rh in zip(panels, rows_h):
        x = 10
        y += lab_h
        rb = []
        for p in row:
            ph, pw = p.shape[:2]
            canvas_[y:y + ph, x:x + pw] = p
            rb.append((x, y, pw, ph))
            if gutter:
                pil_labels.append((x, y - 16, "ABCDEFGHIJKLMNOP"[letter_i]))
            letter_i += 1
            x += pw + gutter
        boxes.append(rb)
        y += rh + gutter
    im = Image.fromarray(canvas_)
    d = ImageDraw.Draw(im)
    for x, yy, t in pil_labels:
        d.text((x, yy), t, fill="black", font=f)
    return np.array(im), boxes


def make_one(idx, out_dir, rng, plant_kinds):
    n_figs = int(rng.integers(2, 5))
    figs = []  # per figure: dict(rows=[[panel arrays]], kinds, gutter)
    for fi in range(n_figs):
        r, c = int(rng.integers(1, 3)), int(rng.integers(2, 4))
        gutter = 0 if rng.random() < 0.15 else int(rng.integers(8, 16))
        pw, ph = int(rng.integers(200, 300)), int(rng.integers(160, 260))
        exp_kind = rng.choice(["blot", "fluo", "histo", "chart"], p=[0.32, 0.28, 0.25, 0.15])
        layout = None
        if exp_kind == "blot":
            layout = {"lanes": int(rng.integers(4, 11)), "rows": int(rng.integers(1, 4))}
        elif exp_kind == "fluo":
            layout = {"ch": int(rng.integers(0, 4)), "n": int(rng.integers(12, 50))}
        rows, kinds = [], []
        for _ in range(r):
            row, kr = [], []
            for _ in range(c):
                # panels in one figure come from the "same experiment": same layout, different content -> hard negatives
                k = exp_kind if rng.random() < 0.75 else rng.choice(["blot", "fluo", "histo"])
                row.append(GENS[k](rng, pw, ph, layout if k == exp_kind else None))
                kr.append(k)
            rows.append(row)
            kinds.append(kr)
        figs.append(dict(rows=rows, kinds=kinds, gutter=gutter))

    slots = [(fi, ri, ci) for fi, f in enumerate(figs) for ri, row in enumerate(f["rows"]) for ci in range(len(row))]
    photo = [s for s in slots if figs[s[0]]["kinds"][s[1]][s[2]] != "chart"]
    used = set()
    plants = []
    for kind in plant_kinds:
        free = [s for s in photo if s not in used]
        if len(free) < 2:
            break
        src = free[int(rng.integers(len(free)))]
        used.add(src)
        fs, rs, cs = src
        img = figs[fs]["rows"][rs][cs]
        if kind == "clone":
            h, w = img.shape[:2]
            pw_, ph_ = int(w * rng.uniform(0.25, 0.35)), int(h * rng.uniform(0.25, 0.35))
            # clone a region with content (bands, cells); copying blank background onto background is invisible and meaningless
            gray = img.mean(axis=2)
            best = None
            for _ in range(200):
                x1, y1 = int(rng.uniform(0, w - pw_)), int(rng.uniform(0, h - ph_))
                x2, y2 = int(rng.uniform(0, w - pw_)), int(rng.uniform(0, h - ph_))
                if abs(x1 - x2) <= pw_ and abs(y1 - y2) <= ph_:
                    continue
                sc = gray[y1:y1 + ph_, x1:x1 + pw_].std()
                if best is None or sc > best[0]:
                    best = (sc, x1, y1, x2, y2)
            _, x1, y1, x2, y2 = best
            img = img.copy()
            img[y2:y2 + ph_, x2:x2 + pw_] = img[y1:y1 + ph_, x1:x1 + pw_]
            figs[fs]["rows"][rs][cs] = img
            plants.append(dict(kind=kind, src=dict(slot=src, sub=(x1, y1, pw_, ph_)), dst=dict(slot=src, sub=(x2, y2, pw_, ph_))))
            continue
        free = [s for s in photo if s not in used]
        dst = free[int(rng.integers(len(free)))]
        used.add(dst)
        new, sub = transform(kind, rng, img)
        fd, rd, cd = dst
        figs[fd]["rows"][rd][cd] = new
        figs[fd]["kinds"][rd][cd] = "planted"
        plants.append(dict(kind=kind, src=dict(slot=src, sub=sub), dst=dict(slot=dst, sub=None)))

    # lay out, save as JPEG, write the PDF
    pdf_path = os.path.join(out_dir, f"ms{idx:02d}.pdf")
    c = canvas.Canvas(pdf_path, pagesize=letter)
    fig_boxes = []
    for fi, f in enumerate(figs):
        img, boxes = compose(f["rows"], rng, f["gutter"])
        fig_boxes.append(boxes)
        jp = os.path.join(out_dir, f"_tmp_{idx}_{fi}.jpg")
        Image.fromarray(img).save(jp, quality=int(rng.integers(85, 93)))
        c.setFont("Helvetica", 10)
        y = 750
        for line in range(6):
            c.drawString(60, y, f"Results paragraph {line + 1}. Representative images are shown in Figure {fi + 1}; n = {int(rng.integers(3, 9))}.")
            y -= 14
        W, H = img.shape[1], img.shape[0]
        sc = min(480 / W, 520 / H)
        c.drawImage(jp, 60, 140 + (520 - H * sc), W * sc, H * sc)
        c.drawString(60, 120, f"Figure {fi + 1}. Synthetic figure for testing.")
        c.showPage()
        os.remove(jp)
    c.save()

    def to_fig_coords(slot, sub):
        fi, ri, ci = slot
        x, y, w, h = fig_boxes[fi][ri][ci]
        if sub is None:
            return dict(page=fi + 1, bbox=[x, y, w, h])
        sx, sy, sw, sh = sub
        return dict(page=fi + 1, bbox=[x + sx, y + sy, sw, sh])

    gt = [dict(kind=p["kind"], src=to_fig_coords(p["src"]["slot"], p["src"]["sub"]),
               dst=to_fig_coords(p["dst"]["slot"], p["dst"]["sub"])) for p in plants]
    with open(pdf_path.replace(".pdf", ".json"), "w") as fh:
        json.dump(dict(file=os.path.basename(pdf_path), plants=gt), fh, indent=1)
    return gt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--clean", type=int, default=10)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    rng = np.random.default_rng(a.seed)
    ki = 0
    total = 0
    for i in range(a.n):
        if i < a.n - a.clean:
            k = int(rng.integers(1, 4))
            kinds = [KINDS[(ki + j) % len(KINDS)] for j in range(k)]
            ki += k
        else:
            kinds = []
        total += len(make_one(i + 1, a.out, rng, kinds))
    print(f"Generated {a.n} manuscripts with {total} planted duplications -> {a.out}")


if __name__ == "__main__":
    main()

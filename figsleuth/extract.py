"""Get images out of a PDF or an image folder. Uses pypdf / pypdfium2 (permissive licenses); no network."""
from __future__ import annotations
import hashlib
import os
from dataclasses import dataclass, field

import numpy as np
from PIL import Image

from .i18n import T

IMG_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}


@dataclass
class Figure:
    source: str          # file name
    page: int | None     # PDF page (1-based); None for image folders
    index: int           # image number on the page
    name: str            # display name
    image: np.ndarray    # RGB uint8
    digest: str = ""
    also_at: list = field(default_factory=list)  # other places the same image object appears


def _to_rgb(pil: Image.Image) -> np.ndarray:
    if pil.mode in ("RGBA", "LA", "P"):
        pil = pil.convert("RGBA")
        bg = Image.new("RGBA", pil.size, (255, 255, 255, 255))
        pil = Image.alpha_composite(bg, pil)
    if pil.mode == "I;16" or pil.mode == "I":
        arr = np.array(pil).astype(np.float64)
        arr = (255 * (arr - arr.min()) / max(1, np.ptp(arr))).astype(np.uint8)
        pil = Image.fromarray(arr)
    return np.array(pil.convert("RGB"))


def from_pdf(path: str, min_side: int = 80, render_pages: bool = False, dpi: int = 150) -> list[Figure]:
    from pypdf import PdfReader
    reader = PdfReader(path)
    figs: list[Figure] = []
    seen: dict[str, Figure] = {}
    base = os.path.basename(path)
    for pi, page in enumerate(reader.pages, start=1):
        try:
            images = list(page.images)
        except Exception:
            images = []
        k = 0
        for im in images:
            try:
                arr = _to_rgb(im.image)
            except Exception:
                continue
            if min(arr.shape[:2]) < min_side:
                continue
            k += 1
            digest = hashlib.sha1(arr.tobytes()).hexdigest()
            loc = T("page_fig", page=pi, idx=k)
            if digest in seen:          # same image placed twice (Word de-duplicates identical images)
                seen[digest].also_at.append(loc)
                continue
            f = Figure(base, pi, k, loc, arr, digest)
            seen[digest] = f
            figs.append(f)
    if render_pages:
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(path)
        for pi in range(len(doc)):
            pil = doc[pi].render(scale=dpi / 72).to_pil()
            figs.append(Figure(base, pi + 1, 0, T("page_render", page=pi + 1), _to_rgb(pil)))
    return figs


def from_folder(folder: str, min_side: int = 80) -> list[Figure]:
    figs = []
    for i, fn in enumerate(sorted(os.listdir(folder)), start=1):
        if os.path.splitext(fn)[1].lower() not in IMG_EXT:
            continue
        try:
            pil = Image.open(os.path.join(folder, fn))
            pil.seek(0)
            arr = _to_rgb(pil)
        except Exception:
            continue
        if min(arr.shape[:2]) < min_side:
            continue
        figs.append(Figure(fn, None, i, fn, arr, hashlib.sha1(arr.tobytes()).hexdigest()))
    return figs

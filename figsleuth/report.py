"""Write a single-file HTML report (images embedded as base64; opens offline and can be sent to co-authors)."""
from __future__ import annotations
import base64
import html
import time

import cv2
import numpy as np

from . import i18n
from .i18n import T

LEVEL_COLOR = {"high": "#c62828", "medium": "#ef6c00", "low": "#757575"}


def _b64(rgb, max_w=420):
    h, w = rgb.shape[:2]
    if w > max_w:
        rgb = cv2.resize(rgb, (max_w, round(h * max_w / w)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".png", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
    return base64.b64encode(buf.tobytes()).decode()


def _draw(rgb, poly, color=(230, 30, 30)):
    img = rgb.copy()
    t = max(2, round(max(img.shape[:2]) / 250))
    if poly is not None and len(poly) >= 3:
        hull = cv2.convexHull(poly.astype(np.float32)).astype(np.int32)
        overlay = img.copy()
        cv2.fillConvexPoly(overlay, hull, color)
        img = cv2.addWeighted(overlay, 0.18, img, 0.82, 0)
        cv2.polylines(img, [hull], True, color, t)
    return img


def write(path, meta, items):
    """items: [dict(finding, desc, loc_a, loc_b, img_a, img_b, poly_a, poly_b)]"""
    rows = []
    for n, it in enumerate(items, start=1):
        f = it["finding"]
        a = _b64(_draw(it["img_a"], it["poly_a"]))
        b = _b64(_draw(it["img_b"], it["poly_b"]))
        lv = f.level
        nums = T("nums", ncc=f.ncc, inl=f.inliers, ang=f.angle, sc=f.scale, g=f.gain, o=f.offset)
        rows.append(f"""
<div class="card">
  <div class="head"><span class="lv" style="background:{LEVEL_COLOR[lv]}">{T('suspicion')}: {T('lv_' + lv)}</span>
  <b>#{n}</b> {html.escape(it['desc'])}</div>
  <div class="loc">{html.escape(it['loc_a'])} &nbsp;⟷&nbsp; {html.escape(it['loc_b'])}</div>
  <div class="pair"><figure><img src="data:image/png;base64,{a}"><figcaption>{html.escape(it['loc_a'])}</figcaption></figure>
  <figure><img src="data:image/png;base64,{b}"><figcaption>{html.escape(it['loc_b'])}</figcaption></figure></div>
  <div class="num">{nums}</div>
</div>""")
    body = "\n".join(rows) if rows else f'<p class="ok">{T("none")}</p>'
    extra = f"<li>{T('skipped', n=meta['skipped_graphics'])}</li>" if meta.get("skipped_graphics") else ""
    c = meta["counts"]
    doc = f"""<!doctype html><html lang="{i18n.LANG}"><meta charset="utf-8">
<title>{T('title')} · {html.escape(meta['input'])}</title>
<style>
body{{font-family:-apple-system,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;max-width:960px;margin:24px auto;padding:0 16px;color:#222}}
h1{{font-size:22px}} .sum{{background:#f5f5f5;padding:12px 16px;border-radius:8px}}
.card{{border:1px solid #ddd;border-radius:8px;padding:12px;margin:16px 0}}
.head{{font-size:15px;margin-bottom:4px}} .lv{{color:#fff;padding:2px 8px;border-radius:4px;margin-right:8px;font-size:13px}}
.loc{{color:#555;font-size:13px;margin-bottom:8px}} .pair{{display:flex;gap:12px;flex-wrap:wrap}}
figure{{margin:0;flex:1;min-width:260px}} img{{max-width:100%;border:1px solid #eee}}
figcaption{{font-size:12px;color:#666}} .num{{font-size:12px;color:#888;margin-top:6px}} .ok{{color:#2e7d32}}
.note{{font-size:12px;color:#777;margin-top:24px}}
</style>
<h1>{T('title')}</h1>
<div class="sum"><ul>
<li>{T('file')}: {html.escape(meta['input'])}</li>
<li>{T('counts1', f=meta['figures'], p=meta['panels'], c=meta['compared'])}</li>
{extra}
<li>{T('counts2', h=c.get('high', 0), m=c.get('medium', 0), l=c.get('low', 0))}</li>
<li>{T('time', s=meta['seconds'])}</li>
<li>{T('generated', t=time.strftime('%Y-%m-%d %H:%M'))}</li></ul></div>
{body}
<p class="note">{T('note')}</p>
</html>"""
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(doc)

"""Validate figsleuth on real papers: PLOS ONE articles retracted for image duplication vs. control articles.

This script (not figsleuth itself) needs internet to download open-access PDFs from journals.plos.org.
figsleuth then runs fully offline on the downloaded files.

Usage:
    python tests/real/validate_real.py --out real_run           # download 40 retracted + 40 controls, run, summarize
    python tests/real/validate_real.py --out real_run --n-controls 0
    python tests/real/validate_real.py --out real_run --pdf-dir my_pdfs   # use PDFs you already downloaded

Outputs in --out: results.csv (one row per paper), summary.json, and an HTML report per paper in reports/.

How to read the numbers honestly:
  * "Duplication of/in Image" in the Retraction Watch database covers both duplications inside the paper (what
    figsleuth looks for) and reuse of images from other papers (which figsleuth cannot see). So the share of
    retracted papers flagged is a LOWER bound on within-paper recall.
  * Some control papers may contain real, never-reported duplications. Open the reports before calling a flag a
    false positive.
"""
import argparse
import csv
import json
import os
import random
import re
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)

from figsleuth import i18n  # noqa: E402
from figsleuth.pipeline import run  # noqa: E402

UA = "figsleuth-validation/0.1 (research tool; https://github.com/RickyLNJ/figsleuth)"
PDF_URL = "https://journals.plos.org/plosone/article/file?id={doi}&type=printable"
SEARCH_URL = "https://api.plos.org/search"


def safe(doi):
    return re.sub(r"[^A-Za-z0-9._-]", "_", doi)


def fetch(url, path, tries=3):
    if os.path.exists(path) and os.path.getsize(path) > 10000:
        return True
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
            if not data.startswith(b"%PDF"):
                return False
            with open(path, "wb") as fh:
                fh.write(data)
            return True
        except Exception as e:  # noqa: BLE001
            print(f"  retry {k + 1}: {e}")
            time.sleep(3 * (k + 1))
    return False


def control_dois(n, exclude, seed=1):
    """Random PLOS ONE research articles mentioning western blots, 2012-2020, not in the retraction list."""
    params = {
        "q": 'everything:"western blot"',
        "fq": "journal_key:PLoSONE AND doc_type:full AND article_type:\"Research Article\" "
              "AND publication_date:[2012-01-01T00:00:00Z TO 2020-12-31T23:59:59Z]",
        "fl": "id", "rows": 500, "wt": "json",
    }
    url = SEARCH_URL + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        docs = json.load(r)["response"]["docs"]
    ids = [d["id"] for d in docs if d["id"].lower() not in exclude]
    random.Random(seed).shuffle(ids)
    return ids[:n]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="real_run")
    ap.add_argument("--n-controls", type=int, default=40)
    ap.add_argument("--pdf-dir", help="folder with already-downloaded PDFs named like 10.1371_journal.pone.0123456.pdf")
    ap.add_argument("--lang", default="en")
    a = ap.parse_args()
    i18n.set_lang(a.lang)
    os.makedirs(os.path.join(a.out, "pdf"), exist_ok=True)
    os.makedirs(os.path.join(a.out, "reports"), exist_ok=True)

    retracted = list(csv.DictReader(open(os.path.join(HERE, "retracted_plos_image_dup.csv"))))
    exclude = set(open(os.path.join(HERE, "plos_retracted_or_flagged_all.txt")).read().split())
    papers = [("retracted", r["doi"]) for r in retracted]
    if a.n_controls and not a.pdf_dir:
        try:
            papers += [("control", d) for d in control_dois(a.n_controls, exclude)]
        except Exception as e:  # noqa: BLE001
            print(f"Could not get control DOIs from the PLOS search API ({e}); running retracted papers only.")
    if a.pdf_dir:
        for fn in sorted(os.listdir(a.pdf_dir)):
            if fn.endswith(".pdf"):
                doi = fn[:-4].replace("_", "/", 1).replace("_", ".")
                grp = "retracted" if doi.lower() in {d.lower() for _, d in papers} else "control"
                papers.append((grp, "file:" + os.path.join(a.pdf_dir, fn)))
        papers = [p for p in papers if p[1].startswith("file:")]

    rows = []
    for grp, doi in papers:
        if doi.startswith("file:"):
            path = doi[5:]
            doi = os.path.basename(path)[:-4]
        else:
            path = os.path.join(a.out, "pdf", safe(doi) + ".pdf")
            print(f"[{grp}] {doi}")
            if not fetch(PDF_URL.format(doi=doi), path):
                rows.append(dict(group=grp, doi=doi, status="download_failed"))
                continue
            time.sleep(1.0)  # be polite to the server
        try:
            rep = os.path.join(a.out, "reports", safe(doi) + ".html")
            meta, items, *_ = run(path, report_path=rep, quiet=True)
            c = meta["counts"]
            rows.append(dict(group=grp, doi=doi, status="ok", figures=meta["figures"], panels=meta["panels"],
                             high=c.get("high", 0), medium=c.get("medium", 0), low=c.get("low", 0),
                             seconds=round(meta["seconds"], 1), report=rep))
        except Exception as e:  # noqa: BLE001
            rows.append(dict(group=grp, doi=doi, status=f"error: {e}"))

    keys = ["group", "doi", "status", "figures", "panels", "high", "medium", "low", "seconds", "report"]
    with open(os.path.join(a.out, "results.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in keys})

    summ = {}
    for grp in ("retracted", "control"):
        ok = [r for r in rows if r["group"] == grp and r["status"] == "ok"]
        noimg = [r for r in ok if r["figures"] == 0]
        usable = [r for r in ok if r["figures"] > 0]
        flagged = [r for r in usable if r["high"] + r["medium"] > 0]
        flagged_high = [r for r in usable if r["high"] > 0]
        summ[grp] = dict(papers=len([r for r in rows if r["group"] == grp]), analysed=len(usable),
                         no_bitmap_figures=len(noimg),
                         flagged_medium_or_high=len(flagged), flagged_high=len(flagged_high),
                         share_flagged=round(len(flagged) / max(1, len(usable)), 3))
    json.dump(summ, open(os.path.join(a.out, "summary.json"), "w"), indent=1)
    print(json.dumps(summ, indent=1))
    print(f"Per-paper results: {os.path.join(a.out, 'results.csv')}; open the HTML reports to check each flag.")


if __name__ == "__main__":
    main()

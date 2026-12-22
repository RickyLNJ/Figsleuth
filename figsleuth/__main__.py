import argparse
import locale
import os
import sys

from . import __version__, i18n
from .i18n import T


def _default_lang():
    for v in (os.environ.get("FIGSLEUTH_LANG"), os.environ.get("LANG"), (locale.getlocale()[0] or "")):
        if v:
            return "zh" if v.lower().startswith("zh") else "en"
    return "en"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="figsleuth",
                                 description="Offline figure-duplication self-check for manuscripts. Nothing is uploaded.")
    ap.add_argument("input", help="manuscript PDF, or a folder of images (png/jpg/tif)")
    ap.add_argument("--images", help="an extra folder of images to check together (e.g. raw figures)")
    ap.add_argument("-o", "--output", default="figsleuth_report.html", help="report path (HTML)")
    ap.add_argument("--include-graphics", action="store_true",
                    help="also compare chart/diagram panels (skipped by default: same-template charts collide)")
    ap.add_argument("--render-pages", action="store_true",
                    help="render every PDF page to an image too (when figures are vector graphics)")
    ap.add_argument("--min-level", choices=["low", "medium", "high"], default="low", help="lowest level shown in the report")
    ap.add_argument("--lang", choices=["en", "zh"], default=None, help="report language (default: from system locale)")
    ap.add_argument("--version", action="version", version=f"figsleuth {__version__}")
    a = ap.parse_args(argv)
    i18n.set_lang(a.lang or _default_lang())
    from .pipeline import run
    meta, items, *_ = run(a.input, a.images, a.include_graphics, a.render_pages, a.min_level, a.output)
    c = meta["counts"]
    print(T("cli_done", h=c.get("high", 0), m=c.get("medium", 0), l=c.get("low", 0), s=meta["seconds"]))
    print(T("cli_report", p=a.output))
    if meta["figures"] == 0:
        print(T("cli_novec"), file=sys.stderr)


if __name__ == "__main__":
    main()

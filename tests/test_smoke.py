"""Smoke test: generate a few manuscripts, check planted duplications are found and clean ones are not flagged. Run with pytest or directly."""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def test_smoke():
    from figsleuth.pipeline import run
    with tempfile.TemporaryDirectory() as d:
        subprocess.check_call([sys.executable, os.path.join(ROOT, "tests", "make_synthetic.py"), d, "--n", "4", "--clean", "1", "--seed", "11"])
        for fn in sorted(os.listdir(d)):
            if not fn.endswith(".pdf"):
                continue
            gt = json.load(open(os.path.join(d, fn.replace(".pdf", ".json"))))["plants"]
            meta, items, *_ = run(os.path.join(d, fn), quiet=True)
            strong = [it for it in items if it["finding"].level in ("high", "medium")]
            if not gt:
                assert not strong, f"{fn}: clean manuscript should not be flagged"
            elif any(p["kind"] != "clone" for p in gt):
                assert strong, f"{fn}: should find at least one duplication"


if __name__ == "__main__":
    test_smoke()
    print("ok")

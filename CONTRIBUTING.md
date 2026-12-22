# Contributing to figsleuth

Thanks for helping. The most useful contributions right now:

1. **Missed duplications** (false negatives) and **false alarms** (false positives). Please open an issue with the report HTML or a screenshot. Only share images you are allowed to share; for unpublished work, a cropped screenshot of the two regions is enough.
2. **Real-world test cases** from open-access, already-retracted or already-corrected papers, with a link to the notice.
3. Code improvements, especially for small clones inside one panel and for vector-graphics figures.

## Ground rules

- figsleuth must stay **offline**: no network calls in the `figsleuth/` package.
- Runtime dependencies must be **permissively licensed** (MIT, BSD, Apache-2.0 or similar). No GPL/AGPL dependencies.
- Do not add other people's papers or figures to the repository. Add DOIs and a script that downloads them instead.
- Do not use this project to publicly accuse anyone. Discuss published papers only when a retraction, correction or public notice already exists.

## Development

```bash
pip install -e ".[dev]"
python tests/test_smoke.py
python tests/make_synthetic.py /tmp/syn --n 40 --clean 10 --seed 99
python tests/evaluate.py /tmp/syn
```

When you change detection logic, report recall and false positives on the seed-99 synthetic set in your pull request, before and after.

## Licence

By contributing you agree that your contribution is licensed under Apache-2.0.

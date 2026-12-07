# What a week 1 verification verdict is worth

VerifiedNews gives every news claim a verification tier in its first week and never revisits it. I rechecked 600 of those verdicts months later against a verdict built from cited sources, to settle 3 product rules.

The write-up, with the results, the decisions they fed and the limits, is on the research page: https://minihm.com/studies/verifiednews-reverification/

## Pre-registration

The study was pre-registered at commit e39135297cf8db0a0a59b804995de6e49ae48187 on 2026-10-09 (UTC) in the development repository, which stays private and is available on request. docs/FREEZE.md is included byte for byte; its references to internal planning files point at documents not included here.

## Check it yourself

The figures re-render from `figures/figure_data.json` and are checked against the committed SVGs and captions. It needs Python 3 and nothing else, and writes nothing:

```
python3 figures/make_figures.py --verify
```

Capture, the Sonar pass, adjudication and the sample draw need the product's database and API keys, which are not published; `docs/FREEZE.md` and `specs/` describe each step.

## License

The code (the Python scripts) is under the MIT License, in LICENSE. The data, figures and documents (results/, sample/, labeling/, figures/, docs/, specs/) are under CC BY 4.0, in LICENSE-DATA.

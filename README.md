# What a week 1 verification verdict is worth

VerifiedNews gives every news claim a verification tier in its first week and never revisits it. I rechecked 600 of those verdicts months later against a verdict built from cited sources, to settle 3 product rules.

The write-up, with the results, the decisions they fed and the limits, is on the research page: https://minihm.com/studies/verifiednews-reverification/

## Pre-registration

docs/FREEZE.md is the pre-registration as committed on 2026-10-09 at commit e391352 in the private development repository, followed by 2 dated amendments appended after it. The original ends at line 103: lines 1 to 103 are the freeze-commit version byte for byte (sha256 cae949fc3841230616a63c6a8ec8d1d73a36f06338f7af7d7a9f784e25cace65), and the amendments begin after the rule at line 105. The development repository stays private and is available on request. Its references to internal planning files point at documents not included here.

## Check it yourself

The figures re-render from `figures/figure_data.json` and are checked against the committed SVGs and captions. It needs Python 3 and nothing else, and writes nothing:

```
python3 figures/make_figures.py --verify
```

Capture, the Sonar pass, adjudication and the sample draw need the product's database and API keys, which are not published; `docs/FREEZE.md` and `specs/` describe each step.

## License

The code (the Python scripts) is under the MIT License, in LICENSE. The data, figures and documents (results/, sample/, labeling/, figures/, docs/, specs/) are under CC BY 4.0, in LICENSE-DATA.

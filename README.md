# HRS UAP corpus pipeline

Local, resumable tooling for the public PURSUE corpus mirrored by
pursueufotracker.com. Binary downloads are written atomically and accepted only
when their SHA-256 digest matches the published verification manifest.

## Setup

```sh
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
```

## Commands

```sh
python -m hrs harvest --types pdf --limit 3
python -m hrs extract
python -m hrs audit
python -m hrs flares tests/fixtures/events.csv out.csv
python -m hrs passes --tle-dir path/to/tle-cache
python -m hrs all --limit 3
```

`harvest` records each completed attempt immediately in `registry.sqlite`;
existing document IDs are skipped on subsequent runs. Network requests and
bytes pass through the durable budget ledger. Configuration is in
`config.toml`.

The flare screen is a graded plausibility check, not pass confirmation.
`passes` uses only local TLE files and reports `no_tle` when none are
available. OCR additionally requires system installations of Tesseract and
Poppler.

## Research boundaries

Keep observations, witness claims, and proposed explanations distinct.
Window membership is weaker than a reconstructed satellite pass, and a
derivative source is not independent corroboration. The corpus is mutable;
retain the registry hashes and operational journal with every analysis.

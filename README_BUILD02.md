# SmartNote Build 02 — Master Scenario Refiner

## Confirmed Dropbox source files
- `/MILLENIAL A LEVEL PHYSICS SCENARIO BANK.docx`
- `/SmartNote UG/Scenario generators/Topical scenarios/V2.1.txt`
- `/SmartNote UG/Scenario generators/Standard/V1.2.txt`

The master bank has 893 `ITEM` entries across Section A (355) and Section B (538). Its section labels alone do not reliably identify the generator, so the model must classify each scenario from its heading context and design. Uncertain cases are left unchanged and marked `NEEDS_REVIEW`.

## What Build 02 does
- Reads the combined DOCX master bank.
- Processes individual ITEM entries in resumable batches.
- Shortens narrative wording conservatively.
- Audits both tasks against the approved A1–A18 and B1–B18 libraries.
- Replaces non-compliant tasks with a suitable approved pattern.
- Preserves the original scenario when checks fail or the generator type is uncertain.
- Rebuilds one combined DOCX and uploads a QA report to Dropbox.
- Stores progress in a SQLite checkpoint register.

## Required GitHub Actions secrets
`DROPBOX_APP_KEY`, `DROPBOX_APP_SECRET`, `DROPBOX_REFRESH_TOKEN`, `GEMINI_API_KEY`.

## Important pilot procedure
The workflow defaults to 10 scenarios. Run the pilot first and inspect the output and QA report before increasing the batch size. The code is conservative but its automated checks cannot prove full scientific equivalence. A Physics specialist must review the final document.

## Install
Copy `master_refiner.py`, `.github/workflows/master-refiner.yml`, and `requirements.txt` into the existing `Auto-content-creation` repository. Commit and push. Then open Actions and run **SmartNote Build 02 Master Scenario Refiner** with batch size 10.

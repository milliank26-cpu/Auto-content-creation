# SmartNote Batch Formatter V2.0

## What this package does now
This is the first safe production stage: it downloads and audits all 33
topical PDFs and the four standard-scenario AO PDFs from Dropbox.

It reports:
- PDF page counts and file sizes
- Extractable text volume
- Detected ITEM/SCENARIO headings
- Possible empty-heading candidates for manual review
- Pages with very little text
- Embedded image and vector-drawing counts
- Median detected text font size

## Safety
- Source Dropbox PDFs are read only.
- No source file is renamed, moved, deleted, or overwritten.
- No scenario is deleted automatically.
- This stage does not yet reflow PDFs or claim to achieve 320 pages.
  Reflow rules will be designed after reviewing the audit because PDF
  layouts, equations, and diagrams must be preserved.

## Install
Copy the files in this ZIP into the existing repository folder, replacing
the matching files. Keep the existing `.git` folder and GitHub secrets.

Then in Termux:
```bash
git add .
git commit -m "Add SmartNote Batch Formatter V2 source audit"
git push origin main
```

## Run
GitHub repository -> Actions -> SmartNote Batch Formatter V2 - Source Audit
-> Run workflow. Leave target_pages at 320.

Download the `smartnote-v2-source-audit` artifact after the run succeeds.

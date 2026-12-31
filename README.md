# SmartNote Uganda — continuous-reflow 320-page formatter

This revision addresses the large unused page areas visible in the previous output. The previous converter preserved each source PDF page as a page-shaped layout. This version extracts text and image blocks and lets the content flow continuously in Word; it does not insert a forced page break after every source PDF page.

## Workflow

- Downloads the 33 numbered topic PDFs and four AO scenario PDFs from Dropbox.
- Runs OCRmyPDF with `--skip-text` so pages without an existing text layer can receive OCR.
- Rebuilds editable DOCX files from text and image blocks in reading order. Extractable inline figures are retained; full-page scan backgrounds are not reinserted as giant images because OCR text is extracted separately.
- Merges all 37 documents in topic/AO order.
- Automatically tries a compactness ladder (9 pt, 8.5 pt, 8 pt, then 7.5 pt) with progressively smaller vertical margins, exporting and checking each candidate.
- Stops when it reaches 320 pages or when all safe formatting passes have been tried. It retains the best valid A4 portrait result and uploads a production report.
- Never intentionally deletes questions, explanations, calculations, or other educational text to meet the page target.

## Dropbox locations

Inputs: `/Physics/UNIFIED PHYSICS` and `/Physics/STANDARD SCENARIOS`.

Outputs: `/Physics/EDITABLE DOCX` and final PDF in `/Physics/`.

## Required GitHub secrets

`DROPBOX_APP_KEY`, `DROPBOX_APP_SECRET`, `DROPBOX_REFRESH_TOKEN`.

## Important review requirement

Reflow fixes wasted vertical space but can change reading order in multi-column pages and complex tables. OCR may misread equations and symbols. Extractable image blocks are preserved, but full-page scanned backgrounds are not duplicated in the reflowed document; check scanned diagrams and figures carefully. The final output must be proofread before publication.

A 320-page maximum is the target, not a promise that all 37 PDFs can fit at readable sizes. If the best candidate remains above 320 pages, the workflow reports the actual count and does not silently remove content.

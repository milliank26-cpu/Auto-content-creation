# SmartNote Integrated DOCX and 320-page Formatter

This GitHub Actions workflow downloads the 33 numbered Physics topic PDFs and four AO scenario PDFs from Dropbox, creates editable DOCX files, applies compact A4 portrait formatting, merges them in order, exports a PDF, validates the result, and uploads outputs to Dropbox.

## Fixed production rules

- Final page size: A4 portrait.
- Maximum page count: 320 pages (the workflow input defaults to 320).
- Topic PDFs: 01–33, sorted by their leading topic number.
- Scenario PDFs: AO1–AO4, sorted in AO order.
- Original source PDFs are never edited or deleted.
- The workflow does not remove educational content to force the page count.
- If the combined PDF exceeds 320 pages, the run reports failure and retains the produced files/report as an artifact where possible.

## Dropbox folders

Input:
- `/Physics/UNIFIED PHYSICS`
- `/Physics/STANDARD SCENARIOS`

Output:
- `/Physics/EDITABLE DOCX` — individual DOCX files, combined DOCX and production report.
- `/Physics/` — final PDF.

## GitHub secrets required

The repository must already contain:
- `DROPBOX_APP_KEY`
- `DROPBOX_APP_SECRET`
- `DROPBOX_REFRESH_TOKEN`

## Run

Open the repository on GitHub, select **Actions**, choose **SmartNote Integrated DOCX and 320-page Formatter**, then **Run workflow**. Leave the page limit at `320` unless you intentionally want a different limit.

## Important quality warning

PDF-to-DOCX conversion is imperfect. OCR and conversion can misread equations, subscripts, symbols, tables, diagrams, and reading order. The workflow uses OCRmyPDF with `--skip-text`, which attempts OCR on pages without a text layer while preserving pages that already have text. This is not a guarantee of perfect recognition. Review the generated DOCX files and final PDF before publishing.

The formatter changes layout and typography; it does not intentionally summarize, rewrite, or delete source educational content. If 320 pages cannot be reached without content loss, it reports that the limit was exceeded rather than silently dropping material.

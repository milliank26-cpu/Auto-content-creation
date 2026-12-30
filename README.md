# SmartNote A4 Compact Reflow Formatter

Downloads the original 33 Physics topic PDFs and 4 AO scenario PDFs from Dropbox.

- Output canvas is A4 portrait only.
- Text-only pages are reconstructed into compact paragraphs.
- Pages containing embedded images or vector drawings are preserved as full-page images to protect diagrams.
- No source page is intentionally omitted.
- If the result exceeds the requested maximum, the workflow fails rather than deleting content or forcing tiny multi-page layouts.

## Run
GitHub → Actions → SmartNote A4 Compact Reflow Formatter → Run workflow → set `max_pages` to `320` → Run.

Artifact: `smartnote-a4-compact-reflow-output`.

## Quality warning
This is a conservative automated reconstruction, not guaranteed print-ready typesetting. Text extraction may alter mathematical notation, tables, reading order and typography. Pages containing diagrams are not text-reflowed. Review the PDF and report before printing.

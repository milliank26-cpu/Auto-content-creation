# SmartNote A4 Portrait Physics Formatter

This workflow downloads the 33 topic PDFs and 4 AO scenario PDFs from Dropbox and produces one A4 portrait PDF.

## Run

1. Push this project to GitHub.
2. Open **Actions**.
3. Select **SmartNote A4 Portrait Physics Formatter**.
4. Select **Run workflow**.
5. Set `target_pages` to `320`.
6. Keep the default output filename and run.

The output artifact is `smartnote-physics-a4-portrait-final`.

## Important production limitation

The workflow keeps the final PDF page canvas at **A4 portrait** and keeps every source page upright. It does not switch to landscape or change the output paper size.

To reach 320 pages from the current 713 source pages, the workflow places two or three original pages onto each A4 portrait output page. The source pages are therefore reduced. The workflow does **not** reflow text, remove empty headings, or rewrite content. Review the PDF at actual print size before approving it for students.

A true single-column A4 reflow that preserves all content and reaches 320 pages requires reconstructing and typesetting the source material; this simple PDF formatter does not claim to do that.

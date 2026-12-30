# SmartNote Physics Book Formatter

This workflow downloads the 33 topical Physics PDFs and four standard-scenario AO PDFs from the configured Dropbox folders, preserves their source order, and produces one combined PDF.

## Run
1. Open **Actions** in GitHub.
2. Choose **SmartNote Physics Book Formatter**.
3. Select **Run workflow** on `main`.
4. Set `target_pages` to `320`.
5. Keep the default output filename and run.
6. Download the `smartnote-physics-final-book` artifact from the completed run.

## Layout method
The formatter places two or three original PDF pages onto each A3 landscape page. It uses vector PDF placement rather than screenshots, so selectable text, equations, and diagrams are retained as PDF objects wherever possible. It does not delete scenario content or renumber source items.

For the audited 713-page source set and a 320-page cap, the layout uses 247 two-up pages and 73 three-up pages. Three-up pages are distributed through the book. The output includes bookmarks for each source topic and AO section.

## Safety
The workflow reads the source PDFs from Dropbox and does not overwrite or move them. If a source count or page-cap constraint cannot be met, it stops rather than dropping source pages.

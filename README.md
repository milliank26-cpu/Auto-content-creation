# SmartNote A4 Compact Reflow Formatter

This version fixes visual-page detection. Small vector marks such as rules and boxes no longer force a whole page to be preserved as an image. Embedded images and substantial vector artwork are preserved.

Output remains A4 portrait. Text-only pages are reconstructed into compact paragraphs. The workflow never intentionally deletes source pages and fails if the result exceeds the configured maximum.

Run from GitHub Actions: **SmartNote A4 Compact Reflow Formatter**, set `max_pages` to `320`, then download `smartnote-a4-compact-reflow-output`.

PDF text extraction can alter equations, tables and reading order. Inspect the output and production report before printing. The 320-page target is not guaranteed.

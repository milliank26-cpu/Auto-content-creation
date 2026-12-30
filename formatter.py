"""SmartNote Batch Formatter V2.0 — safe source audit.

This first production stage downloads 33 topical PDFs and four AO PDFs
without modifying Dropbox originals, then audits their page/layout structure.
It deliberately does not reflow or rewrite PDF content until the audit has
identified layouts that need special handling.
"""
from __future__ import annotations

import csv
import json
import os
import re
import sys
from pathlib import Path
from collections import Counter

import fitz
from dropbox import Dropbox
from dropbox.exceptions import ApiError, AuthError, DropboxException

TOPIC_FOLDER = os.getenv("DROPBOX_TOPIC_FOLDER", "/Physics/UNIFIED PHYSICS")
AO_FOLDER = os.getenv("DROPBOX_AO_FOLDER", "/Physics/STANDARD SCENARIOS")
OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR", "output"))
TARGET_PAGES = int(os.getenv("TARGET_PAGES", "320"))
EXPECTED_TOPICS = 33
EXPECTED_AO_FILES = 4

ITEM_RE = re.compile(r"(?im)^\s*(?:ITEM|SCENARIO)\s*\.?\s*(\d{1,4})\s*[:.)-]?\s*$")
AO_NAMES = ("AO1 SCENARIOS.PDF", "AO2 SCENARIOS.PDF",
            "AO3 SCENARIOS.PDF", "AO4 SCENARIOS.PDF")


def list_all(dbx: Dropbox, folder: str):
    result = dbx.files_list_folder(folder)
    entries = list(result.entries)
    while result.has_more:
        result = dbx.files_list_folder_continue(result.cursor)
        entries.extend(result.entries)
    return [e for e in entries if getattr(e, "name", "").lower().endswith(".pdf")]


def download_file(dbx: Dropbox, entry, destination: Path):
    destination.parent.mkdir(parents=True, exist_ok=True)
    _, response = dbx.files_download(entry.path_lower)
    with destination.open("wb") as f:
        f.write(response.content)
    if destination.stat().st_size != entry.size:
        raise RuntimeError(
            f"Size mismatch for {entry.name}: Dropbox={entry.size}, "
            f"downloaded={destination.stat().st_size}"
        )


def inspect_pdf(path: Path, group: str, order: int):
    doc = fitz.open(path)
    text_parts = []
    page_text_lengths = []
    image_count = 0
    drawing_count = 0
    font_sizes = []
    for page in doc:
        text = page.get_text("text") or ""
        text_parts.append(text)
        page_text_lengths.append(len(text.strip()))
        image_count += len(page.get_images(full=True))
        drawing_count += len(page.get_drawings())
        raw = page.get_text("dict")
        for block in raw.get("blocks", []):
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    size = span.get("size")
                    if size and span.get("text", "").strip():
                        font_sizes.append(round(float(size), 2))
    full_text = "\n".join(text_parts)
    headings = list(ITEM_RE.finditer(full_text))
    candidates = []
    for i, match in enumerate(headings):
        end = headings[i + 1].start() if i + 1 < len(headings) else len(full_text)
        body = full_text[match.end():end]
        meaningful = re.sub(r"(?i)\b(task|tasks|item|scenario)\b", "", body)
        meaningful = re.sub(r"[\W_]+", "", meaningful, flags=re.UNICODE)
        if len(meaningful) < 20:
            candidates.append(int(match.group(1)))
    sizes = sorted(font_sizes)
    median_font = sizes[len(sizes)//2] if sizes else None
    return {
        "group": group,
        "order": order,
        "filename": path.name,
        "bytes": path.stat().st_size,
        "pages": len(doc),
        "text_characters": len(full_text),
        "item_headings_detected": len(headings),
        "possible_empty_item_numbers": candidates,
        "possible_empty_item_count": len(candidates),
        "pages_with_very_little_text": sum(n < 40 for n in page_text_lengths),
        "embedded_image_instances": image_count,
        "vector_drawing_objects": drawing_count,
        "median_text_font_pt": median_font,
    }


def main() -> int:
    key = os.getenv("DROPBOX_APP_KEY")
    secret = os.getenv("DROPBOX_APP_SECRET")
    token = os.getenv("DROPBOX_REFRESH_TOKEN")
    if not all((key, secret, token)):
        print("Missing Dropbox GitHub Actions secrets.")
        return 2
    if not 1 <= TARGET_PAGES <= 1000:
        print("TARGET_PAGES must be between 1 and 1000.")
        return 2

    try:
        dbx = Dropbox(oauth2_refresh_token=token, app_key=key,
                      app_secret=secret, timeout=120)
        topic_entries = list_all(dbx, TOPIC_FOLDER)
        ao_entries = list_all(dbx, AO_FOLDER)
        topic_entries.sort(key=lambda e: e.name.lower())
        ao_by_name = {e.name.upper(): e for e in ao_entries}
        missing_ao = [n for n in AO_NAMES if n not in ao_by_name]
        if len(topic_entries) != EXPECTED_TOPICS or missing_ao:
            raise RuntimeError(
                f"Source inventory mismatch: topics={len(topic_entries)} "
                f"(expected 33); missing AO files={missing_ao}"
            )

        topic_dir = OUTPUT_DIR / "downloaded" / "topics"
        ao_dir = OUTPUT_DIR / "downloaded" / "standard_scenarios"
        records = []
        total_bytes = 0

        # Sort topic filenames by leading topic number, not alphabetically.
        def topic_number(e):
            m = re.match(r"\s*(\d+)\s*[-_.]", e.name)
            return int(m.group(1)) if m else 9999
        topic_entries.sort(key=topic_number)

        for entry in topic_entries:
            number = topic_number(entry)
            if not 1 <= number <= 33:
                raise RuntimeError(f"Unrecognised topic filename: {entry.name}")
            dest = topic_dir / entry.name
            download_file(dbx, entry, dest)
            total_bytes += dest.stat().st_size
            records.append(inspect_pdf(dest, "TOPIC", number))
            print(f"Audited Topic {number:02d}: {entry.name}")

        for index, name in enumerate(AO_NAMES, start=1):
            entry = ao_by_name[name]
            dest = ao_dir / entry.name
            download_file(dbx, entry, dest)
            total_bytes += dest.stat().st_size
            records.append(inspect_pdf(dest, "STANDARD_AO", index))
            print(f"Audited AO{index}: {entry.name}")

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        report = {
            "project": "SmartNote Batch Formatter V2.0",
            "operation": "safe_source_audit",
            "target_pages_requested": TARGET_PAGES,
            "source_files_expected": 37,
            "source_files_audited": len(records),
            "topical_pdf_count": 33,
            "standard_ao_pdf_count": 4,
            "total_downloaded_bytes": total_bytes,
            "records": records,
            "important_note": (
                "This audit does not alter or reflow source PDFs. "
                "Possible empty-item detections are review candidates, not "
                "automatic deletion instructions."
            ),
        }
        (OUTPUT_DIR / "audit.json").write_text(
            json.dumps(report, indent=2), encoding="utf-8"
        )
        with (OUTPUT_DIR / "audit.csv").open("w", newline="", encoding="utf-8") as f:
            fields = [k for k in records[0].keys()]
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            for row in records:
                row = dict(row)
                row["possible_empty_item_numbers"] = ",".join(
                    map(str, row["possible_empty_item_numbers"])
                )
                writer.writerow(row)

        total_pages = sum(r["pages"] for r in records)
        total_items = sum(r["item_headings_detected"] for r in records)
        possible_empty = sum(r["possible_empty_item_count"] for r in records)
        print("\nSOURCE AUDIT COMPLETE")
        print(f"Files audited: {len(records)}")
        print(f"Original combined page count: {total_pages}")
        print(f"Detected item/scenario headings: {total_items}")
        print(f"Possible empty headings to review: {possible_empty}")
        print(f"Requested final target: {TARGET_PAGES} pages")
        print("Original Dropbox files were not changed.")
        return 0

    except AuthError:
        print("Dropbox authentication failed. Check existing GitHub secrets and scopes.")
        return 3
    except ApiError as exc:
        print(f"Dropbox API error: {exc}")
        return 4
    except DropboxException as exc:
        print(f"Dropbox connection error: {exc}")
        return 5
    except Exception as exc:
        print(f"Audit failed: {type(exc).__name__}: {exc}")
        return 6


if __name__ == "__main__":
    sys.exit(main())

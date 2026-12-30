#!/usr/bin/env python3
"""Build a portrait A4 composite Physics book from the 37 Dropbox source PDFs.

Important: the 320-page target is achieved by placing 2 or 3 original PDF pages
onto each A4 portrait output page. Source pages remain portrait and vector-based,
but are reduced. This script does not reflow text or delete content.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

import dropbox
import fitz

TOPIC_FOLDER = "/Physics/UNIFIED PHYSICS"
AO_FOLDER = "/Physics/STANDARD SCENARIOS"
EXPECTED_TOPICS = 33
EXPECTED_AO = 4
A4_W, A4_H = 595.2756, 841.8898  # points; A4 portrait


def dbx_client():
    required = ["DROPBOX_APP_KEY", "DROPBOX_APP_SECRET", "DROPBOX_REFRESH_TOKEN"]
    missing = [x for x in required if not os.environ.get(x)]
    if missing:
        raise RuntimeError("Missing Dropbox secrets: " + ", ".join(missing))
    return dropbox.Dropbox(
        app_key=os.environ["DROPBOX_APP_KEY"],
        app_secret=os.environ["DROPBOX_APP_SECRET"],
        oauth2_refresh_token=os.environ["DROPBOX_REFRESH_TOKEN"],
    )


def list_pdf_files(dbx, folder):
    result = dbx.files_list_folder(folder)
    entries = list(result.entries)
    while result.has_more:
        result = dbx.files_list_folder_continue(result.cursor)
        entries.extend(result.entries)
    return [e for e in entries if isinstance(e, dropbox.files.FileMetadata)
            and e.name.lower().endswith(".pdf")]


def topic_number(name):
    match = re.match(r"\s*(\d+)\s*[-_. ]", name)
    return int(match.group(1)) if match else 9999


def download_sources(dbx, workdir: Path):
    topics = list_pdf_files(dbx, TOPIC_FOLDER)
    aos = list_pdf_files(dbx, AO_FOLDER)
    topics.sort(key=lambda x: (topic_number(x.name), x.name.lower()))
    aos.sort(key=lambda x: x.name.lower())

    if len(topics) != EXPECTED_TOPICS:
        raise RuntimeError(f"Expected {EXPECTED_TOPICS} topic PDFs, found {len(topics)}.")
    if len(aos) != EXPECTED_AO:
        raise RuntimeError(f"Expected {EXPECTED_AO} AO PDFs, found {len(aos)}.")

    ordered = topics + aos
    local_files = []
    for item in ordered:
        path = workdir / item.name
        metadata, response = dbx.files_download(item.path_lower)
        path.write_bytes(response.content)
        if path.stat().st_size != metadata.size:
            raise RuntimeError(f"Download size verification failed: {item.name}")
        local_files.append((item.name, path))
    return local_files


def make_groups(total_pages: int, target_pages: int):
    if target_pages <= 0 or target_pages > total_pages:
        raise ValueError("Target pages must be positive and no greater than source pages.")
    if total_pages > target_pages * 3:
        raise RuntimeError(
            f"{total_pages} source pages cannot fit into {target_pages} output pages "
            "using at most 3 source pages per output page."
        )
    # Use 2-up pages wherever possible and 3-up only as required.
    three_count = total_pages - 2 * target_pages
    if three_count < 0:
        # If there are fewer than 2*target pages, use some single-page output pages.
        one_count = 2 * target_pages - total_pages
        groups = [1] * one_count + [2] * (target_pages - one_count)
    else:
        groups = [2] * (target_pages - three_count) + [3] * three_count
    if len(groups) != target_pages or sum(groups) != total_pages:
        raise RuntimeError("Internal page grouping check failed.")
    return groups


def place_page(out_page, src_doc, src_page_index, slot, slots):
    # slots are normalized rectangles in the A4 portrait output page.
    x0, y0, x1, y1 = slots[slot]
    rect = fitz.Rect(x0 * A4_W, y0 * A4_H, x1 * A4_W, y1 * A4_H)
    out_page.show_pdf_page(rect, src_doc, src_page_index, keep_proportion=True)


def slots_for_count(count):
    if count == 1:
        return [(0.035, 0.025, 0.965, 0.975)]
    if count == 2:
        # Two original portrait pages side-by-side on one portrait A4 sheet.
        return [
            (0.015, 0.18, 0.495, 0.82),
            (0.505, 0.18, 0.985, 0.82),
        ]
    if count == 3:
        # Three portrait pages side-by-side; compactest pages will be smaller.
        return [
            (0.008, 0.31, 0.333, 0.69),
            (0.337, 0.31, 0.663, 0.69),
            (0.667, 0.31, 0.992, 0.69),
        ]
    raise ValueError("Unsupported slot count")


def build_book(local_files, target_pages, output_path, report_path):
    source_docs = []
    source_info = []
    total_pages = 0
    for name, path in local_files:
        doc = fitz.open(path)
        if doc.is_encrypted:
            raise RuntimeError(f"Encrypted PDF cannot be processed: {name}")
        source_docs.append(doc)
        source_info.append({"name": name, "pages": doc.page_count, "start": total_pages})
        total_pages += doc.page_count

    groups = make_groups(total_pages, target_pages)
    out = fitz.open()
    toc = []
    source_cursor = 0
    group_cursor = 0

    for output_index, group_size in enumerate(groups):
        page = out.new_page(width=A4_W, height=A4_H)
        slots = slots_for_count(group_size)
        for slot_index in range(group_size):
            absolute_index = source_cursor + slot_index
            running = 0
            found = False
            for doc in source_docs:
                if absolute_index < running + doc.page_count:
                    place_page(page, doc, absolute_index - running, slot_index, slots)
                    found = True
                    break
                running += doc.page_count
            if not found:
                raise RuntimeError("Source page mapping failed.")
        source_cursor += group_size
        group_cursor += 1

    # Add one bookmark per source document, pointing to the output page containing its first page.
    for info in source_info:
        src_start = info["start"]
        consumed = 0
        output_page = 1
        for group_size in groups:
            if src_start < consumed + group_size:
                break
            consumed += group_size
            output_page += 1
        toc.append([1, info["name"], min(output_page, len(groups))])
    out.set_toc(toc)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    out.save(output_path, garbage=4, deflate=True)
    out.close()
    for doc in source_docs:
        doc.close()

    report = {
        "output_file": output_path.name,
        "paper_size": "A4",
        "orientation": "Portrait",
        "target_output_pages": target_pages,
        "actual_output_pages": len(groups),
        "source_pages": total_pages,
        "source_documents": source_info,
        "layout": "2-up and 3-up, with source pages kept portrait",
        "content_reflowed": False,
        "empty_headings_removed": False,
        "warning": (
            "To meet the page target, 2 or 3 original pages are reduced onto each A4 "
            "portrait page. Text and diagrams are not reflowed. Review legibility before printing."
        ),
        "two_up_pages": groups.count(2),
        "three_up_pages": groups.count(3),
        "single_up_pages": groups.count(1),
    }
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--target-pages", type=int, default=int(os.getenv("TARGET_PAGES", "320")))
    parser.add_argument("--output-name", default=os.getenv(
        "OUTPUT_NAME", "SmartNote_Uganda_Physics_Complete_Book_A4_Portrait.pdf"))
    args = parser.parse_args()

    workdir = Path("work/source")
    output_dir = Path("output")
    workdir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    print("Connecting to Dropbox and downloading the 37 source PDFs...")
    dbx = dbx_client()
    local_files = download_sources(dbx, workdir)
    report = build_book(
        local_files,
        args.target_pages,
        output_dir / args.output_name,
        output_dir / "production_report.json",
    )
    print(json.dumps(report, indent=2))
    print(f"Created: output/{args.output_name}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)

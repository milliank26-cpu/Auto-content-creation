#!/usr/bin/env python3
"""Build the SmartNote Physics book from Dropbox PDFs.

The output is capped at TARGET_PAGES. Source pages are placed 2-up or 3-up
on A3 landscape pages using vector PDF placement, preserving searchable text,
equations, and diagrams as far as the source PDFs permit.
"""
from __future__ import annotations

import os
import re
import sys
import json
import math
from pathlib import Path
from collections import Counter

import dropbox
import fitz

ROOT = Path("output")
DOWNLOADS = ROOT / "downloaded"
TARGET_PAGES = int(os.getenv("TARGET_PAGES", "320"))
TOPIC_FOLDER = os.getenv("DROPBOX_TOPIC_FOLDER", "/Physics/UNIFIED PHYSICS")
AO_FOLDER = os.getenv("DROPBOX_AO_FOLDER", "/Physics/STANDARD SCENARIOS")
OUTPUT_NAME = os.getenv("OUTPUT_NAME", "SmartNote_Uganda_Physics_Complete_Book.pdf")

# A3 landscape provides room for two source pages at near-original size.
OUT_W, OUT_H = 1190.55, 841.89
FOOTER_H = 22.0
CONTENT_H = OUT_H - FOOTER_H

def log(msg):
    print(msg, flush=True)

def get_dropbox():
    required = ["DROPBOX_APP_KEY", "DROPBOX_APP_SECRET", "DROPBOX_REFRESH_TOKEN"]
    missing = [k for k in required if not os.getenv(k)]
    if missing:
        raise RuntimeError("Missing GitHub Actions secrets: " + ", ".join(missing))
    return dropbox.Dropbox(
        oauth2_refresh_token=os.environ["DROPBOX_REFRESH_TOKEN"],
        app_key=os.environ["DROPBOX_APP_KEY"],
        app_secret=os.environ["DROPBOX_APP_SECRET"],
        timeout=180,
    )

def list_pdfs(dbx, folder):
    entries = []
    result = dbx.files_list_folder(folder, recursive=False)
    entries.extend(result.entries)
    while result.has_more:
        result = dbx.files_list_folder_continue(result.cursor)
        entries.extend(result.entries)
    files = [e for e in entries if isinstance(e, dropbox.files.FileMetadata)
             and e.name.lower().endswith(".pdf")]
    return sorted(files, key=lambda x: x.name.lower())

def topic_key(meta):
    m = re.match(r"\s*(\d+)", meta.name)
    return (int(m.group(1)) if m else 9999, meta.name.lower())

def ao_key(meta):
    m = re.search(r"\bAO\s*([1-4])\b", meta.name, re.I)
    return (int(m.group(1)) if m else 99, meta.name.lower())

def download_pdf(dbx, meta, group):
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", meta.name)
    dest = DOWNLOADS / group / safe
    dest.parent.mkdir(parents=True, exist_ok=True)
    _, response = dbx.files_download(meta.path_lower)
    data = response.content
    if len(data) != meta.size:
        raise RuntimeError(f"Size verification failed for {meta.name}: {len(data)} != {meta.size}")
    dest.write_bytes(data)
    # Open once now so corrupt/encrypted PDFs fail with a useful filename.
    doc = fitz.open(dest)
    if doc.needs_pass:
        raise RuntimeError(f"Password-protected PDF cannot be processed: {meta.name}")
    pages = len(doc)
    doc.close()
    log(f"Downloaded {meta.name} ({pages} pages)")
    return dest

def make_source_sequence(topic_files, ao_files, dbx):
    sources = []
    for idx, meta in enumerate(sorted(topic_files, key=topic_key), 1):
        path = download_pdf(dbx, meta, "topics")
        sources.append({"path": str(path), "title": meta.name, "kind": "TOPIC", "order": idx})
    for idx, meta in enumerate(sorted(ao_files, key=ao_key), 1):
        path = download_pdf(dbx, meta, "ao")
        sources.append({"path": str(path), "title": meta.name, "kind": "AO", "order": idx})
    return sources

def collect_pages(sources):
    pages = []
    bookmarks = []
    page_cursor = 0
    for src in sources:
        doc = fitz.open(src["path"])
        bookmarks.append((src["title"], page_cursor + 1))
        for i in range(len(doc)):
            pages.append((src["path"], i))
        page_cursor += len(doc)
        doc.close()
    return pages, bookmarks

def page_groups(total, target):
    """Make exactly target groups where possible, using 2- and 3-up pages.
    Triple groups are spread through the book rather than concentrated at front.
    """
    if total <= 0:
        raise RuntimeError("No source pages were found.")
    if total <= target:
        sizes = [1] * total
        return sizes
    if total > 3 * target:
        raise RuntimeError(
            f"{total} source pages cannot fit within {target} output pages "
            "even at three source pages per page. No content was discarded."
        )
    if total < 2 * target:
        # Use a mix of 1-up and 2-up to stay under the cap and preserve legibility.
        doubles = total - target
        singles = target - doubles
        sizes = []
        acc = 0
        for _ in range(target):
            acc += doubles
            if acc >= target:
                sizes.append(2); acc -= target
            else:
                sizes.append(1)
        return sizes
    triples = total - 2 * target
    doubles = target - triples
    sizes = []
    acc = 0
    for _ in range(target):
        acc += triples
        if acc >= target:
            sizes.append(3); acc -= target
        else:
            sizes.append(2)
    assert sum(sizes) == total and len(sizes) == target
    return sizes

def place_source_page(out_page, src_doc, src_index, rect):
    # show_pdf_page retains vector text and drawings (unlike raster screenshots).
    source_page = src_doc[src_index]
    box = fitz.Rect(rect)
    out_page.show_pdf_page(box, src_doc, src_index, keep_proportion=True, overlay=True)

def build_book(pages, bookmarks, output_path, target):
    groups = page_groups(len(pages), target)
    out = fitz.open()
    cache = {}
    source_starts = []
    cursor = 0
    for out_idx, count in enumerate(groups):
        page = out.new_page(width=OUT_W, height=OUT_H)
        col_w = OUT_W / count
        for col in range(count):
            path, src_index = pages[cursor]
            if path not in cache:
                cache[path] = fitz.open(path)
            rect = fitz.Rect(col * col_w + 5, 5, (col + 1) * col_w - 5, CONTENT_H - 4)
            place_source_page(page, cache[path], src_index, rect)
            cursor += 1
        # unobtrusive pagination in the footer
        page.insert_text(
            fitz.Point(OUT_W / 2 - 16, OUT_H - 7),
            f"{out_idx + 1} / {len(groups)}",
            fontsize=8,
            fontname="helv",
            color=(0.25, 0.25, 0.25),
        )
    toc = []
    output_page = 1
    source_cursor = 0
    for title, source_page_number in bookmarks:
        # Find the output page containing the first source page of this section.
        while output_page <= len(groups) and source_cursor + groups[output_page - 1] < source_page_number:
            source_cursor += groups[output_page - 1]
            output_page += 1
        toc.append([1, title, min(output_page, len(groups))])
    out.set_toc(toc)
    out.set_metadata({
        "title": "SmartNote Uganda - Complete Physics Scenarios",
        "author": "SmartNote Uganda",
        "subject": "Physics topical and standard scenarios",
        "keywords": "Uganda, Physics, topical scenarios, AO1, AO2, AO3, AO4",
        "creator": "SmartNote Batch Formatter",
    })
    out.save(output_path, garbage=4, deflate=True, clean=True)
    out.close()
    for doc in cache.values():
        doc.close()
    return groups

def main():
    if TARGET_PAGES < 1:
        raise RuntimeError("TARGET_PAGES must be a positive integer.")
    ROOT.mkdir(exist_ok=True)
    DOWNLOADS.mkdir(exist_ok=True)
    dbx = get_dropbox()
    topics = list_pdfs(dbx, TOPIC_FOLDER)
    aos = list_pdfs(dbx, AO_FOLDER)
    if len(topics) != 33 or len(aos) != 4:
        raise RuntimeError(
            f"Expected 33 topic PDFs and 4 AO PDFs; found {len(topics)} topics "
            f"and {len(aos)} AO PDFs. Check the Dropbox folders; no book was produced."
        )
    log("Downloading all 37 source PDFs...")
    sources = make_source_sequence(topics, aos, dbx)
    pages, bookmarks = collect_pages(sources)
    groups = page_groups(len(pages), TARGET_PAGES)
    out_path = ROOT / OUTPUT_NAME
    log(f"Combining {len(pages)} source pages into {len(groups)} A3 landscape pages...")
    build_book(pages, bookmarks, out_path, TARGET_PAGES)
    report = {
        "source_files": len(sources),
        "topic_files": len(topics),
        "ao_files": len(aos),
        "source_pages": len(pages),
        "output_pages": len(groups),
        "maximum_pages": TARGET_PAGES,
        "layout": "A3 landscape; 2-up/3-up vector PDF placement",
        "group_sizes": dict(Counter(groups)),
        "output_file": OUTPUT_NAME,
    }
    (ROOT / "production_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    log(json.dumps(report, indent=2))
    log(f"SUCCESS: {out_path}")

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        log(f"ERROR: {exc}")
        sys.exit(1)

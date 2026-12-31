import os
import re
import json
import shutil
import subprocess
import sys
from pathlib import Path

import dropbox
import fitz
from docx import Document
from docx.shared import Mm, Pt
from docx.enum.text import WD_LINE_SPACING
from docxcompose.composer import Composer
from pdf2docx import Converter

TOPICS_FOLDER = os.getenv("TOPICS_FOLDER", "/Physics/UNIFIED PHYSICS")
SCENARIOS_FOLDER = os.getenv("SCENARIOS_FOLDER", "/Physics/STANDARD SCENARIOS")
OUTPUT_FOLDER = os.getenv("OUTPUT_FOLDER", "/Physics/EDITABLE DOCX")
MAX_PAGES = int(os.getenv("MAX_PAGES", "320"))
OUTPUT_NAME = os.getenv("OUTPUT_NAME", "SmartNote_Uganda_Physics_320p_A4_Portrait.pdf")

WORK = Path("work")
OUT = Path("output")
DOCX_DIR = OUT / "docx"
WORK.mkdir(exist_ok=True)
DOCX_DIR.mkdir(parents=True, exist_ok=True)
OUT.mkdir(exist_ok=True)

def log(msg):
    print(msg, flush=True)

def get_dropbox():
    required = ["DROPBOX_APP_KEY", "DROPBOX_APP_SECRET", "DROPBOX_REFRESH_TOKEN"]
    missing = [k for k in required if not os.getenv(k)]
    if missing:
        raise RuntimeError("Missing GitHub secrets: " + ", ".join(missing))
    return dropbox.Dropbox(
        app_key=os.environ["DROPBOX_APP_KEY"],
        app_secret=os.environ["DROPBOX_APP_SECRET"],
        oauth2_refresh_token=os.environ["DROPBOX_REFRESH_TOKEN"],
        timeout=180
    )

def list_pdf_files(dbx, folder):
    entries = []
    result = dbx.files_list_folder(folder)
    entries.extend(result.entries)
    while result.has_more:
        result = dbx.files_list_folder_continue(result.cursor)
        entries.extend(result.entries)
    return [
        e for e in entries
        if isinstance(e, dropbox.files.FileMetadata) and e.name.lower().endswith(".pdf")
    ]

def topic_number(name):
    m = re.match(r"\\s*(\\d+)", name)
    return int(m.group(1)) if m else 9999

def scenario_number(name):
    m = re.search(r"AO\\s*([1-4])", name, re.IGNORECASE)
    return int(m.group(1)) if m else 99

def download_pdf(dbx, metadata, target):
    dbx.files_download_to_file(str(target), metadata.path_lower)

def run_ocr(input_pdf, output_pdf):
    # --skip-text applies OCR to pages without an existing text layer.
    cmd = [
        "ocrmypdf", "--skip-text", "--deskew", "--rotate-pages",
        "--optimize", "1", str(input_pdf), str(output_pdf)
    ]
    subprocess.run(cmd, check=True)

def pdf_to_docx(pdf_path, docx_path):
    cv = Converter(str(pdf_path))
    try:
        cv.convert(str(docx_path), start=0, end=None)
    finally:
        cv.close()

def compact_docx(path):
    doc = Document(str(path))
    for section in doc.sections:
        section.page_width = Mm(210)
        section.page_height = Mm(297)
        section.top_margin = Mm(13)
        section.bottom_margin = Mm(13)
        section.left_margin = Mm(14)
        section.right_margin = Mm(14)
        section.header_distance = Mm(6)
        section.footer_distance = Mm(6)

    for style_name in ["Normal", "Body Text"]:
        try:
            style = doc.styles[style_name]
            style.font.name = "Arial"
            style.font.size = Pt(9)
            style.paragraph_format.space_before = Pt(0)
            style.paragraph_format.space_after = Pt(2)
            style.paragraph_format.line_spacing = 1.0
        except KeyError:
            pass

    for paragraph in doc.paragraphs:
        paragraph.paragraph_format.space_before = Pt(0)
        paragraph.paragraph_format.space_after = Pt(2)
        paragraph.paragraph_format.line_spacing = 1.0
        for run in paragraph.runs:
            run.font.name = "Arial"
            if run.font.size is None or run.font.size.pt > 10:
                run.font.size = Pt(9)

    doc.save(str(path))

def merge_docx(paths, destination):
    if not paths:
        raise RuntimeError("No DOCX files were produced.")
    master = Document(str(paths[0]))
    composer = Composer(master)
    for path in paths[1:]:
        composer.append(Document(str(path)))
    composer.save(str(destination))
    compact_docx(destination)

def export_pdf(docx_path, output_dir):
    profile = WORK / "lo_profile"
    cmd = [
        "libreoffice", "-env:UserInstallation=file://" + str(profile.resolve()),
        "--headless", "--convert-to", "pdf", "--outdir", str(output_dir),
        str(docx_path)
    ]
    subprocess.run(cmd, check=True, timeout=1800)
    expected = output_dir / (docx_path.stem + ".pdf")
    if not expected.exists():
        raise RuntimeError("LibreOffice did not create the expected PDF: " + str(expected))
    return expected

def validate_pdf(pdf_path):
    doc = fitz.open(str(pdf_path))
    pages = len(doc)
    bad = []
    for i, page in enumerate(doc):
        rect = page.rect
        # A4 portrait in points, allowing small PDF rounding tolerance.
        if abs(rect.width - 595.276) > 3 or abs(rect.height - 841.89) > 3:
            bad.append({"page": i + 1, "width_pt": round(rect.width, 2), "height_pt": round(rect.height, 2)})
    doc.close()
    return pages, bad

def upload_file(dbx, local_path, remote_path):
    with open(local_path, "rb") as f:
        data = f.read()
    dbx.files_upload(
        data, remote_path,
        mode=dropbox.files.WriteMode.overwrite,
        mute=True
    )

def ensure_folder(dbx, folder):
    try:
        dbx.files_create_folder_v2(folder)
    except dropbox.exceptions.ApiError as exc:
        # Dropbox reports path/conflict when the folder already exists.
        if "conflict" not in str(exc).lower() and "already" not in str(exc).lower():
            log(f"Folder check note for {folder}: {exc}")

def main():
    dbx = get_dropbox()
    topic_files = list_pdf_files(dbx, TOPICS_FOLDER)
    scenario_files = list_pdf_files(dbx, SCENARIOS_FOLDER)
    topic_files.sort(key=lambda f: (topic_number(f.name), f.name.lower()))
    scenario_files.sort(key=lambda f: (scenario_number(f.name), f.name.lower()))

    if len(topic_files) != 33:
        raise RuntimeError(f"Expected 33 topic PDFs in {TOPICS_FOLDER}, found {len(topic_files)}.")
    if len(scenario_files) != 4:
        raise RuntimeError(f"Expected 4 AO scenario PDFs in {SCENARIOS_FOLDER}, found {len(scenario_files)}.")

    sources = [("TOPIC", f) for f in topic_files] + [("SCENARIO", f) for f in scenario_files]
    report = {
        "target_max_pages": MAX_PAGES,
        "paper": "A4 portrait",
        "topic_pdf_count": len(topic_files),
        "scenario_pdf_count": len(scenario_files),
        "documents": [],
        "warnings": [
            "PDF-to-DOCX conversion and OCR may misread equations, symbols, tables, diagrams or reading order.",
            "Manual proofreading is required before publication."
        ]
    }

    converted = []
    for index, (kind, metadata) in enumerate(sources, start=1):
        safe = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(metadata.name).stem)
        local_pdf = WORK / f"{index:02d}_{safe}.pdf"
        ocr_pdf = WORK / f"{index:02d}_{safe}_ocr.pdf"
        docx_path = DOCX_DIR / f"{index:02d}_{safe}.docx"

        log(f"[{index}/37] Downloading {metadata.name}")
        download_pdf(dbx, metadata, local_pdf)

        log(f"[{index}/37] Applying page-level OCR fallback where needed")
        run_ocr(local_pdf, ocr_pdf)

        log(f"[{index}/37] Converting to editable DOCX")
        pdf_to_docx(ocr_pdf, docx_path)
        compact_docx(docx_path)
        converted.append(docx_path)

        try:
            source_doc = fitz.open(str(local_pdf))
            source_pages = len(source_doc)
            source_doc.close()
        except Exception:
            source_pages = None

        report["documents"].append({
            "type": kind,
            "source_name": metadata.name,
            "docx_name": docx_path.name,
            "source_pages": source_pages
        })

    combined_docx = OUT / "SmartNote_Uganda_Physics_Combined.docx"
    log("Merging 37 editable Word documents in topic/AO order")
    merge_docx(converted, combined_docx)

    log("Exporting combined Word document to PDF")
    pdf_path = export_pdf(combined_docx, OUT)
    final_pdf = OUT / OUTPUT_NAME
    shutil.copy2(pdf_path, final_pdf)

    pages, bad_sizes = validate_pdf(final_pdf)
    report.update({
        "final_pdf": OUTPUT_NAME,
        "final_page_count": pages,
        "max_pages": MAX_PAGES,
        "within_page_limit": pages <= MAX_PAGES,
        "invalid_page_sizes": bad_sizes,
        "a4_portrait_valid": len(bad_sizes) == 0
    })

    report_path = OUT / "production_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    ensure_folder(dbx, OUTPUT_FOLDER)
    for path in converted:
        upload_file(dbx, path, OUTPUT_FOLDER + "/" + path.name)
    upload_file(dbx, combined_docx, OUTPUT_FOLDER + "/" + combined_docx.name)
    upload_file(dbx, report_path, OUTPUT_FOLDER + "/production_report.json")
    upload_file(dbx, final_pdf, "/Physics/" + OUTPUT_NAME)

    log(f"Final PDF: {pages} pages; maximum allowed: {MAX_PAGES}")
    log(f"A4 portrait validation: {'PASS' if not bad_sizes else 'FAIL'}")
    if pages > MAX_PAGES:
        raise RuntimeError(
            f"Page limit exceeded: final document is {pages} pages, maximum is {MAX_PAGES}. "
            "No educational content was removed."
        )
    if bad_sizes:
        raise RuntimeError("Some pages are not A4 portrait. See production_report.json.")
    log("SUCCESS: all 37 documents converted, merged, validated and uploaded.")

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        log("ERROR: " + str(exc))
        sys.exit(1)

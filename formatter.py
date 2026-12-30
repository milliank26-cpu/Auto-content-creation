#!/usr/bin/env python3
import os, re, sys, json, argparse
from pathlib import Path
from xml.sax.saxutils import escape
import dropbox, fitz
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

TOPICS="/Physics/UNIFIED PHYSICS"
AOS="/Physics/STANDARD SCENARIOS"

def connect():
    keys=("DROPBOX_APP_KEY","DROPBOX_APP_SECRET","DROPBOX_REFRESH_TOKEN")
    missing=[k for k in keys if not os.getenv(k)]
    if missing: raise RuntimeError("Missing secrets: "+", ".join(missing))
    return dropbox.Dropbox(app_key=os.environ[keys[0]],app_secret=os.environ[keys[1]],oauth2_refresh_token=os.environ[keys[2]])

def list_pdfs(client, folder):
    r=client.files_list_folder(folder); items=list(r.entries)
    while r.has_more:
        r=client.files_list_folder_continue(r.cursor); items.extend(r.entries)
    return [x for x in items if isinstance(x,dropbox.files.FileMetadata) and x.name.lower().endswith(".pdf")]

def download_sources(client, dest):
    topics=list_pdfs(client,TOPICS); aos=list_pdfs(client,AOS)
    def key(x):
        m=re.match(r"\s*(\d+)",x.name)
        return (int(m.group(1)) if m else 9999,x.name.lower())
    topics.sort(key=key); aos.sort(key=lambda x:x.name.lower())
    if len(topics)!=33 or len(aos)!=4:
        raise RuntimeError(f"Expected 33 topic and 4 AO PDFs; found {len(topics)} and {len(aos)}.")
    result=[]
    for item in topics+aos:
        meta,res=client.files_download(item.path_lower)
        path=dest/item.name; path.write_bytes(res.content)
        if path.stat().st_size!=meta.size: raise RuntimeError("Download verification failed: "+item.name)
        result.append((item.name,path))
    return result

def font_setup():
    regular="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    bold="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    if Path(regular).exists() and Path(bold).exists():
        pdfmetrics.registerFont(TTFont("SN",regular)); pdfmetrics.registerFont(TTFont("SNB",bold))
        return "SN","SNB"
    return "Helvetica","Helvetica-Bold"

def major_visual_page(page):
    # Embedded raster images are retained. Vector marks alone are not enough:
    # only substantial vector artwork (>=12% summed bounding-box area) is retained.
    if page.get_images(full=True):
        return True
    area=max(1.0,page.rect.width*page.rect.height)
    drawing_area=0.0
    for drawing in page.get_drawings():
        rect=drawing.get("rect")
        if rect:
            drawing_area += max(0.0,rect.width)*max(0.0,rect.height)
    return drawing_area >= area*0.12

def paragraphs(page):
    raw=page.get_text("text",sort=True).replace("\x00","").replace("\r","\n")
    blocks=re.split(r"\n\s*\n+",raw)
    out=[]
    for block in blocks:
        lines=[re.sub(r"[ \t]+"," ",x).strip() for x in block.splitlines()]
        lines=[x for x in lines if x]
        if lines: out.append(" ".join(lines))
    return out

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--max-pages",type=int,default=int(os.getenv("MAX_PAGES","320")))
    ap.add_argument("--output-name",default=os.getenv("OUTPUT_NAME","SmartNote_Uganda_Physics_A4_Portrait_Compact.pdf"))
    args=ap.parse_args()
    if args.max_pages<1: raise ValueError("max-pages must be positive")
    work=Path("work"); src=work/"sources"; pics=work/"page_images"
    src.mkdir(parents=True,exist_ok=True); pics.mkdir(parents=True,exist_ok=True)
    print("Connecting to Dropbox and downloading source PDFs...")
    files=download_sources(connect(),src)
    regular,bold=font_setup(); styles=getSampleStyleSheet()
    body=ParagraphStyle("SNBody",parent=styles["BodyText"],fontName=regular,fontSize=9.2,leading=11.1,spaceAfter=2.5)
    heading=ParagraphStyle("SNHeading",parent=body,fontName=bold,fontSize=10.1,leading=12,spaceBefore=4,spaceAfter=2,keepWithNext=True)
    story=[]; source_count=0; preserved=0; reflowed=0; source_report=[]
    for name,path in files:
        pdf=fitz.open(path); source_report.append({"file":name,"pages":pdf.page_count})
        story += [Paragraph(escape(name),heading),Spacer(1,2)]
        for page in pdf:
            source_count+=1
            if major_visual_page(page):
                preserved+=1
                pix=page.get_pixmap(matrix=fitz.Matrix(150/72,150/72),alpha=False)
                img_path=pics/f"page_{source_count:04d}.png"; pix.save(img_path)
                img=Image(str(img_path))
                max_w=A4[0]-28*mm; max_h=A4[1]-34*mm
                scale=min(max_w/img.imageWidth,max_h/img.imageHeight)
                img.drawWidth=img.imageWidth*scale; img.drawHeight=img.imageHeight*scale
                story.append(img)
            else:
                reflowed+=1
                for text in paragraphs(page):
                    is_heading=(len(text)<100 and (text.isupper() or re.match(r"^(item|question|scenario)\s*\d+",text,re.I)))
                    story.append(Paragraph(escape(text),heading if is_heading else body))
            story.append(Spacer(1,1.5))
        pdf.close()
    outdir=Path("output"); outdir.mkdir(exist_ok=True); output=outdir/args.output_name
    doc=SimpleDocTemplate(str(output),pagesize=A4,leftMargin=14*mm,rightMargin=14*mm,topMargin=13*mm,bottomMargin=16*mm,title="SmartNote Uganda Physics")
    doc.build(story)
    check=fitz.open(output); output_pages=check.page_count
    invalid=[i+1 for i,p in enumerate(check) if p.rect.width>=p.rect.height or abs(p.rect.width-A4[0])>2 or abs(p.rect.height-A4[1])>2]
    check.close()
    report={"paper_size":"A4","orientation":"Portrait","source_pages":source_count,"output_pages":output_pages,"maximum_pages":args.max_pages,"pages_preserved_as_full_page_images":preserved,"text_only_pages_reflowed":reflowed,"source_documents":source_report,"invalid_page_sizes":invalid,"warning":"Text extraction can change mathematical notation, tables, reading order and typography. Image/artwork pages remain full-page images. Manual proofing is required."}
    (outdir/"production_report.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))
    if invalid: raise RuntimeError("A4 portrait validation failed.")
    if output_pages>args.max_pages: raise RuntimeError(f"{output_pages} pages exceeds the {args.max_pages}-page maximum. Content was not deleted.")
    if reflowed==0: raise RuntimeError("No text-only pages were reflowed. Inspect source PDFs and visual detection.")
    print("SUCCESS:",output)

if __name__=="__main__":
    try: main()
    except Exception as e: print("ERROR:",e,file=sys.stderr); sys.exit(1)

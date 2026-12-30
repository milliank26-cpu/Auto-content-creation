#!/usr/bin/env python3
"""Conservative A4 portrait PDF compactor. Never silently drops source pages."""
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

def dbx():
    names=("DROPBOX_APP_KEY","DROPBOX_APP_SECRET","DROPBOX_REFRESH_TOKEN")
    missing=[n for n in names if not os.getenv(n)]
    if missing: raise RuntimeError("Missing secrets: "+", ".join(missing))
    return dropbox.Dropbox(app_key=os.environ[names[0]],app_secret=os.environ[names[1]],oauth2_refresh_token=os.environ[names[2]])

def files(client, folder):
    r=client.files_list_folder(folder); a=list(r.entries)
    while r.has_more:
        r=client.files_list_folder_continue(r.cursor); a.extend(r.entries)
    return [x for x in a if isinstance(x,dropbox.files.FileMetadata) and x.name.lower().endswith(".pdf")]

def sources(client, dest):
    t=files(client,TOPICS); a=files(client,AOS)
    t.sort(key=lambda x:(int(re.match(r"\s*(\d+)",x.name).group(1)) if re.match(r"\s*(\d+)",x.name) else 999,x.name.lower()))
    a.sort(key=lambda x:x.name.lower())
    if len(t)!=33 or len(a)!=4: raise RuntimeError(f"Expected 33 topic and 4 AO PDFs; found {len(t)} and {len(a)}.")
    out=[]
    for x in t+a:
        _,res=client.files_download(x.path_lower); p=dest/x.name; p.write_bytes(res.content); out.append((x.name,p))
    return out

def font_names():
    regular="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    bold="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    if Path(regular).exists() and Path(bold).exists():
        pdfmetrics.registerFont(TTFont("SN",regular)); pdfmetrics.registerFont(TTFont("SNB",bold)); return "SN","SNB"
    return "Helvetica","Helvetica-Bold"

def extract(page):
    raw=page.get_text("text",sort=True).replace("\x00","")
    chunks=re.split(r"\n\s*\n+",raw.replace("\\r","\\n"))
    result=[]
    for chunk in chunks:
        lines=[re.sub(r"[ \t]+"," ",s).strip() for s in chunk.splitlines()]
        lines=[s for s in lines if s]
        if lines: result.append(" ".join(lines))
    return result

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--max-pages",type=int,default=int(os.getenv("MAX_PAGES","320")))
    ap.add_argument("--output-name",default=os.getenv("OUTPUT_NAME","SmartNote_Uganda_Physics_A4_Portrait_Compact.pdf"))
    args=ap.parse_args()
    work=Path("work"); srcdir=work/"sources"; imgs=work/"page_images"
    srcdir.mkdir(parents=True,exist_ok=True); imgs.mkdir(parents=True,exist_ok=True)
    print("Downloading original Dropbox PDFs...")
    docs=sources(dbx(),srcdir)
    regular,bold=font_names(); ss=getSampleStyleSheet()
    body=ParagraphStyle("SNBody",parent=ss["BodyText"],fontName=regular,fontSize=9.2,leading=11.2,spaceAfter=3)
    head=ParagraphStyle("SNHead",parent=body,fontName=bold,fontSize=10.2,leading=12,spaceBefore=5,spaceAfter=2,keepWithNext=True)
    story=[]; report=[]; source_pages=visual=flowed=0
    for name,path in docs:
        pdf=fitz.open(path); report.append({"file":name,"pages":pdf.page_count})
        story += [Paragraph(escape(name),head),Spacer(1,3)]
        for pg in pdf:
            source_pages+=1
            # Conservative preservation: any image/vector page is retained intact as a page image.
            if pg.get_images(full=True) or pg.get_drawings():
                visual+=1; pix=pg.get_pixmap(matrix=fitz.Matrix(150/72,150/72),alpha=False)
                ip=imgs/f"page_{source_pages:04}.png"; pix.save(ip)
                im=Image(str(ip)); mw=A4[0]-28*mm; mh=A4[1]-34*mm
                scale=min(mw/im.imageWidth,mh/im.imageHeight)
                im.drawWidth=im.imageWidth*scale; im.drawHeight=im.imageHeight*scale
                story.append(im)
            else:
                flowed+=1
                for text in extract(pg):
                    ishead=(len(text)<100 and (text.isupper() or re.match(r"^(item|question|scenario)\s*\d+",text,re.I)))
                    story.append(Paragraph(escape(text),head if ishead else body))
            story.append(Spacer(1,2))
        pdf.close()
    outdir=Path("output"); outdir.mkdir(exist_ok=True); out=outdir/args.output_name
    doc=SimpleDocTemplate(str(out),pagesize=A4,leftMargin=14*mm,rightMargin=14*mm,topMargin=13*mm,bottomMargin=16*mm,title="SmartNote Uganda Physics")
    doc.build(story)
    check=fitz.open(out); count=check.page_count
    bad=[i+1 for i,p in enumerate(check) if p.rect.width>=p.rect.height or abs(p.rect.width-A4[0])>2 or abs(p.rect.height-A4[1])>2]
    check.close()
    result={"paper":"A4","orientation":"Portrait","source_pages":source_pages,"output_pages":count,"maximum_pages":args.max_pages,"source_documents":report,"pages_preserved_as_full_page_images":visual,"text_only_pages_reflowed":flowed,"invalid_page_sizes":bad,"warning":"Pages with images/vector drawings are preserved as page images and not reflowed. Text extraction may alter equations, tables, reading order or typography. Manually inspect before printing."}
    (outdir/"production_report.json").write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))
    if bad: raise RuntimeError("A4 portrait page validation failed.")
    if count>args.max_pages: raise RuntimeError(f"Output has {count} pages, exceeding {args.max_pages}. No content was deleted to force the target.")
    print("Created",out)

if __name__=="__main__":
    try: main()
    except Exception as e: print("ERROR:",e,file=sys.stderr); sys.exit(1)

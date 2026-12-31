import os, re, json, shutil, subprocess, sys
from pathlib import Path
from io import BytesIO
import dropbox, fitz
from docx import Document
from docx.shared import Mm, Pt, Inches
from docx.enum.text import WD_LINE_SPACING
from docx.enum.section import WD_SECTION
from docxcompose.composer import Composer

TOPICS_FOLDER=os.getenv('TOPICS_FOLDER','/Physics/UNIFIED PHYSICS')
SCENARIOS_FOLDER=os.getenv('SCENARIOS_FOLDER','/Physics/STANDARD SCENARIOS')
OUTPUT_FOLDER=os.getenv('OUTPUT_FOLDER','/Physics/EDITABLE DOCX')
MAX_PAGES=int(os.getenv('MAX_PAGES','320'))
OUTPUT_NAME=os.getenv('OUTPUT_NAME','SmartNote_Uganda_Physics_320p_A4_Portrait.pdf')
WORK=Path('work'); OUT=Path('output'); DOCX_DIR=OUT/'docx'
for p in (WORK,OUT,DOCX_DIR): p.mkdir(exist_ok=True,parents=True)

def log(s): print(s,flush=True)
def get_dbx():
    keys=['DROPBOX_APP_KEY','DROPBOX_APP_SECRET','DROPBOX_REFRESH_TOKEN']
    missing=[k for k in keys if not os.getenv(k)]
    if missing: raise RuntimeError('Missing GitHub secrets: '+', '.join(missing))
    return dropbox.Dropbox(app_key=os.environ[keys[0]],app_secret=os.environ[keys[1]],oauth2_refresh_token=os.environ[keys[2]],timeout=180)
def list_pdfs(dbx,folder):
    result=dbx.files_list_folder(folder); entries=list(result.entries)
    while result.has_more:
        result=dbx.files_list_folder_continue(result.cursor); entries.extend(result.entries)
    return [x for x in entries if isinstance(x,dropbox.files.FileMetadata) and x.name.lower().endswith('.pdf')]
def topic_no(n):
    m=re.match(r'\s*(\d+)',n); return int(m.group(1)) if m else 9999
def ao_no(n):
    m=re.search(r'ao\s*([1-4])',n,re.I); return int(m.group(1)) if m else 99
def ocr_pdf(src,dst):
    # OCR only pages that lack a text layer; text-bearing pages are retained.
    subprocess.run(['ocrmypdf','--skip-text','--deskew','--rotate-pages','--optimize','1',str(src),str(dst)],check=True)

def set_page(doc,margin_mm,font_pt,line=1.0,after_pt=1):
    for sec in doc.sections:
        sec.page_width=Mm(210); sec.page_height=Mm(297)
        sec.top_margin=Mm(margin_mm); sec.bottom_margin=Mm(margin_mm)
        sec.left_margin=Mm(13); sec.right_margin=Mm(13)
        sec.header_distance=Mm(5); sec.footer_distance=Mm(5)
    normal=doc.styles['Normal']; normal.font.name='Arial'; normal.font.size=Pt(font_pt)
    normal.paragraph_format.space_before=Pt(0); normal.paragraph_format.space_after=Pt(after_pt)
    normal.paragraph_format.line_spacing=line

def add_text_block(doc,block,font_pt):
    p=doc.add_paragraph()
    p.paragraph_format.space_before=Pt(0); p.paragraph_format.space_after=Pt(1)
    p.paragraph_format.line_spacing=1.0
    for line in block.get('lines',[]):
        for span in line.get('spans',[]):
            txt=span.get('text','')
            if not txt: continue
            r=p.add_run(txt)
            r.font.name='Arial'
            original=span.get('size',font_pt)
            r.font.size=Pt(max(6.5,min(font_pt, float(original) if original else font_pt)))
            flags=span.get('flags',0)
            if flags & 16: r.bold=True
            if flags & 2: r.italic=True
        p.add_run(' ')
    if not p.text.strip():
        p._element.getparent().remove(p._element)

def add_image_block(doc,block,page_rect,stats):
    # Keep meaningful inline figures, but do not reinsert a full-page scan as a
    # giant background: OCR text from that page is already extracted separately.
    x0,y0,x1,y1=block.get('bbox',(0,0,0,0)); w=max(0,x1-x0); h=max(0,y1-y0)
    page_area=max(1,page_rect.width*page_rect.height)
    if (w*h)/page_area > 0.78:
        stats['full_page_scan_images_skipped']+=1
        return
    data=block.get('image')
    if not data: return
    try:
        p=doc.add_paragraph(); p.paragraph_format.space_before=Pt(0); p.paragraph_format.space_after=Pt(1)
        max_width=Inches(6.8)
        p.add_run().add_picture(BytesIO(data),width=max_width if w>page_rect.width*0.88 else Inches(min(6.8,max(0.7,6.8*w/page_rect.width))))
        stats['image_blocks_preserved']+=1
    except Exception:
        stats['image_blocks_failed']+=1

def reflow_pdf_to_docx(pdf_path,docx_path,font_pt):
    pdf=fitz.open(str(pdf_path)); doc=Document(); set_page(doc,10,font_pt,1.0,1)
    stats={'pages_read':len(pdf),'image_blocks_preserved':0,'image_blocks_failed':0,'full_page_scan_images_skipped':0,'text_blocks':0}
    for pi,page in enumerate(pdf):
        blocks=page.get_text('dict',sort=True).get('blocks',[])
        # PyMuPDF sort orders top-to-bottom, then left-to-right. No page break
        # is inserted, so short pages flow into the next page's content.
        for b in blocks:
            if b.get('type')==0:
                add_text_block(doc,b,font_pt); stats['text_blocks']+=1
            elif b.get('type')==1:
                add_image_block(doc,b,page.rect,stats)
    pdf.close(); doc.save(str(docx_path)); return stats

def merge_docs(paths,dest,font_pt,margin_mm):
    master=Document(str(paths[0])); composer=Composer(master)
    for p in paths[1:]: composer.append(Document(str(p)))
    composer.save(str(dest))
    d=Document(str(dest)); set_page(d,margin_mm,font_pt,0.98,0.5)
    # Normalise paragraphs throughout merged document; retain bold/italic emphasis.
    for p in d.paragraphs:
        p.paragraph_format.space_before=Pt(0); p.paragraph_format.space_after=Pt(0.5); p.paragraph_format.line_spacing=0.98
        for r in p.runs:
            r.font.name='Arial'
            if r.font.size is None or r.font.size.pt>font_pt: r.font.size=Pt(font_pt)
    d.save(str(dest))
def export_pdf(docx_path,outdir):
    profile=WORK/'lo_profile'
    subprocess.run(['libreoffice','-env:UserInstallation=file://'+str(profile.resolve()),'--headless','--convert-to','pdf','--outdir',str(outdir),str(docx_path)],check=True,timeout=1800)
    pdf=outdir/(docx_path.stem+'.pdf')
    if not pdf.exists(): raise RuntimeError('LibreOffice did not create '+str(pdf))
    return pdf
def validate(pdf_path):
    d=fitz.open(str(pdf_path)); n=len(d); bad=[]
    for i,p in enumerate(d):
        r=p.rect
        if abs(r.width-595.276)>3 or abs(r.height-841.89)>3: bad.append({'page':i+1,'width':round(r.width,2),'height':round(r.height,2)})
    d.close(); return n,bad
def upload(dbx,local,remote):
    with open(local,'rb') as f: dbx.files_upload(f.read(),remote,mode=dropbox.files.WriteMode.overwrite,mute=True)
def ensure_folder(dbx,path):
    try: dbx.files_create_folder_v2(path)
    except dropbox.exceptions.ApiError as e:
        if 'conflict' not in str(e).lower() and 'already' not in str(e).lower(): log('Folder note: '+str(e))

def main():
    dbx=get_dbx(); topics=sorted(list_pdfs(dbx,TOPICS_FOLDER),key=lambda x:(topic_no(x.name),x.name.lower()))
    aos=sorted(list_pdfs(dbx,SCENARIOS_FOLDER),key=lambda x:(ao_no(x.name),x.name.lower()))
    if len(topics)!=33 or len(aos)!=4: raise RuntimeError(f'Expected 33 topic PDFs and 4 AO PDFs; found {len(topics)} and {len(aos)}.')
    sources=[('TOPIC',x) for x in topics]+[('SCENARIO',x) for x in aos]
    report={'target_max_pages':MAX_PAGES,'paper':'A4 portrait','method':'continuous text/image-block reflow; no forced source-page breaks','documents':[],'attempts':[],'warnings':['Reflow can change reading order in complex columns/tables.','Inline figures are preserved where extractable; full-page scan backgrounds are not duplicated because OCR text is extracted.','Check equations, diagrams, tables and reading order before publication.']}
    converted=[]
    for i,(kind,meta) in enumerate(sources,1):
        safe=re.sub(r'[^A-Za-z0-9._-]+','_',Path(meta.name).stem)
        src=WORK/f'{i:02d}_{safe}.pdf'; ocr=WORK/f'{i:02d}_{safe}_ocr.pdf'; out=DOCX_DIR/f'{i:02d}_{safe}.docx'
        log(f'[{i}/37] Downloading {meta.name}'); dbx.files_download_to_file(str(src),meta.path_lower)
        log(f'[{i}/37] OCR fallback and page-level text preparation'); ocr_pdf(src,ocr)
        # Base editable copy at 9 pt; later candidates are generated from these PDFs.
        stats=reflow_pdf_to_docx(ocr,out,9); converted.append(out)
        pdfdoc=fitz.open(str(src)); source_pages=len(pdfdoc); pdfdoc.close()
        report['documents'].append({'type':kind,'source_name':meta.name,'source_pages':source_pages,'docx_name':out.name,**stats})
    # Automatic compactness ladder. Content is never deleted; only typography,
    # spacing and margins are adjusted. Keep best attempt even if limit is missed.
    best=None; best_pages=10**9; best_pdf=None; best_docx=None
    ladder=[(9,10),(8.5,9),(8,8),(7.5,7)]
    for pass_no,(font,margin) in enumerate(ladder,1):
        candidate=OUT/f'SmartNote_Physics_candidate_{pass_no}.docx'
        merge_docs(converted,candidate,font,margin)
        pdf=export_pdf(candidate,OUT); pages,bad=validate(pdf)
        report['attempts'].append({'pass':pass_no,'font_pt':font,'vertical_margin_mm':margin,'page_count':pages,'a4_portrait_valid':not bad})
        log(f'Optimisation pass {pass_no}: {pages} pages at {font} pt / {margin} mm margins')
        if pages<best_pages and not bad: best_pages=pages; best_pdf=pdf; best_docx=candidate
        if pages<=MAX_PAGES and not bad:
            log('320-page target reached; stopping optimisation.')
            break
    if best_pdf is None: raise RuntimeError('No valid A4 portrait candidate was produced.')
    final_pdf=OUT/OUTPUT_NAME; shutil.copy2(best_pdf,final_pdf)
    combined=OUT/'SmartNote_Uganda_Physics_Combined.docx'; shutil.copy2(best_docx,combined)
    final_pages,bad=validate(final_pdf)
    report.update({'final_pdf':OUTPUT_NAME,'final_page_count':final_pages,'max_pages':MAX_PAGES,'within_page_limit':final_pages<=MAX_PAGES,'a4_portrait_valid':not bad,'invalid_page_sizes':bad,'best_candidate_docx':best_docx.name})
    rp=OUT/'production_report.json'; rp.write_text(json.dumps(report,indent=2),encoding='utf-8')
    ensure_folder(dbx,OUTPUT_FOLDER)
    for p in converted: upload(dbx,p,OUTPUT_FOLDER+'/'+p.name)
    upload(dbx,combined,OUTPUT_FOLDER+'/'+combined.name); upload(dbx,rp,OUTPUT_FOLDER+'/production_report.json'); upload(dbx,final_pdf,'/Physics/'+OUTPUT_NAME)
    log(f'Final best result: {final_pages} pages; maximum {MAX_PAGES}; A4 portrait valid={not bad}')
    if final_pages>MAX_PAGES:
        raise RuntimeError(f'All safe reflow/compactness passes completed. Best result is {final_pages} pages, above {MAX_PAGES}. Content was not removed; see production_report.json.')
    log('SUCCESS: 320-page maximum achieved with content retained.')
if __name__=='__main__':
    try: main()
    except Exception as e: log('ERROR: '+str(e)); sys.exit(1)

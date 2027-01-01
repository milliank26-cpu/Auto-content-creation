import os,re,json,sqlite3,tempfile,pathlib,hashlib
from datetime import datetime,timezone
import requests,dropbox
from docx import Document

SRC=os.getenv("SOURCE_FOLDER","/SmartNote/Scenario Sources")
DST=os.getenv("OUTPUT_FOLDER","/SmartNote/Scenario Refined")
MODEL=os.getenv("GEMINI_MODEL","gemini-2.5-flash")
LIMIT=int(os.getenv("MAX_SCENARIOS_PER_RUN","40"))
pathlib.Path("state").mkdir(exist_ok=True); pathlib.Path("output").mkdir(exist_ok=True)
DB="state/register.sqlite3"

MASTER="""You are the Smart Note Uganda Scenario Refiner. Edit existing Uganda Advanced Secondary Physics scenarios from SPCDC Standard Scenario Generator V1.2 or Topical Scenario Generator V2.1.

NON-NEGOTIABLE: Remove unnecessary wording, not necessary meaning. Never generate, redesign, simplify Physics, add explanations, or weaken difficulty. If uncertain, preserve original and return NEEDS_REVIEW.

Preserve all scientific facts; numerical values, units, symbols, signs, significant figures and ranges; objects and quantities per object; conditions, sequence, timing, causal links, characters, roles, actions, measurements, constraints, constants, assumptions, data and intended uses; Ugandan context and application; concepts and topic contributions; exactly tasks (a) and (b), their order, wording, pattern and expected evidence; safety and metadata. Never invent facts. Never remove information needed for calculation, derivation, interpretation, explanation, prediction, evaluation or recommendation. Do not summarize or turn narrative into a bare data list. Do not alter either task. If no safe reduction exists, return NO_CHANGE.

STANDARD_V1_2: preserve assigned construct; five to seven distinct topics for AO1/AO2/AO3; for AO4 preserve all three parent topics and five to seven defensible content areas; preserve one continuous causal physical situation and meaningful topic contributions.

TOPICAL_V2_1: preserve assigned topic and outcome cluster; exactly two tasks; task (a) approved A1-A18 pattern; task (b) approved B1-B18 pattern and distinct connected application; do not add nested subparts or change task structure.

Make the smallest safe edits. PASS only if every preservation check is PASS. If any check FAIL or UNCERTAIN, return original unchanged and NEEDS_REVIEW or REJECT. Do not expose hidden reasoning. Return valid JSON only with keys status, generator_type, scenario_id, original_text, refined_text, original_word_count, refined_word_count, words_saved, reduction_percent, preservation_checks, edit_log, review_reason, qa_summary. Status must be PASS, NO_CHANGE, NEEDS_REVIEW or REJECT. For non-PASS, refined_text must exactly equal original_text.
"""

def wc(s): return len(re.findall(r"\b[\w’'-]+\b",s))
def main():
    for k in ("DROPBOX_APP_KEY","DROPBOX_APP_SECRET","DROPBOX_REFRESH_TOKEN","GEMINI_API_KEY"):
        if not os.getenv(k): raise RuntimeError("Missing GitHub secret "+k)
    c=sqlite3.connect(DB)
    c.execute("""CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,path TEXT,rev TEXT,name TEXT,status TEXT,ow INTEGER,rw INTEGER,saved INTEGER,pct REAL,reason TEXT,updated TEXT)""")
    c.commit()
    dbx=dropbox.Dropbox(app_key=os.environ["DROPBOX_APP_KEY"],app_secret=os.environ["DROPBOX_APP_SECRET"],oauth2_refresh_token=os.environ["DROPBOX_REFRESH_TOKEN"],timeout=180)
    entries=[]; r=dbx.files_list_folder(SRC,recursive=True); entries+=r.entries
    while r.has_more:
        r=dbx.files_list_folder_continue(r.cursor); entries+=r.entries
    items=sorted([x for x in entries if isinstance(x,dropbox.files.FileMetadata) and pathlib.Path(x.name).suffix.lower() in (".txt",".docx")],key=lambda x:x.path_lower)
    done=0; quota=False
    for f in items:
        if done>=LIMIT: break
        old=c.execute("SELECT status,rev FROM jobs WHERE id=?",(f.id,)).fetchone()
        if old and old[0] in ("PASS","NO_CHANGE","NEEDS_REVIEW","REJECT") and old[1]==f.rev: continue
        c.execute("INSERT OR REPLACE INTO jobs(id,path,rev,name,status,updated) VALUES(?,?,?,?,?,?)",(f.id,f.path_display,f.rev,f.name,"PROCESSING",datetime.now(timezone.utc).isoformat())); c.commit()
        ext=pathlib.Path(f.name).suffix.lower(); local=pathlib.Path(tempfile.gettempdir())/(hashlib.sha1(f.id.encode()).hexdigest()+ext)
        dbx.files_download_to_file(str(local),f.path_lower)
        if ext==".txt": original=local.read_text(encoding="utf-8-sig")
        else:
            d=Document(str(local)); original="\n".join(p.text for p in d.paragraphs)
            for t in d.tables:
                for row in t.rows: original+="\n"+" | ".join(cell.text for cell in row.cells)
        p=f.path_lower
        gt="STANDARD_V1_2" if ("standard" in p or re.search(r"ao[1-4]",p)) else ("TOPICAL_V2_1" if "topical" in p else "UNKNOWN")
        if gt=="UNKNOWN":
            result={"status":"NEEDS_REVIEW","generator_type":"UNKNOWN","refined_text":original,"review_reason":"Generator type not explicit in source path."}
        else:
            prompt=MASTER+"\n\nINPUT JSON:\n"+json.dumps({"generator_type":gt,"scenario_id":f.id,"original_scenario_text":original},ensure_ascii=False)
            url=f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
            resp=requests.post(url,params={"key":os.environ["GEMINI_API_KEY"]},json={"contents":[{"parts":[{"text":prompt}]}],"generationConfig":{"temperature":0.1,"responseMimeType":"application/json"}},timeout=180)
            if resp.status_code in (429,503):
                c.execute("UPDATE jobs SET status='PAUSED_QUOTA',reason=?,updated=? WHERE id=?",(resp.text[:800],datetime.now(timezone.utc).isoformat(),f.id));c.commit();quota=True;break
            resp.raise_for_status()
            result=json.loads(resp.json()["candidates"][0]["content"]["parts"][0]["text"])
        status=result.get("status","NEEDS_REVIEW")
        if status not in ("PASS","NO_CHANGE","NEEDS_REVIEW","REJECT"): status="NEEDS_REVIEW"
        checks=result.get("preservation_checks",{})
        if status=="PASS" and (not checks or any(v!="PASS" for v in checks.values())): status="NEEDS_REVIEW"
        refined=result.get("refined_text",original) if status=="PASS" else original
        if status=="PASS" and wc(refined)>=wc(original): status="NO_CHANGE"; refined=original
        ow,rw=wc(original),wc(refined); saved=max(0,ow-rw); pct=round(saved*100/ow,2) if ow else 0
        stem=re.sub(r"[^A-Za-z0-9._-]+","_",pathlib.Path(f.name).stem)
        outname=stem+"_REFINED"+ext; outpath=DST.rstrip("/")+"/"+outname
        outlocal=pathlib.Path("output")/outname
        if ext==".txt": outlocal.write_text(refined,encoding="utf-8")
        else:
            od=Document()
            for line in refined.splitlines(): od.add_paragraph(line)
            od.save(outlocal)
        dbx.files_upload(outlocal.read_bytes(),outpath,mode=dropbox.files.WriteMode.overwrite)
        result.update({"status":status,"generator_type":gt,"original_text":original,"refined_text":refined,"original_word_count":ow,"refined_word_count":rw,"words_saved":saved,"reduction_percent":pct})
        qapath=pathlib.Path("output")/(stem+"_QA.json"); qapath.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
        dbx.files_upload(qapath.read_bytes(),DST.rstrip("/")+"/"+qapath.name,mode=dropbox.files.WriteMode.overwrite)
        c.execute("UPDATE jobs SET status=?,ow=?,rw=?,saved=?,pct=?,reason=?,updated=? WHERE id=?",(status,ow,rw,saved,pct,result.get("review_reason",""),datetime.now(timezone.utc).isoformat(),f.id));c.commit();done+=1
    rows=c.execute("SELECT status,COUNT(*),SUM(ow),SUM(rw),SUM(saved) FROM jobs GROUP BY status").fetchall()
    report={"run_time":datetime.now(timezone.utc).isoformat(),"source_files_found":len(items),"processed_this_run":done,"quota_paused":quota,"statuses":{x[0]:{"count":x[1],"original_words":x[2] or 0,"refined_words":x[3] or 0,"words_saved":x[4] or 0} for x in rows}}
    pathlib.Path("output/run_report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    unfinished=c.execute("SELECT COUNT(*) FROM jobs WHERE status IN ('PROCESSING','ERROR','PAUSED_QUOTA')").fetchone()[0]
    terminal=c.execute("SELECT COUNT(*) FROM jobs WHERE status IN ('PASS','NO_CHANGE','NEEDS_REVIEW','REJECT')").fetchone()[0]
    if terminal<len(items) and not quota: pathlib.Path("state/continue.flag").write_text("continue")
    else: pathlib.Path("state/continue.flag").unlink(missing_ok=True)
    print(json.dumps(report,indent=2)); c.close()
if __name__=="__main__": main()

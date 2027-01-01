import os,re,json,sqlite3,tempfile,pathlib,hashlib,collections
from datetime import datetime,timezone
import requests,dropbox
from docx import Document

SOURCE=os.getenv("SOURCE_FILE","/MILLENIAL A LEVEL PHYSICS SCENARIO BANK.docx")
OUTPUT=os.getenv("OUTPUT_FILE","/SmartNote UG/Scenario Refiner Output/SmartNote_Physics_Scenario_Bank_REFINED.docx")
REPORT=os.getenv("REPORT_FILE","/SmartNote UG/Scenario Refiner Output/Build02_QA_Report.json")
MODEL=os.getenv("GEMINI_MODEL","gemini-2.5-flash")
LIMIT=int(os.getenv("MAX_SCENARIOS_PER_RUN","10"))
DB="state/master_refiner.sqlite3"

A=[
"Analyse the information presented to address the concerns raised by [character].",
"Analyse the information and address the challenges arising in the scenario.",
"Assist [character A] and [character B] in resolving their concerns.",
"As a Physics student who was involved in/witnessed [incident], help those involved address their concerns.",
"Address the concerns raised by [character] regarding [situation or event].",
"Examine the circumstances surrounding [event] and advise [character] accordingly.",
"Use the information presented to help [character] resolve the disagreement with [character B].",
"Assess the situation and provide [character] with a suitable Physics-based solution.",
"Help [character] establish whether the claim made by [character B] is physically justified.",
"Investigate the circumstances presented and advise [character] on a suitable way forward.",
"As a Physics student consulted by [character], address the problem they have encountered.",
"Examine the observations made by [character] and address the concerns arising from them.",
"Resolve the disagreement between [character A] and [character B] using the information presented.",
"Advise [character] on the suitability of the arrangement described in the scenario.",
"Establish the physical explanation for the observation reported by [character] and address their concern.",
"Respond to the concerns raised by [character] using the evidence presented in the scenario.",
"Assess the claims made by those involved and advise [character] on the physically justified conclusion.",
"As a student of Physics present during [event], assist [character] in resolving the situation."
]
B=[
"Assess the proposal made by [character] and advise [other character] on its suitability.",
"Assess the proposed modification to [device/arrangement] and advise whether it would achieve the intended result.",
"Explain the working principle of a suitable device that could address [the established need].",
"Recommend a suitable device or system that could help [character] overcome the challenge.",
"Advise [character] on a suitable arrangement for achieving [specified purpose].",
"Assess the mode of operation of the system proposed by [character] and advise on its effectiveness.",
"Advise [character] on how [device/vessel/arrangement] could be modified to minimise [specified unwanted effect].",
"Evaluate the alternative arrangement suggested by [character] and advise whether it is physically appropriate.",
"Explain how a suitable device could be used to address [the established problem].",
"Assess the suggestion made by [character] and recommend a more suitable alternative where necessary.",
"Recommend a suitable method of achieving [specified outcome] and explain its physical basis.",
"Assess the suitability of [device/system] for the conditions described in the scenario.",
"Advise [character] on the changes required to minimise [specified unwanted effect].",
"Explain how [device/system] could be adapted to achieve [specified purpose].",
"Evaluate the likely effectiveness of [character]'s proposed solution under the stated conditions.",
"Recommend a suitable material or arrangement for [specified application] and justify its suitability.",
"Explain the operating principle of [device], which could perform [specific role established by the scenario].",
"Assess whether the method suggested by [character] is appropriate for the circumstances described."
]

PROMPT = """You are SmartNote Build 02, a conservative editor of Uganda Advanced Secondary Physics scenarios.
The input is one scenario represented as an ordered list of Word paragraphs.

OBJECTIVE
Shorten unnecessary narrative wording without losing educational meaning. Also audit Task (a) and Task (b) against the approved generator pattern libraries. A non-compliant task must be replaced by the best-fitting approved pattern; do not merely shorten it and leave the violation. Keep a compliant task unchanged unless a minimal grammar correction is needed.

GENERATOR IDENTIFICATION
Identify TOPICAL_V2_1 or STANDARD_V1_2 from the scenario's actual design and supplied heading context. Topical V2.1 is topic/outcome-cluster-led. Standard V1.2 is construct-led and multi-topic integrated (normally five to seven distinct topic contributions; AO4 has its own content-area rule). Do not infer from section A/B alone. If uncertain, use UNKNOWN and NEEDS_REVIEW.

TASK RULES
Both generators require exactly two tasks, (a) and (b), using one approved A pattern and one approved B pattern. Task (a) resolves the main problem. Task (b) is a distinct, connected application within the relevant learning scope. No task (c), nested subparts, extra subquestions or invented task format. Select only from the exact libraries below. Replace bracketed placeholders and make only minimal grammatical adjustments. If no pattern safely fits, preserve the original scenario and return NEEDS_REVIEW.

PRESERVATION
Preserve every scientific fact, numerical value, unit, symbol, sign, condition, object, quantity, relationship, causal link, sequence, character role, constraint, assumption and intended assessment demand. Do not add facts, remove necessary facts, solve the problem in the narrative, or weaken the Physics. If uncertain, return NEEDS_REVIEW and the original paragraphs.

OUTPUT
Return JSON only with keys: status (PASS, NO_CHANGE, NEEDS_REVIEW), generator_type, pattern_a, pattern_b, refined_paragraphs, reason, checks.
refined_paragraphs MUST have exactly the same number and order as source_paragraphs. PASS only when task compliance and preservation checks pass and a useful safe improvement has been made. NO_CHANGE when the scenario already complies and needs no shortening. NEEDS_REVIEW when uncertain; then return source_paragraphs unchanged.

APPROVED TASK A PATTERNS
""" + "\n".join(f"A{i+1}. {p}" for i,p in enumerate(A)) + """

APPROVED TASK B PATTERNS
""" + "\n".join(f"B{i+1}. {p}" for i,p in enumerate(B))

def word_count(s): return len(re.findall(r"\b[\w’'-]+\b",s))
def numeric_tokens(s):
    return collections.Counter(re.findall(r"(?<![A-Za-z])[-+]?\d+(?:\.\d+)?",s))

def pattern_match(task, patterns):
    task=re.sub(r"^\s*\([ab]\)\s*","",task.strip(),flags=re.I)
    task=re.sub(r"\s+"," ",task).strip().rstrip(".")
    for idx,pat in enumerate(patterns,1):
        pieces=re.split(r"(\[[^\]]+\])",pat)
        rx="^"+"".join("(.+?)" if p.startswith("[") and p.endswith("]") else re.escape(p) for p in pieces)+"[.!]?$"
        if re.fullmatch(rx,task,re.I):
            return idx
    return None

def call_gemini(api_key,payload):
    url=f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
    response=requests.post(url,params={"key":api_key},
        json={"contents":[{"parts":[{"text":PROMPT+"\n\nINPUT JSON:\n"+json.dumps(payload,ensure_ascii=False)}]}],
              "generationConfig":{"temperature":0.1,"responseMimeType":"application/json"}},timeout=180)
    if response.status_code in (429,503):
        raise RuntimeError("QUOTA: "+response.text[:500])
    response.raise_for_status()
    return json.loads(response.json()["candidates"][0]["content"]["parts"][0]["text"])

def main():
    for key in ("DROPBOX_APP_KEY","DROPBOX_APP_SECRET","DROPBOX_REFRESH_TOKEN","GEMINI_API_KEY"):
        if not os.getenv(key): raise RuntimeError("Missing GitHub secret: "+key)
    pathlib.Path("state").mkdir(exist_ok=True); pathlib.Path("output").mkdir(exist_ok=True)
    db=sqlite3.connect(DB)
    db.execute("""CREATE TABLE IF NOT EXISTS scenarios(
        idx INTEGER PRIMARY KEY, source_hash TEXT, status TEXT, paragraphs TEXT,
        generator TEXT, reason TEXT, updated TEXT)""")
    db.commit()
    client=dropbox.Dropbox(app_key=os.environ["DROPBOX_APP_KEY"],app_secret=os.environ["DROPBOX_APP_SECRET"],
        oauth2_refresh_token=os.environ["DROPBOX_REFRESH_TOKEN"],timeout=180)
    source_local=pathlib.Path(tempfile.gettempdir())/"smartnote_scenario_master.docx"
    client.files_download_to_file(str(source_local),SOURCE)
    original=Document(str(source_local))
    paragraphs=original.paragraphs
    starts=[i for i,p in enumerate(paragraphs) if re.fullmatch(r"\s*ITEM\s+\d+\s*",p.text,re.I)]
    if not starts: raise RuntimeError("No ITEM headings found in the master document.")
    bounds=[(start,starts[n+1] if n+1<len(starts) else len(paragraphs)) for n,start in enumerate(starts)]
    done=0; quota=False
    for index,(start,end) in enumerate(bounds):
        if done>=LIMIT: break
        source_paras=[p.text for p in paragraphs[start:end]]
        source_text="\n".join(source_paras).strip()
        if not source_text: continue
        digest=hashlib.sha256(source_text.encode()).hexdigest()
        old=db.execute("SELECT status,source_hash FROM scenarios WHERE idx=?",(index,)).fetchone()
        if old and old[0] in ("PASS","NO_CHANGE","NEEDS_REVIEW") and old[1]==digest: continue
        context="\n".join(p.text for p in paragraphs[max(0,start-6):start])
        try:
            result=call_gemini(os.environ["GEMINI_API_KEY"],{
                "scenario_number_in_master":index+1,"source_paragraphs":source_paras,
                "preceding_heading_context":context})
        except RuntimeError as exc:
            if str(exc).startswith("QUOTA:"): quota=True; break
            raise
        status=result.get("status","NEEDS_REVIEW")
        refined=result.get("refined_paragraphs",source_paras)
        if not isinstance(refined,list) or len(refined)!=len(source_paras):
            status="NEEDS_REVIEW"; refined=source_paras
        refined=[str(v) for v in refined]
        if numeric_tokens(source_text)!=numeric_tokens("\n".join(refined)):
            status="NEEDS_REVIEW"; refined=source_paras
        generator=result.get("generator_type","UNKNOWN")
        task_a=next((p for p in refined if re.match(r"^\s*\(a\)",p,re.I)),"")
        task_b=next((p for p in refined if re.match(r"^\s*\(b\)",p,re.I)),"")
        pa=pattern_match(task_a,A) if task_a else None
        pb=pattern_match(task_b,B) if task_b else None
        if generator not in ("TOPICAL_V2_1","STANDARD_V1_2") or pa is None or pb is None:
            status="NEEDS_REVIEW"; refined=source_paras
        if status not in ("PASS","NO_CHANGE","NEEDS_REVIEW"): status="NEEDS_REVIEW"; refined=source_paras
        if status=="PASS" and word_count("\n".join(refined))>=word_count(source_text):
            status="NO_CHANGE"; refined=source_paras
        if status=="NEEDS_REVIEW": refined=source_paras
        for offset,value in enumerate(refined): paragraphs[start+offset].text=value
        db.execute("INSERT OR REPLACE INTO scenarios VALUES(?,?,?,?,?,?,?)",
            (index,digest,status,json.dumps(refined,ensure_ascii=False),generator,
             str(result.get("reason",""))[:1000],datetime.now(timezone.utc).isoformat()))
        db.commit(); done+=1
    # Rebuild from the untouched source and apply every saved, source-matching accepted scenario.
    output_doc=Document(str(source_local))
    output_paras=output_doc.paragraphs
    out_starts=[i for i,p in enumerate(output_paras) if re.fullmatch(r"\s*ITEM\s+\d+\s*",p.text,re.I)]
    for idx,digest,status,values in db.execute("SELECT idx,source_hash,status,paragraphs FROM scenarios ORDER BY idx"):
        if status not in ("PASS","NO_CHANGE") or idx>=len(out_starts): continue
        a=out_starts[idx]; b=out_starts[idx+1] if idx+1<len(out_starts) else len(output_paras)
        vals=json.loads(values)
        if len(vals)==b-a:
            for offset,value in enumerate(vals): output_paras[a+offset].text=value
    outpath=pathlib.Path("output/SmartNote_Physics_Scenario_Bank_REFINED.docx")
    output_doc.save(outpath)
    output_parent=str(pathlib.PurePosixPath(OUTPUT).parent)
    report_parent=str(pathlib.PurePosixPath(REPORT).parent)
    for folder in sorted({output_parent,report_parent}):
        try:
            client.files_create_folder_v2(folder)
        except dropbox.exceptions.ApiError:
            pass
    client.files_upload(outpath.read_bytes(),OUTPUT,mode=dropbox.files.WriteMode.overwrite)
    counts=dict(db.execute("SELECT status,COUNT(*) FROM scenarios GROUP BY status").fetchall())
    report={"source":SOURCE,"output":OUTPUT,"scenarios_detected":len(starts),
        "processed_this_run":done,"recorded_status_counts":counts,"quota_paused":quota,
        "run_time":datetime.now(timezone.utc).isoformat(),
        "warning":"Items marked NEEDS_REVIEW remain unchanged. The output requires Physics-specialist review before learner use."}
    report_path=pathlib.Path("output/Build02_QA_Report.json")
    report_path.write_text(json.dumps(report,indent=2),encoding="utf-8")
    client.files_upload(report_path.read_bytes(),REPORT,mode=dropbox.files.WriteMode.overwrite)
    print(json.dumps(report,indent=2)); db.close()

if __name__=="__main__": main()

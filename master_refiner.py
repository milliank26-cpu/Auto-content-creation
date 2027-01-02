import os, re, json, sqlite3, tempfile, pathlib, hashlib, collections, sys
from datetime import datetime, timezone
import requests, dropbox
from docx import Document

SOURCE=os.getenv('SOURCE_FILE','/MILLENIAL A LEVEL PHYSICS SCENARIO BANK.docx')
OUTPUT=os.getenv('OUTPUT_FILE','/SmartNote UG/Scenario Refiner Output/SmartNote_Physics_Scenario_Bank_REFINED.docx')
REPORT=os.getenv('REPORT_FILE','/SmartNote UG/Scenario Refiner Output/Build02_QA_Report.json')
MODEL=os.getenv('GEMINI_MODEL','gemini-2.5-flash')
LIMIT=int(os.getenv('MAX_SCENARIOS_PER_RUN','10'))
ENGINE_VERSION='BUILD02-CONSERVATIVE-2027-01-02-v3'
DB='state/master_refiner.sqlite3'
TOPICAL='/SmartNote UG/Scenario generators/Topical scenarios/V2.1.txt'
STANDARD='/SmartNote UG/Scenario generators/Standard/V1.2.txt'

A=[
'Analyse the information presented to address the concerns raised by [character].','Analyse the information and address the challenges arising in the scenario.','Assist [character A] and [character B] in resolving their concerns.','As a Physics student who was involved in/witnessed [incident], help those involved address their concerns.','Address the concerns raised by [character] regarding [situation or event].','Examine the circumstances surrounding [event] and advise [character] accordingly.','Use the information presented to help [character] resolve the disagreement with [character B].','Assess the situation and provide [character] with a suitable Physics-based solution.','Help [character] establish whether the claim made by [character B] is physically justified.','Investigate the circumstances presented and advise [character] on a suitable way forward.','As a Physics student consulted by [character], address the problem they have encountered.','Examine the observations made by [character] and address the concerns arising from them.','Resolve the disagreement between [character A] and [character B] using the information presented.','Advise [character] on the suitability of the arrangement described in the scenario.','Establish the physical explanation for the observation reported by [character] and address their concern.','Respond to the concerns raised by [character] using the evidence presented in the scenario.','Assess the claims made by those involved and advise [character] on the physically justified conclusion.','As a student of Physics present during [event], assist [character] in resolving the situation.'
]
B=[
'Assess the proposal made by [character] and advise [other character] on its suitability.','Assess the proposed modification to [device/arrangement] and advise whether it would achieve the intended result.','Explain the working principle of a suitable device that could address [the established need].','Recommend a suitable device or system that could help [character] overcome the challenge.','Advise [character] on a suitable arrangement for achieving [specified purpose].','Assess the mode of operation of the system proposed by [character] and advise on its effectiveness.','Advise [character] on how [device/vessel/arrangement] could be modified to minimise [specified unwanted effect].','Evaluate the alternative arrangement suggested by [character] and advise whether it is physically appropriate.','Explain how a suitable device could be used to address [the established problem].','Assess the suggestion made by [character] and recommend a more suitable alternative where necessary.','Recommend a suitable method of achieving [specified outcome] and explain its physical basis.','Assess the suitability of [device/system] for the conditions described in the scenario.','Advise [character] on the changes required to minimise [specified unwanted effect].','Explain how [device/system] could be adapted to achieve [specified purpose].','Evaluate the likely effectiveness of [character]\'s proposed solution under the stated conditions.','Recommend a suitable material or arrangement for [specified application] and justify its suitability.','Explain the operating principle of [device], which could perform [specific role established by the scenario].','Assess whether the method suggested by [character] is appropriate for the circumstances described.'
]

PROMPT='''You are SmartNote Build 02, a conservative editor of Uganda Advanced Secondary Physics scenarios. You receive one scenario as ordered Word paragraphs, nearby heading context, and focused extracts from the actual Standard V1.2 and Topical V2.1 generator files.\n\nCORE RULE: if you cannot establish compliance and preservation confidently, return NEEDS_REVIEW and the original paragraphs. Never guess.\n\nIDENTIFY GENERATOR: choose TOPICAL_V2_1, STANDARD_V1_2 or UNKNOWN using actual design and supplied heading context. Do not infer from Section A/B labels. If uncertain use UNKNOWN.\n\nTASKS: exactly two top-level tasks (a) and (b), no (c), nested subparts, extra subquestions or invented format. Use one approved A pattern and one approved B pattern from the libraries in the generator material. Pattern wording is shared, but generator governance differs. Task (a) addresses the central scenario concern. Task (b) is distinct connected application. Use only minimal placeholder substitutions supported by the scenario. If no suitable pattern fits, NEEDS_REVIEW.\n\nTOPICAL: both tasks must remain within the mapped outcome cluster. Task B must be distinct connected application, not repeated recall or unrelated content. If a named device/proposal is evaluated, modified or explained, it must be established in the scenario. A recommended device need not already be named if the need/purpose is established. Never force a pattern by changing the scenario.\n\nSTANDARD: verify at least five distinct, defensibly integrated topic contributions. AO4 has its own content-area rule in the Standard generator; if the supplied AO4 rule changes the applicable test, do not self-exempt or guess—return NEEDS_REVIEW for human interpretation. Each counted topic must have substantive assessable learner evidence, a meaningful role in the physical system and evidence elicited by Task A or B. Decorative mentions do not count. Do not invent a fifth topic. Return a topic_evidence array with at least five distinct entries; each entry must state topic, physics principle, role in system, task label (a or b), and exact learner evidence demanded. If this evidence cannot be supported by the scenario and tasks, NEEDS_REVIEW. Do not apply this five-topic rule to Topical.\n\nPRESERVATION: preserve all scientific facts, numbers, units, symbols, signs, conditions, objects, quantities, relationships, causal links, sequence, character roles, constraints, assumptions and assessment demand. Do not add or solve Physics in the narrative. Keep the same paragraph count/order.\n\nReturn JSON only with keys: status, generator_type, pattern_a, pattern_b, refined_paragraphs, reason, topic_evidence, task_structure. status is PASS, NO_CHANGE or NEEDS_REVIEW. pattern_a/pattern_b are integer pattern numbers 1-18. task_structure must describe the two top-level tasks and confirm no subparts. For NEEDS_REVIEW return the original paragraphs unchanged. PASS only for a useful shortening with all gates met. NO_CHANGE only when source already complies.\n\nAPPROVED TASK A PATTERNS:\n'''+ '\n'.join(f'A{i+1}. {x}' for i,x in enumerate(A))+'\n\nAPPROVED TASK B PATTERNS:\n'+'\n'.join(f'B{i+1}. {x}' for i,x in enumerate(B))


def wc(s): return len(re.findall(r"\b[\w’'-]+\b",s))
def digest(s): return hashlib.sha256(s.encode('utf-8')).hexdigest()
def norm(s): return re.sub(r'\s+',' ',s).strip().rstrip('.').casefold()
def pattern_match(task, patterns):
    """Match an approved pattern after allowing placeholder substitutions and task labels."""
    task = re.sub(r'^\s*(?:\([ab]\)|[ab][.)])\s*', '', str(task).strip(), flags=re.I)
    task = re.sub(r'\s+', ' ', task).strip().rstrip('.!?').strip()
    for number, pattern in enumerate(patterns, 1):
        pattern = re.sub(r'\s+', ' ', pattern).strip().rstrip('.!?').strip()
        pieces = re.split(r'(\[[^\]]+\])', pattern)
        expression_parts = []
        for piece in pieces:
            if piece.startswith('[') and piece.endswith(']'):
                expression_parts.append(r'.+?')
            else:
                words = piece.split()
                expression_parts.append(r'\s+'.join(re.escape(word) for word in words))
        expression = r'^\s*' + ''.join(expression_parts) + r'\s*$'
        if re.fullmatch(expression, task, flags=re.I):
            return number
    return None

def protected_tokens(s):
    # Conservative lexical guard: preserve numbers and common SI/Physics units exactly.
    units=r'(?:m\s*s\^-?2|m/s(?:\^?2)?|kg|g|mg|N|J|W|Pa|kPa|MPa|Hz|kHz|MHz|V|A|\u03a9|C|K|\u00b0C|mol|rad|cm|mm|km|m|s|min|h|L|mL|cm\u00b3|m\u00b3|kg/m\u00b3|g/cm\u00b3)'
    nums=re.findall(r'(?<![A-Za-z])[-+]?\d+(?:\.\d+)?(?:\s*'+units+r')?',s,re.I)
    symbols=re.findall(r'[\u2264\u2265\u2248\u221d\u2212\u00b1\u00d7\u00f7\u03b1-\u03c9\u0391-\u03a9]|\b(?:sin|cos|tan|log|ln)\b',s,re.I)
    return collections.Counter(x.casefold().replace(' ','') for x in nums), collections.Counter(x.casefold() for x in symbols)

def task_rows(paras):
    rows=[]
    for i,p in enumerate(paras):
        m=re.match(r'^\s*\(([a-z])\)\s*|^\s*([a-z])[.)]\s*',p,re.I)
        if m: rows.append(((m.group(1) or m.group(2)).lower(),i,p))
    return rows

def nested_task_marker(text):
    # Detect explicit nested markers in task paragraphs, including same-line markers.
    return bool(re.search(r'(?i)(?:^|\s)(?:\([c-z]\)|\([ivx]+\)|\(\d+\)|[ivx]+\))\s+',text))

def validate_result(source_paras,result):
    issues=[]; refined=result.get('refined_paragraphs',source_paras)
    if not isinstance(refined,list) or len(refined)!=len(source_paras): return False,source_paras,['paragraph_count_or_type_changed']
    refined=[str(x) for x in refined]
    src='\n'.join(source_paras); out='\n'.join(refined)
    if protected_tokens(src)!=protected_tokens(out): issues.append('protected_numbers_units_or_symbols_changed')
    rows=task_rows(refined); labels=[r[0] for r in rows]
    if labels!=['a','b']: issues.append('must_have_exactly_two_top_level_tasks_a_and_b')
    if len(rows)==2:
        task_start=rows[0][1]
        nested_labels=re.compile(r'^\s*(?:\([ivxlcdm]+\)|\(\d+\)|[ivxlcdm]+[.)]|\d+[.)])\s+',re.I)
        if any(nested_labels.match(p) for p in refined[task_start+1:]): issues.append('nested_or_extra_task_marker_detected')
        if nested_task_marker(rows[0][2]) or nested_task_marker(rows[1][2]): issues.append('nested_or_extra_task_marker_detected')
        pa=pattern_match(rows[0][2],A); pb=pattern_match(rows[1][2],B)
        if pa is None: issues.append('task_a_not_an_approved_pattern')
        if pb is None: issues.append('task_b_not_an_approved_pattern')
        declared_a=result.get('pattern_a'); declared_b=result.get('pattern_b')
        if declared_a!=pa or declared_b!=pb: issues.append('declared_pattern_numbers_do_not_match_text')
    gen=result.get('generator_type')
    if gen not in ('TOPICAL_V2_1','STANDARD_V1_2'): issues.append('generator_type_uncertain')
    if gen=='STANDARD_V1_2':
        evidence=result.get('topic_evidence')
        if not isinstance(evidence,list): issues.append('standard_topic_evidence_missing')
        else:
            topics=[]
            for item in evidence:
                if not isinstance(item,dict): continue
                vals=[str(item.get(k,'')).strip() for k in ('topic','principle','system_role','task','learner_evidence')]
                if all(vals) and vals[3] in ('a','b'): topics.append(vals[0].casefold())
            if len(set(topics))<5: issues.append('standard_has_fewer_than_five_substantive_topic_evidence_entries')
    if result.get('status') not in ('PASS','NO_CHANGE','NEEDS_REVIEW'): issues.append('invalid_model_status')
    if result.get('status')=='PASS' and wc(out)>=wc(src): issues.append('no_word_reduction')
    if issues: return False,source_paras,issues
    if result.get('status')=='NEEDS_REVIEW': return False,source_paras,['model_requested_review']
    return True,refined,[]

def client():
    return dropbox.Dropbox(app_key=os.environ['DROPBOX_APP_KEY'],app_secret=os.environ['DROPBOX_APP_SECRET'],oauth2_refresh_token=os.environ['DROPBOX_REFRESH_TOKEN'],timeout=180)
def download_text(dbx,path,dest):
    dbx.files_download_to_file(str(dest),path); return dest.read_text(encoding='utf-8',errors='replace')
def extract_generator_rules(text):
    lines=text.splitlines(); keep=set()
    terms=re.compile(r'task\s*(?:a|b|\(a\)|\(b\))|pattern|five topics|five distinct|topic contribution|outcome cluster|nested|subpart|assessment evidence|do not invent|do not force|AO4',re.I)
    for i,line in enumerate(lines):
        if terms.search(line):
            for j in range(max(0,i-2),min(len(lines),i+4)): keep.add(j)
    selected='\n'.join(f'{i+1}: {lines[i]}' for i in sorted(keep))
    return selected[:45000]

def call_gemini(key,payload):
    url=f'https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent'
    r=requests.post(url,params={'key':key},json={'contents':[{'parts':[{'text':PROMPT+'\n\nINPUT JSON:\n'+json.dumps(payload,ensure_ascii=False)}]}],'generationConfig':{'temperature':0.1,'responseMimeType':'application/json'}},timeout=180)
    if r.status_code in (429,503): raise RuntimeError('QUOTA: '+r.text[:400])
    r.raise_for_status(); data=r.json()
    try: return json.loads(data['candidates'][0]['content']['parts'][0]['text'])
    except Exception as e: raise RuntimeError('Gemini returned invalid JSON/content') from e

def ensure_folder(dbx,path):
    try: dbx.files_get_metadata(path); return
    except dropbox.exceptions.ApiError as e:
        # Only create after confirming the metadata error is a not-found path.
        msg=str(e).lower()
        if 'not_found' not in msg and 'path_lookup' not in msg: raise
    try: dbx.files_create_folder_v2(path)
    except dropbox.exceptions.ApiError as e:
        if 'conflict' not in str(e).lower(): raise

def preflight():
    missing=[k for k in ('DROPBOX_APP_KEY','DROPBOX_APP_SECRET','DROPBOX_REFRESH_TOKEN','GEMINI_API_KEY') if not os.getenv(k)]
    if missing: raise RuntimeError('Missing secrets: '+', '.join(missing))
    dbx=client(); acct=dbx.users_get_current_account()
    paths=[SOURCE,TOPICAL,STANDARD]; metas=[dbx.files_get_metadata(p) for p in paths]
    if not all(isinstance(x,dropbox.files.FileMetadata) for x in metas): raise RuntimeError('A required Dropbox path is not a file.')
    td=pathlib.Path(tempfile.gettempdir()); src=td/'smartnote_preflight.docx'; top=td/'smartnote_topical.txt'; std=td/'smartnote_standard.txt'
    dbx.files_download_to_file(str(src),SOURCE); dbx.files_download_to_file(str(top),TOPICAL); dbx.files_download_to_file(str(std),STANDARD)
    doc=Document(str(src)); n=sum(bool(re.fullmatch(r'\s*ITEM\s+\d+\s*',p.text,re.I)) for p in doc.paragraphs)
    if n<1 or top.stat().st_size<100 or std.stat().st_size<100: raise RuntimeError('Preflight source/generator structure or size check failed.')
    rr=requests.get('https://generativelanguage.googleapis.com/v1beta/models/'+MODEL,params={'key':os.environ['GEMINI_API_KEY']},timeout=30); rr.raise_for_status()
    folder=str(pathlib.PurePosixPath(OUTPUT).parent); ensure_folder(dbx,folder)
    probe=folder.rstrip('/')+'/.build02_write_probe_'+str(os.getpid())
    dbx.files_upload(b'Build02 preflight probe',probe,mode=dropbox.files.WriteMode.add)
    dbx.files_delete_v2(probe)
    print(json.dumps({'preflight':'PASS','account':acct.email,'items':n,'master_bytes':metas[0].size,'topical_bytes':metas[1].size,'standard_bytes':metas[2].size,'model':MODEL,'write_delete':'PASS','engine_version':ENGINE_VERSION},indent=2))

def init_db(db):
    db.execute('''CREATE TABLE IF NOT EXISTS scenarios_v2(idx INTEGER PRIMARY KEY, source_hash TEXT NOT NULL, engine_version TEXT NOT NULL, status TEXT NOT NULL, paragraphs TEXT NOT NULL, generator TEXT, reason TEXT, checks TEXT, updated TEXT NOT NULL)'''); db.commit()

def main():
    if '--self-test' in sys.argv: self_test(); return
    if '--preflight' in sys.argv: preflight(); return
    if LIMIT<1 or LIMIT>40: raise RuntimeError('Batch size must be 1–40.')
    for k in ('DROPBOX_APP_KEY','DROPBOX_APP_SECRET','DROPBOX_REFRESH_TOKEN','GEMINI_API_KEY'):
        if not os.getenv(k): raise RuntimeError('Missing secret: '+k)
    pathlib.Path('state').mkdir(exist_ok=True); pathlib.Path('output').mkdir(exist_ok=True)
    db=sqlite3.connect(DB); init_db(db); dbx=client()
    local=pathlib.Path(tempfile.gettempdir())/'smartnote_build02_source.docx'; dbx.files_download_to_file(str(local),SOURCE)
    topical_local=pathlib.Path(tempfile.gettempdir())/'smartnote_topical_generator.txt'; standard_local=pathlib.Path(tempfile.gettempdir())/'smartnote_standard_generator.txt'
    dbx.files_download_to_file(str(topical_local),TOPICAL); dbx.files_download_to_file(str(standard_local),STANDARD)
    generator_extracts={'TOPICAL_V2_1':extract_generator_rules(topical_local.read_text(encoding='utf-8',errors='replace')),'STANDARD_V1_2':extract_generator_rules(standard_local.read_text(encoding='utf-8',errors='replace'))}
    original=Document(str(local)); ps=original.paragraphs
    starts=[i for i,p in enumerate(ps) if re.fullmatch(r'\s*ITEM\s+\d+\s*',p.text,re.I)]
    if not starts: raise RuntimeError('No ITEM headings found.')
    bounds=[(s,starts[i+1] if i+1<len(starts) else len(ps)) for i,s in enumerate(starts)]
    done=0; quota=False; exceptions=[]; savings=0; before=0; after=0
    for idx,(a,b) in enumerate(bounds):
        if done>=LIMIT: break
        srcp=[p.text for p in ps[a:b]]; srct='\n'.join(srcp).strip()
        if not srct: continue
        h=digest(srct); before+=wc(srct)
        old=db.execute('SELECT source_hash,engine_version,status FROM scenarios_v2 WHERE idx=?',(idx,)).fetchone()
        if old and old[0]==h and old[1]==ENGINE_VERSION and old[2] in ('PASS','NO_CHANGE','NEEDS_REVIEW'): continue
        context='\n'.join(p.text for p in ps[max(0,a-8):a])
        try:
            res=call_gemini(os.environ['GEMINI_API_KEY'],{'scenario_number':idx+1,'source_paragraphs':srcp,'preceding_heading_context':context,'generator_rule_extracts':generator_extracts})
        except RuntimeError as e:
            if str(e).startswith('QUOTA:'): quota=True; break
            raise
        ok,vals,issues=validate_result(srcp,res)
        status=res.get('status','NEEDS_REVIEW') if ok else 'NEEDS_REVIEW'
        if status=='NO_CHANGE': vals=srcp
        if status=='NEEDS_REVIEW': vals=srcp
        after+=wc('\n'.join(vals)); savings+=max(0,wc(srct)-wc('\n'.join(vals)))
        reason=str(res.get('reason',''))[:1200]
        if issues: reason=(reason+'; ' if reason else '')+'Validation: '+', '.join(issues)
        db.execute('INSERT OR REPLACE INTO scenarios_v2 VALUES(?,?,?,?,?,?,?,?,?)',(idx,h,ENGINE_VERSION,status,json.dumps(vals,ensure_ascii=False),res.get('generator_type','UNKNOWN'),reason,json.dumps(issues),datetime.now(timezone.utc).isoformat())); db.commit()
        if status=='NEEDS_REVIEW': exceptions.append({'scenario':idx+1,'reason':reason,'checks':issues})
        done+=1
    # Always rebuild from source; only matching current-engine PASS/NO_CHANGE records are applied.
    outdoc=Document(str(local)); ops=outdoc.paragraphs
    for idx,h,ver,status,raw in db.execute('SELECT idx,source_hash,engine_version,status,paragraphs FROM scenarios_v2 ORDER BY idx'):
        if ver!=ENGINE_VERSION or status not in ('PASS','NO_CHANGE') or idx>=len(starts): continue
        a=starts[idx]; b=starts[idx+1] if idx+1<len(starts) else len(ops); current='\n'.join(p.text for p in ops[a:b]).strip()
        if digest(current)!=h: continue
        vals=json.loads(raw)
        if len(vals)==b-a:
            for off,v in enumerate(vals): ops[a+off].text=v
    outpath=pathlib.Path('output/SmartNote_Physics_Scenario_Bank_REFINED.docx'); outdoc.save(outpath)
    counts=dict(db.execute('SELECT status,COUNT(*) FROM scenarios_v2 GROUP BY status').fetchall())
    report={'engine_version':ENGINE_VERSION,'source':SOURCE,'output':OUTPUT,'scenarios_detected':len(starts),'processed_this_run':done,'status_counts':counts,'word_savings_this_run':savings,'quota_paused':quota,'exceptions':exceptions,'run_time':datetime.now(timezone.utc).isoformat(),'warning':'Automated checks are conservative, not proof of Physics correctness. Review all accepted content before publication; NEEDS_REVIEW items remain unchanged.'}
    rp=pathlib.Path('output/Build02_QA_Report.json'); rp.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    folder=str(pathlib.PurePosixPath(OUTPUT).parent); rfolder=str(pathlib.PurePosixPath(REPORT).parent)
    ensure_folder(dbx,folder); ensure_folder(dbx,rfolder)
    dbx.files_upload(outpath.read_bytes(),OUTPUT,mode=dropbox.files.WriteMode.overwrite)
    dbx.files_upload(rp.read_bytes(),REPORT,mode=dropbox.files.WriteMode.overwrite)
    print(json.dumps(report,indent=2,ensure_ascii=False)); db.close()

def self_test():
    # Test leading whitespace, task labels, placeholder substitution and punctuation.
    assert pattern_match(' (a) Analyse the information presented to address the concerns raised by the teacher.', A) == 1
    assert pattern_match('(a) Analyse the information presented to address the concerns raised by Amina.', A) == 1
    assert pattern_match('(b) Recommend a suitable device or system that could help Amina overcome the challenge.', B) == 4
    src=['ITEM 1','Amina observes a trolley.','(a) Analyse the information presented to address the concerns raised by Amina.','(b) Recommend a suitable device or system that could help Amina overcome the challenge.']
    base={'status':'NO_CHANGE','generator_type':'TOPICAL_V2_1','pattern_a':1,'pattern_b':4,'refined_paragraphs':src}
    ok,_,issues=validate_result(src,base); assert ok,issues
    bad=dict(base); bad['refined_paragraphs']=src+['(c) Explain further.']; ok,_,_=validate_result(src,bad); assert not ok
    bad=dict(base); bad['generator_type']='STANDARD_V1_2'; ok,_,issues=validate_result(src,bad); assert not ok and 'standard_topic_evidence_missing' in issues
    changed=src.copy(); changed[1]='Amina observes a trolley moving at 5 m/s.'
    assert protected_tokens('Amina observes a trolley.') != protected_tokens('\n'.join(changed))
    print('BUILD02 SELF-TEST PASS: pattern matching, task count, Standard evidence gate and protected tokens.')

if __name__=='__main__': main()

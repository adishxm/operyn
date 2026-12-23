#!/usr/bin/env python3
"""Operyn development governance controller. Does not write product code or grant approvals."""
import argparse, datetime, hashlib, json, os, re, subprocess, sys
from pathlib import Path

BRAIN=Path(__file__).resolve().parent
ROOT=BRAIN.parent
INDEX=BRAIN/'PHASE-INDEX.json'
MODE_FILE=BRAIN/'GOVERNANCE-MODE.json'
MAX_SECONDS=1800
SECRET=re.compile(r'(?i)(?:^|/)(?:\.env(?:\..*)?|credentials(?:\..*)?|secrets?(?:\..*)?|.*\.(?:pem|key|pfx|p12|jks|keystore|kdbx))$')
EXCLUDE={'.git','node_modules','__pycache__','.venv','venv','dist','build','coverage','.pytest_cache','.next','target','.gradle'}

def read(p): return json.loads(Path(p).read_text(encoding='utf-8'))
def dump(p,o):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix(p.suffix+'.tmp');tmp.write_text(json.dumps(o,indent=2,ensure_ascii=False)+'\n',encoding='utf-8');tmp.replace(p)
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def digest(x): return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def now():return datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
def git(*args,input_bytes=None):
    return subprocess.run(['git',*args],cwd=ROOT,input=input_bytes,capture_output=True,check=False)
def textgit(*args):
    r=git(*args)
    if r.returncode:raise ValueError('Git command failed: '+' '.join(args))
    return r.stdout.decode('utf-8','replace').strip()
def phase_id(v):
    if re.fullmatch(r'(?i)p?\d{1,3}',v):return f'P{int(v.lstrip("pP")):03}'
    raise ValueError('Invalid phase identifier')
def find_index():
    data=read(INDEX)
    return data['phases'],{p['id']:p for p in data['phases']}
def governance_mode():
    if not MODE_FILE.is_file():
        return {'mode':'strict','hard_release_gate_phases':[],'provisional_batch_assignments':{},'reconfirmation_notes':{}}
    cfg=read(MODE_FILE)
    if cfg.get('mode') not in {'strict','provisional_solo_dev'}:
        raise ValueError('Invalid governance mode: '+str(cfg.get('mode')))
    return cfg
def plan_key(p):return digest({k:sha(BRAIN/p[k]) for k in ('plan','acceptance','tests')}|{'dependencies':p['dependencies'],'review':p['requires_independent_review']})
def safe_rel(path):
    p=(ROOT/path).resolve()
    if not p.is_relative_to(ROOT):raise ValueError('Path escapes project root')
    return p
def tracked_manifest():
    r=git('ls-files','-z','--cached','--others','--exclude-standard')
    if r.returncode:raise ValueError('Initialize the intended local Git repo before executing a phase; do not attach unknown remote.')
    result={}
    for f in sorted(set(os.fsdecode(x) for x in r.stdout.split(b'\0') if x)):
        parts=Path(f).parts
        if any(k in EXCLUDE for k in parts) or SECRET.search(f):continue
        if f.startswith('.brain/.report/') or f.startswith('.brain/.review/') or f.startswith('.brain/.worker/') or f.startswith('.brain/.finalizer/') or f.startswith('.brain/.checkpoints/'):continue
        if f.startswith('.brain/.phases/') and f.endswith('/STATUS.json'):continue
        raw=ROOT/f
        if raw.is_symlink():raise ValueError('Symlink in tested manifest; explicitly resolve scope safely: '+f)
        p=safe_rel(f)
        if p.is_file():result[f]=sha(p)
    return result
def verify_tree(commit,manifest):
    # Verify exact bytes of every file in manifest inside commit via a single git cat-file --batch call.
    if not manifest:return
    items=list(manifest.items())
    req=''.join(f'{commit}:{f}\n' for f,_ in items).encode('utf-8')
    r=git('cat-file','--batch',input_bytes=req)
    if r.returncode:raise ValueError('git cat-file failed for commit '+commit)
    buf=r.stdout;pos=0
    for f,expected in items:
        nl=buf.find(b'\n',pos)
        if nl==-1:raise ValueError('Truncated git cat-file response for: '+f)
        header=buf[pos:nl].decode('utf-8','replace');pos=nl+1
        if header.endswith(' missing'):raise ValueError('Commit missing tested file: '+f)
        parts=header.split(' ')
        if len(parts)!=3 or parts[1]!='blob':raise ValueError('Unexpected git object for: '+f+' ('+header+')')
        size=int(parts[2]);data=buf[pos:pos+size];pos+=size
        if pos<len(buf) and buf[pos:pos+1]==b'\n':pos+=1
        if hashlib.sha256(data).hexdigest()!=expected:
            raise ValueError('Commit does not contain exact tested bytes: '+f+' (line-ending normalization may require a clean checkout/retest)')
def evidence_valid(p,attempt):
    af=BRAIN/'.report'/p['id']/attempt
    res=read(af/'RESULTS.json')
    if res.get('phase')!=p['id'] or res.get('outcome')!='TEST_PASS' or res.get('plan_key')!=plan_key(p):return False
    for log,h in res.get('log_hashes',{}).items():
        lp=af/log
        if not lp.is_file() or sha(lp)!=h:return False
    if not res.get('commands') or any(c.get('exit_code')!=0 for c in res['commands']):return False
    return True
def report_complete(af):
    rp=af/'REPORT.md'
    if not rp.is_file():return False
    txt=rp.read_text(encoding='utf-8')
    return 'REPORT_INCOMPLETE' not in txt and len(txt)>=300
def review_status(af,attempt_name):
    rp=af/'REVIEW.json'
    if not rp.is_file():return None
    rv=read(rp)
    if rv.get('attempt')!=attempt_name:return 'MISMATCH'
    dec=rv.get('decision')
    if dec=='APPROVED' and rv.get('reviewer') and rv.get('evidence_note'):return 'APPROVED'
    if dec in {'REJECTED','CHANGES_REQUESTED'}:return 'REJECTED'
    return 'INVALID'
def accepted(p):
    path=BRAIN/'.report'/p['id']/'FINALIZED.json'
    if not path.exists():return False
    try:
        a=read(path);attempt=a['attempt'];commit=a['commit']
        if not re.fullmatch(r'\d{8}T\d{12}Z',attempt):return False
        if not evidence_valid(p,attempt):return False
        if p['requires_independent_review']:
            if review_status(BRAIN/'.report'/p['id']/attempt,attempt)!='APPROVED':return False
        if a['result_sha256']!=sha(BRAIN/'.report'/p['id']/attempt/'RESULTS.json'):return False
        if a.get('report_sha256')!=sha(BRAIN/'.report'/p['id']/attempt/'REPORT.md'):return False
        return git('merge-base','--is-ancestor',commit,'HEAD').returncode==0
    except (OSError,ValueError,TypeError,KeyError):return False
def states(mode_cfg=None):
    ordered,_=find_index();out={};prov_anc={}
    cfg=governance_mode() if mode_cfg is None else mode_cfg
    provisional=(cfg.get('mode')=='provisional_solo_dev')
    hard_gates=set(cfg.get('hard_release_gate_phases',[]))
    for p in ordered:
        i=p['id']
        dep_ok=True;has_prov=False
        for d in p['dependencies']:
            ds=out.get(d)
            if prov_anc.get(d):has_prov=True
            if ds=='PASS':continue
            if provisional and i not in hard_gates and ds=='TEST_PASS_REVIEW_PENDING':has_prov=True;continue
            dep_ok=False;break
        if i in hard_gates and has_prov:dep_ok=False
        prov_anc[i]=has_prov
        if not dep_ok:out[i]='LOCKED';continue
        if accepted(p):
            out[i]='PASS'
            if has_prov:prov_anc[i]=True
            continue
        folder=BRAIN/'.report'/i
        if (folder/'FINALIZED.json').exists():out[i]='STALE';continue
        attempts=sorted(x for x in folder.glob('*Z') if x.is_dir() and (x/'RESULTS.json').is_file())
        if attempts:
            af=attempts[-1]
            last=read(af/'RESULTS.json')
            if last.get('plan_key')!=plan_key(p):out[i]='STALE'
            elif last.get('outcome')=='TEST_PASS':
                if p['requires_independent_review']:
                    rs=review_status(af,af.name)
                    if rs=='REJECTED':out[i]='REVIEW_REJECTED'
                    elif rs=='APPROVED':out[i]='REVIEW'
                    elif provisional and i not in hard_gates and report_complete(af) and evidence_valid(p,af.name):
                        out[i]='TEST_PASS_REVIEW_PENDING'
                    else:
                        out[i]='REVIEW'
                else:
                    out[i]='TEST_PASS'
            else:
                out[i]='FAIL'
        else:
            out[i]='READY'
    return out
def validate():
    ordered,by=find_index()
    if len(ordered)!=len(by):raise ValueError('Duplicate phase IDs')
    for k,p in enumerate(ordered,1):
        if p['id']!=f'P{k:03}':raise ValueError('Expected contiguous phase IDs')
        if any(d not in by or by[d]['number']>=p['number'] for d in p['dependencies']):raise ValueError('Dependency cycle/invalid order')
        for key in ('plan','acceptance','tests'):
            f=(BRAIN/p[key]).resolve()
            if not f.is_relative_to(BRAIN) or not f.is_file():raise ValueError('Missing/unsafe phase file '+p[key])
        ac=read(BRAIN/p['acceptance']);tests=read(BRAIN/p['tests'])
        if ac['phase']!=p['id'] or tests['phase']!=p['id'] or len(ac['criteria'])!=4:raise ValueError('Incorrect acceptance contract')
        if not (BRAIN/'.report'/p['id']/'REPORT.md').is_file():raise ValueError('Missing report index')
    cfg=governance_mode()
    for hp in cfg.get('hard_release_gate_phases',[]):
        if hp not in by:raise ValueError('Unknown hard_release_gate_phase: '+hp)
    for b,plist in cfg.get('provisional_batch_assignments',{}).items():
        for pid in plist:
            if pid not in by:raise ValueError(f'Unknown phase {pid} in batch {b}')
    print(f"VALID: {len(ordered)} phase plans, dependency graph, report indexes (mode={cfg['mode']}).")
def command_plan(p):
    m=read(BRAIN/p['tests'])
    if m.get('state')!='IMPLEMENTED' or not m.get('commands'):raise ValueError('No real tests implemented. Implement the phase and TESTS.json; no PASS can be awarded.')
    covered=set();ids=set();commands=m['commands']
    for c in commands:
        if not re.fullmatch(r'[a-zA-Z0-9_-]+',c['id']) or c['id'] in ids:raise ValueError('Invalid/duplicate check ID')
        ids.add(c['id'])
        if not isinstance(c['argv'],list) or not c['argv'] or any(not isinstance(v,str) or not v for v in c['argv']):raise ValueError('Commands must be argv arrays')
        if Path(c['argv'][0]).name.lower() in {'echo','true','cmd','cmd.exe','powershell','powershell.exe','bash','sh','zsh'}:raise ValueError('Use direct real test runner argv, not shell/no-op wrapper')
        if not isinstance(c['timeout_seconds'],int) or not 1<=c['timeout_seconds']<=MAX_SECONDS:raise ValueError('Invalid timeout')
        if not safe_rel(c['cwd']).is_dir():raise ValueError('Test cwd missing')
        covered.update(c['criteria'])
    required={p['id']+'-A'+str(n) for n in (1,2,3)}
    if not required<=covered:raise ValueError('Tests must cover A1-A3')
    return commands
def check(i):
    _,by=find_index();p=by[i];s=states()[i]
    if s in {'LOCKED','PASS'}:raise ValueError('Phase is '+s+'; preserve accepted evidence and prerequisites.')
    commands=command_plan(p); key=plan_key(p);manifest=tracked_manifest()
    attempt=now();folder=BRAIN/'.report'/i/attempt;folder.mkdir(parents=True,exist_ok=False)
    results=[];logs={}
    for c in commands:
        code=None
        try:
            proc=subprocess.run(c['argv'],cwd=safe_rel(c['cwd']),capture_output=True,timeout=c['timeout_seconds'],shell=False)
            code=proc.returncode
            stdout=proc.stdout;stderr=proc.stderr
            print(c['id'], 'exit',code,'stdout bytes',len(stdout),'stderr bytes',len(stderr))
            data={'stdout_sha256':hashlib.sha256(stdout).hexdigest(),'stderr_sha256':hashlib.sha256(stderr).hexdigest(),'stdout_bytes':len(stdout),'stderr_bytes':len(stderr)}
        except (subprocess.TimeoutExpired,OSError) as e:
            data={'error_type':type(e).__name__};print(c['id'],type(e).__name__)
        rec={'id':c['id'],'argv':c['argv'],'cwd':c['cwd'],'criteria':c['criteria'],'exit_code':code,**data}
        path=folder/(c['id']+'.json');dump(path,rec);logs[path.name]=sha(path);results.append(rec)
    after=tracked_manifest();outcome='TEST_PASS' if all(c['exit_code']==0 for c in results) and manifest==after and key==plan_key(p) else 'FAIL'
    dump(folder/'RESULTS.json',{'phase':i,'attempt':attempt,'outcome':outcome,'plan_key':key,'manifest':manifest,'commands':results,'log_hashes':logs,'note':'Exit codes and file bytes verified only. Agent must inspect semantic test quality, safe logs and external acceptance.'})
    (folder/'REPORT.md').write_text(f'# {i} attempt {attempt}\n\nAutomated outcome: {outcome}\n\nREPORT_INCOMPLETE: agent must replace this marker with factual scope, semantic acceptance results, test counts/skips, redacted evidence, rollback, blockers and reviewer notes.\n',encoding='utf-8')
    print(outcome,attempt,'(not finalized; complete report and independent review if required)')
    return 0 if outcome=='TEST_PASS' else 1
def finalize(i,commit):
    _,by=find_index();p=by[i];st=states()[i]
    if st not in {'TEST_PASS','REVIEW','TEST_PASS_REVIEW_PENDING'}:raise ValueError('Phase has no current eligible passing test attempt (state='+st+')')
    folder=BRAIN/'.report'/i
    attempt=sorted(x for x in folder.glob('*Z') if (x/'RESULTS.json').is_file())[-1]
    if not evidence_valid(p,attempt.name):raise ValueError('Evidence invalid')
    if not report_complete(attempt):raise ValueError('Complete the factual report before finalizing.')
    res=read(attempt/'RESULTS.json')
    if p['requires_independent_review']:
        if review_status(attempt,attempt.name)!='APPROVED':
            raise ValueError('Genuine independent reviewer approval required; provisional TEST_PASS_REVIEW_PENDING cannot finalize as PASS.')
        print('Independent reviewer record present; actual identity/independence must have been verified by owner.')
    commit=textgit('rev-parse','--verify',commit+'^{commit}')
    if git('merge-base','--is-ancestor',commit,'HEAD').returncode:raise ValueError('Tested commit must be in current branch history')
    if tracked_manifest()!=res['manifest']:raise ValueError('Tested source changed; retest before finalize.')
    verify_tree(commit,res['manifest'])
    for f in [attempt/'RESULTS.json',attempt/'REPORT.md']+([attempt/'REVIEW.json'] if p['requires_independent_review'] else []):
        rel=f.relative_to(ROOT).as_posix();r=git('show',commit+':'+rel)
        if r.returncode or hashlib.sha256(r.stdout).hexdigest()!=sha(f):raise ValueError('Evidence not committed exactly: '+rel)
    dump(folder/'FINALIZED.json',{'phase':i,'attempt':attempt.name,'commit':commit,'result_sha256':sha(attempt/'RESULTS.json'),'report_sha256':sha(attempt/'REPORT.md'),'finalized_at':now(),'push':'NOT_RECORDED','note':'Commit this receipt separately; authorized push may be recorded separately.'})
    print(i,'PASS: verified commit plus recorded evidence. Commit receipt separately; push only with authorization.')
def build_review_queue():
    ordered,_=find_index();cfg=governance_mode();ss=states(cfg)
    hard=set(cfg.get('hard_release_gate_phases',[]))
    reconf=cfg.get('reconfirmation_notes',{})
    phase_to_batch={}
    for b,plist in cfg.get('provisional_batch_assignments',{}).items():
        for pid in plist:phase_to_batch[pid]=b
    entries=[]
    for p in ordered:
        i=p['id']
        if not p['requires_independent_review']:continue
        folder=BRAIN/'.report'/i
        attempts=sorted(x for x in folder.glob('*Z') if x.is_dir() and (x/'RESULTS.json').is_file())
        latest=attempts[-1].name if attempts else None
        ev_path=f'.brain/.report/{i}/{latest}/REPORT.md' if latest else f'.brain/.report/{i}/REPORT.md'
        rv_path=f'.brain/.report/{i}/{latest}/REVIEW.json' if latest else None
        commit=None
        if (folder/'FINALIZED.json').is_file():commit=read(folder/'FINALIZED.json').get('commit')
        entries.append({
            'phase':i,'title':p['title'],'batch':phase_to_batch.get(i,'UNASSIGNED'),
            'state':ss[i],'hard_release_gate':i in hard,'attempt':latest,
            'finalized_commit':commit,'evidence_path':ev_path,'review_file_path':rv_path,
            'reconfirmation_note':reconf.get(i),
            'decision_required':'FINAL_HARD_GATE_APPROVAL' if i in hard else 'INDEPENDENT_REVIEW_APPROVAL'
        })
    return {'schema_version':1,'mode':cfg['mode'],'generated_at':now(),'entries':entries}
def states_with_chain(mode_cfg=None):
    ordered,_=find_index();out={};prov_anc={}
    cfg=governance_mode() if mode_cfg is None else mode_cfg
    provisional=(cfg.get('mode')=='provisional_solo_dev')
    hard_gates=set(cfg.get('hard_release_gate_phases',[]))
    for p in ordered:
        i=p['id']
        dep_ok=True;has_prov=False
        for d in p['dependencies']:
            ds=out.get(d)
            if prov_anc.get(d):has_prov=True
            if ds=='PASS':continue
            if provisional and i not in hard_gates and ds=='TEST_PASS_REVIEW_PENDING':has_prov=True;continue
            dep_ok=False;break
        if i in hard_gates and has_prov:dep_ok=False
        prov_anc[i]=has_prov
        if not dep_ok:out[i]='LOCKED';continue
        if accepted(p):
            out[i]='PASS'
            continue
        folder=BRAIN/'.report'/i
        if (folder/'FINALIZED.json').exists():out[i]='STALE';continue
        attempts=sorted(x for x in folder.glob('*Z') if x.is_dir() and (x/'RESULTS.json').is_file())
        if attempts:
            af=attempts[-1]
            last=read(af/'RESULTS.json')
            if last.get('plan_key')!=plan_key(p):out[i]='STALE'
            elif last.get('outcome')=='TEST_PASS':
                if p['requires_independent_review']:
                    rs=review_status(af,af.name)
                    if rs=='REJECTED':out[i]='REVIEW_REJECTED'
                    elif rs=='APPROVED':out[i]='REVIEW'
                    elif provisional and i not in hard_gates and report_complete(af) and evidence_valid(p,af.name):
                        out[i]='TEST_PASS_REVIEW_PENDING'
                    else:
                        out[i]='REVIEW'
                else:
                    out[i]='TEST_PASS'
            else:
                out[i]='FAIL'
        else:
            out[i]='READY'
    return out,prov_anc
def release_check():
    ordered,_=find_index();cfg=governance_mode();ss,prov_anc=states_with_chain(cfg)
    non_pass=[(p['id'],ss[p['id']] if ss[p['id']]!='PASS' else 'PROVISIONAL_ANCESTOR') for p in ordered if ss[p['id']]!='PASS' or prov_anc.get(p['id'])]
    if non_pass:
        sample=', '.join(f'{i}:{s}' for i,s in non_pass[:12])
        raise ValueError(f'RELEASE_BLOCKED: {len(non_pass)} phase(s) not final PASS ({sample}...)')
    print(f'RELEASE_READY: all {len(ordered)} phases verified final PASS with required reviews.')
def main():
    a=argparse.ArgumentParser(description=__doc__);sub=a.add_subparsers(dest='cmd',required=True)
    for name in ('validate','status','next','review-queue','release-check'):sub.add_parser(name)
    c=sub.add_parser('check');c.add_argument('phase')
    f=sub.add_parser('finalize');f.add_argument('phase');f.add_argument('--commit',required=True)
    args=a.parse_args()
    try:
        if args.cmd=='validate':validate()
        elif args.cmd=='status':
            ordered,_=find_index();ss=states()
            for p in ordered:print(f"{p['id']} {ss[p['id']]:24} {p['title']}")
        elif args.cmd=='next':
            ss=states()
            available=[i for i,s in ss.items() if s not in ('LOCKED','PASS','TEST_PASS_REVIEW_PENDING')]
            print(available[0]+' '+ss[available[0]] if available else 'ALL_IMPLEMENTED_OR_AWAITING_BATCH_REVIEW')
        elif args.cmd=='review-queue':
            print(json.dumps(build_review_queue(),indent=2))
        elif args.cmd=='release-check':release_check()
        elif args.cmd=='check':return check(phase_id(args.phase))
        elif args.cmd=='finalize':finalize(phase_id(args.phase),args.commit)
        return 0
    except (OSError,ValueError,KeyError,TypeError) as e:
        print('BLOCKED:',e,file=sys.stderr);return 2
if __name__=='__main__':sys.exit(main())

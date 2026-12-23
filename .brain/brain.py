#!/usr/bin/env python3
"""Operyn development governance controller. Does not write product code or grant approvals."""
import argparse, datetime, hashlib, json, os, re, subprocess, sys
from pathlib import Path

BRAIN=Path(__file__).resolve().parent
ROOT=BRAIN.parent
INDEX=BRAIN/'PHASE-INDEX.json'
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
def git(*args):
    return subprocess.run(['git',*args],cwd=ROOT,capture_output=True,check=False)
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
def plan_key(p):return digest({k:sha(BRAIN/p[k]) for k in ('plan','acceptance','tests')}|{'dependencies':p['dependencies'],'review':p['requires_independent_review']})
def safe_rel(path):
    p=(ROOT/path).resolve()
    if not p.is_relative_to(ROOT):raise ValueError('Path escapes project root')
    return p
def tracked_manifest():
    # Git determines first-party inputs; explicitly exclude generated roots and secret-like files.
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
    # Every tested input must be in the commit with identical bytes. Git may normalize text line endings.
    for f,expected in manifest.items():
        r=git('show',commit+':'+f)
        if r.returncode or hashlib.sha256(r.stdout).hexdigest()!=expected:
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
def accepted(p):
    path=BRAIN/'.report'/p['id']/'FINALIZED.json'
    if not path.exists():return False
    try:
        a=read(path);attempt=a['attempt'];commit=a['commit']
        if not re.fullmatch(r'\d{8}T\d{12}Z',attempt):return False
        if not evidence_valid(p,attempt):return False
        if p['requires_independent_review']:
            rv=read(BRAIN/'.report'/p['id']/attempt/'REVIEW.json')
            if rv.get('decision')!='APPROVED' or rv.get('attempt')!=attempt or not rv.get('reviewer') or not rv.get('evidence_note'):return False
        if a['result_sha256']!=sha(BRAIN/'.report'/p['id']/attempt/'RESULTS.json'):return False
        if a.get('report_sha256')!=sha(BRAIN/'.report'/p['id']/attempt/'REPORT.md'):return False
        return git('merge-base','--is-ancestor',commit,'HEAD').returncode==0
    except (OSError,ValueError,TypeError,KeyError):return False
def states():
    ordered,_=find_index();out={}
    for p in ordered:
        i=p['id']
        if any(out.get(d)!='PASS' for d in p['dependencies']):out[i]='LOCKED';continue
        if accepted(p):out[i]='PASS';continue
        folder=BRAIN/'.report'/i
        if (folder/'FINALIZED.json').exists():out[i]='STALE';continue
        attempts=sorted(x for x in folder.glob('*Z') if x.is_dir() and (x/'RESULTS.json').is_file())
        if attempts:
            last=read(attempts[-1]/'RESULTS.json')
            if last.get('plan_key')!=plan_key(p):out[i]='STALE'
            elif last.get('outcome')=='TEST_PASS':out[i]='REVIEW' if p['requires_independent_review'] else 'TEST_PASS'
            else:out[i]='FAIL'
        else:out[i]='READY'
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
    print(f'VALID: {len(ordered)} phase plans, dependency graph and report indexes.')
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
            # Do not persist unreviewed raw output which might contain secrets/PII.
            stdout=proc.stdout;stderr=proc.stderr
            print(c['id'], 'exit',code,'stdout bytes',len(stdout),'stderr bytes',len(stderr))
            # Record cryptographic output hashes; agent must add sanitized actual evidence separately.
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
    _,by=find_index();p=by[i]
    if states()[i] not in {'TEST_PASS','REVIEW'}:raise ValueError('Phase has no current eligible passing test attempt')
    folder=BRAIN/'.report'/i
    attempt=sorted(x for x in folder.glob('*Z') if (x/'RESULTS.json').is_file())[-1]
    if not evidence_valid(p,attempt.name):raise ValueError('Evidence invalid')
    res=read(attempt/'RESULTS.json')
    report=(attempt/'REPORT.md').read_text(encoding='utf-8')
    if 'REPORT_INCOMPLETE' in report or len(report)<300:raise ValueError('Complete the factual report before finalizing.')
    if p['requires_independent_review']:
        rv=read(attempt/'REVIEW.json')
        if rv.get('attempt')!=attempt.name or rv.get('decision')!='APPROVED' or not rv.get('reviewer') or not rv.get('evidence_note'):raise ValueError('Genuine independent reviewer approval required.')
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
def main():
    a=argparse.ArgumentParser(description=__doc__);sub=a.add_subparsers(dest='cmd',required=True)
    for name in ('validate','status','next'):sub.add_parser(name)
    c=sub.add_parser('check');c.add_argument('phase')
    f=sub.add_parser('finalize');f.add_argument('phase');f.add_argument('--commit',required=True)
    args=a.parse_args()
    try:
        if args.cmd=='validate':validate()
        elif args.cmd=='status':
            ordered,_=find_index();ss=states()
            for p in ordered:print(f"{p['id']} {ss[p['id']]:10} {p['title']}")
        elif args.cmd=='next':
            ss=states();available=[i for i,s in ss.items() if s not in ('LOCKED','PASS')]
            print(available[0]+' '+ss[available[0]] if available else 'NO ELIGIBLE PHASE')
        elif args.cmd=='check':return check(phase_id(args.phase))
        elif args.cmd=='finalize':finalize(phase_id(args.phase),args.commit)
        return 0
    except (OSError,ValueError,KeyError,TypeError) as e:
        print('BLOCKED:',e,file=sys.stderr);return 2
if __name__=='__main__':sys.exit(main())

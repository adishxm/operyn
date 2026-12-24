import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
from operyn.assistant.executor import run_steps
assert run_steps([{'id':'s1','tool':'doc','approved':True}])[0]['status']=='DONE'
try:
    run_steps([{'id':'s2','tool':'mail','approved':False}]); assert False
except PermissionError: pass
print('P089_OK')

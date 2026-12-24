import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
from operyn.browser_email.security import IdempotentExternalOutbox
o=IdempotentExternalOutbox(); r1=o.submit('k1','hi',True); r2=o.submit('k1','hi',True); assert not r1['duplicate_prevented'] and r2['duplicate_prevented']
try:
    o.submit('k2','hi',False); assert False
except PermissionError: pass
print('P101_OK')

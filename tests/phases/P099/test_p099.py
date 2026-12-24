import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
from operyn.browser_email.security import request_account_creation
assert request_account_creation('svc',True)['status']=='APPROVED_FIXTURE_ONLY'
try:
    request_account_creation('svc',False); assert False
except PermissionError: pass
print('P099_OK')

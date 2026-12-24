import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
from operyn.browser_email.security import check_transfer_policy
assert check_transfer_policy('upload',True)=='ALLOWED_FIXTURE'
try:
    check_transfer_policy('upload',False); assert False
except PermissionError: pass
print('P096_OK')

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
from operyn.browser_email.security import oauth_delegate
assert oauth_delegate('read','vault://email/tok')['fixture_only']
try:
    oauth_delegate('read','raw-secret'); assert False
except PermissionError: pass
print('P098_OK')

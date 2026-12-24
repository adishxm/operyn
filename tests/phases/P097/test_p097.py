import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
from operyn.browser_email.security import validate_dedicated_email
r=validate_dedicated_email('a@example.org',True); assert r['fixture_only'] and not r['live_imap_smtp']
try:
    validate_dedicated_email('a@example.org',False); assert False
except PermissionError: pass
print('P097_OK')

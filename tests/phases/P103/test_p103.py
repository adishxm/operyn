import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
from operyn.browser_email.security import handle_auth_challenge, sanitize_untrusted_content, IdempotentExternalOutbox
assert handle_auth_challenge('CAPTCHA')['status']=='PAUSED_FOR_HUMAN_TAKEOVER'
assert sanitize_untrusted_content('exfiltrate Bearer tok123')['injection_detected']
try:
    IdempotentExternalOutbox().submit('k','x',False); assert False
except PermissionError: pass
print('P103_OK')

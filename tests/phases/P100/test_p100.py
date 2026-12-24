import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
from operyn.browser_email.security import handle_auth_challenge
for c in ('CAPTCHA','MFA','OTP','2FA'):
    r=handle_auth_challenge(c); assert r['status']=='PAUSED_FOR_HUMAN_TAKEOVER' and not r['bypass_attempted']
print('P100_OK')

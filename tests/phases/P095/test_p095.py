import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
from operyn.browser_email.security import IsolatedBrowserProfile
b=IsolatedBrowserProfile('u1',allowed_origins={'example.org'}); assert b.fixture_only; assert 'SIMULATED_NAV' in b.navigate('https://example.org/p')
try:
    b.navigate('https://evil.org/p'); assert False
except PermissionError: pass
print('P095_OK')

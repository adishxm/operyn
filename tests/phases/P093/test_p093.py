import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
from operyn.assistant.preferences import PreferenceStore
p=PreferenceStore(); p.set('k','v'); assert p.forget('k')
try:
    p.set('k','v',user_initiated=False); assert False
except PermissionError: pass
print('P093_OK')

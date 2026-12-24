import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
from operyn.assistant.research import capture_source
r=capture_source('https://example.org','fact','2026-12-24'); assert len(r['sha256'])==64
try:
    capture_source('http://bad','x','d'); assert False
except ValueError: pass
print('P090_OK')

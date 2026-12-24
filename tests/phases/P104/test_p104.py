import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
from operyn.durability.core import IdempotentLeaseManager
m=IdempotentLeaseManager(); m.acquire('j','w1',10,20); assert m.run_once('a')=='EXECUTED' and m.run_once('a')=='SKIPPED_DUPLICATE'
try:
    m.acquire('j','w2',15,20); assert False
except RuntimeError: pass
print('P104_OK')

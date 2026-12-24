import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
from operyn.durability.core import make_trace_event
e=make_trace_event('tr1','kernel','ok',0.002); assert e['trace_id']=='tr1' and e['cost_usd']==0.002
print('P108_OK')

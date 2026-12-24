import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
from operyn.durability.core import bounded_retry_policy
assert bounded_retry_policy(0,3)=='RETRY'
assert bounded_retry_policy(3,3)=='EXHAUSTED_STOP'
assert bounded_retry_policy(0,3,cancelled=True)=='CANCELLED'
print('P107_OK')

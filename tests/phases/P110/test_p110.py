import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
from operyn.durability.core import IdempotentLeaseManager, resume_from_offline, bounded_retry_policy, backup_and_verify_restore
m=IdempotentLeaseManager(); m.acquire('j','w1',0,5); m.acquire('j','w2',10,5); assert m.run_once('op')=='EXECUTED' and m.run_once('op')=='SKIPPED_DUPLICATE'
assert resume_from_offline({'cp':1},False)['mode']=='OFFLINE_LOCAL'
assert bounded_retry_policy(3,3)=='EXHAUSTED_STOP'
assert backup_and_verify_restore({'ok':True})['fault_tested']
print('P110_OK')

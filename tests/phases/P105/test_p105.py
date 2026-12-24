import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
from operyn.durability.core import classify_failure
assert classify_failure('model_timeout')['retryable']
assert not classify_failure('quota_exceeded')['retryable']
print('P105_OK')

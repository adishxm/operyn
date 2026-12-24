import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
from operyn.durability.core import resume_from_offline
assert resume_from_offline({'s':1},False)['cloud_calls']==0
assert resume_from_offline({'s':1},True)['mode']=='RESUMED_ONLINE'
print('P106_OK')

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
from operyn.durability.core import backup_and_verify_restore
b=backup_and_verify_restore({'k':'v'}); assert b['restored']=={'k':'v'} and b['fault_tested']
print('P109_OK')

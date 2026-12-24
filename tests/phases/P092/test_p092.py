import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
from operyn.assistant.scheduler import TaskScheduler
s=TaskScheduler(); s.schedule('j1',10,'r'); s.schedule('j2',20,'c'); s.cancel('j2'); assert s.due(25)==['j1']
print('P092_OK')

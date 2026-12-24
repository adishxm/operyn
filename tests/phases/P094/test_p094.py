import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
from operyn.assistant.profile import AssistantProfile
from operyn.assistant.executor import run_steps
from operyn.assistant.research import capture_source
from operyn.assistant.scheduler import TaskScheduler
p=AssistantProfile('u1'); p.attach_project('p1'); assert run_steps([{'id':'1','tool':'t','approved':True}]); assert capture_source('https://e.org','ok','d')['url']; s=TaskScheduler(); s.schedule('j',1,'x'); assert s.due(2)==['j']
print('P094_OK')

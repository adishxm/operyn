import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
from operyn.assistant.profile import AssistantProfile
p=AssistantProfile('u1'); p.attach_project('a'); assert p.projects==['a']
print('P088_OK')

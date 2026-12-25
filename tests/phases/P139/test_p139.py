import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
from operyn.hackathon.tools import compute_critical_path, verify_rubric_coverage, build_demo_bundle, adversarial_qa_check
cp=compute_critical_path([{'id':'a','hours':2},{'id':'b','hours':5,'deps':['a']},{'id':'c','hours':1,'deps':['a']}]); assert cp['critical_path']==['a','b'] and cp['total_hours']==7.0
assert verify_rubric_coverage(['r1','r2'],{'r1':'e1'})['missing']==['r2']
assert len(build_demo_bundle({'demo':'ok'})['bundle_sha256'])==64
assert not adversarial_qa_check('proof?',[])['answered'] and adversarial_qa_check('proof?',['e1'])['answered']
print('P139_OK')

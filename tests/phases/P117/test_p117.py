import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
from operyn.team.manager import TeamManager
tm=TeamManager(); tid=tm.create_team('Op','o1'); c=tm.create_invite(tid,'o1',60,0); tm.request_join(c,'u2',10); tm.approve_member(tid,'o1','u2'); tm.opt_in_device(tid,'u2','d2',consent=True); assert tm.can_view_artifact(tid,'u2',tid)
try:
    tm.opt_in_device(tid,'u2','d3',consent=False); assert False
except PermissionError: pass
tm.revoke_member(tid,'o1','u2'); assert not tm.can_view_artifact(tid,'u2',tid) and not tm.teams[tid]['devices']['d2']['active']
print('P117_OK')

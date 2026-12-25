import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
import hashlib, hmac
from operyn.mesh.network import MeshNetworkSim, choose_route, check_bandwidth_cap, sync_artifact_verified
m=MeshNetworkSim(); k=m.pair('d1',True,'lan'); sig=hmac.new(k,b'hi',hashlib.sha256).hexdigest(); assert m.auth_message('d1',b'hi',sig)
m.set_online('d1',False)
try:
    m.auth_message('d1',b'hi',sig); assert False
except PermissionError: pass
m.set_online('d1',True); m.revoke('d1')
try:
    m.auth_message('d1',b'hi',sig); assert False
except PermissionError: pass
assert choose_route(True,False,False,False)=='WIFI_LAN' and choose_route(False,False,False,False)=='OFFLINE_LOCAL'
assert check_bandwidth_cap(10,100)['allowed'] and sync_artifact_verified(b'x',hashlib.sha256(b'x').hexdigest())
print('P123_OK')

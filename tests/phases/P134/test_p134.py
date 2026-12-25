import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
from operyn.cluster.scheduler import ComputeNode, DistributedScheduler
s=DistributedScheduler()
for i,(c,r,v) in enumerate([(4,4096,0),(8,16384,6141),(8,8192,4096),(2,2048,0),(16,32768,12288)],1):
    s.register(ComputeNode(f'n{i}',c,r,v,owner_ram_reserve_mib=1024))
assert s.place(4096,4096)=='n5'
try:
    s.place(1024,20000,fused_gpu_claim=True); assert False
except ValueError: pass
s.pause_node('n5'); assert s.place(4096,4096)=='n2'
print('P134_OK')

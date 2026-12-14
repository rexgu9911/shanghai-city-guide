"""Check the binary contract between the exporters and Three.js."""
from pathlib import Path
import json, numpy as np
from PIL import Image
root=Path(__file__).resolve().parents[1]
d=root/'web/data'
def load(name):
    return json.loads((d/name).read_text(encoding='utf-8'))
def validate(ok,msg):
    if not ok: raise ValueError(msg)
m=load('manifest.json')
a=np.load(root/'data/processed/city.npz',allow_pickle=False)
validate(np.isfinite(a['height']).all() and (a['height']>0).all(),'bad heights')
validate(m['stats']['buildings']==len(a['height'])==sum(t['n'] for t in m['tiles']),'building count')
validate(m['stats']['triangles']*3==sum(t['ni'] for t in m['tiles']),'triangles')
validate(np.allclose(a['bounds'],m['bounds']),'bounds')
for key in ('water','roads','horizon'):
    obj=m['ground'][key] if key=='horizon' else m[key]
    stride=20 if key=='horizon' else 12
    validate((d/(key+'.bin')).stat().st_size==stride*obj['nv']+4*obj['ni'],key)
for key in ('city','center','horizon'):
    with Image.open(d/('sat_'+key+'.jpg')) as im: im.verify()
with Image.open(d/'collide.png') as im:
    validate(im.size==(m['collide']['w'],m['collide']['h']),'collision mask')
validate((d/'trees.bin').stat().st_size==m['trees']['n']*15,'trees')
for key,records in [('buildings',m['tiles']),('landmarks',load('landmarks.json')['objects'])]:
    blob=(d/(key+'.bin')).read_bytes()
    validate(bool(records),key+' empty')
    for t in records:
        validate(t['pos']+t['nv']*(6 if key=='buildings' else 12)<=t['idx'],key+' vertices')
        idx=np.frombuffer(blob,dtype='<u2' if t.get('idx16') else '<u4',count=t['ni'],offset=t['idx'])
        validate(len(idx)%3==0 and idx.max()<t['nv'],key+' index range')
        if key=='buildings':
            validate(0<t['far']<=t['mid']<=t['ni'] and t['rnd']+2*t['nv']<=len(blob),'LOD')
print('PASS',m['stats'],'tiles',len(m['tiles']))

"""A schematic riverfront for learning, with synthetic blocks. No map downloads."""
from pathlib import Path
import json, math, random
import numpy as np
from pyproj import Transformer

root=Path(__file__).resolve().parents[1]
raw=root/'data/raw'
proc=root/'data/processed'
rng=random.Random(99)
to_ll=Transformer.from_crs('+proj=tmerc +lat_0=31.2397 +lon_0=121.4998 +ellps=WGS84',4326,always_xy=True)
def dump(path,obj):
    path.write_text(json.dumps(obj),encoding='utf8')
def pt(x,y):
    return [round(z,7) for z in to_ll.transform(x,y)]
def rect(x,y,w,h):
    return [pt(x+a*w,y+b*h) for a,b in [(0,0),(1,0),(1,1),(0,1),(0,0)]]
def way(coords,**tags):
    return dict(type='way',tags=tags,geometry=[dict(lon=x,lat=y) for x,y in coords])
def bank(y):
    return -1160+230*math.sin(y/710)
features=[]
roads=[]
green=[]
for i in range(-31,32):
    x=i*198
    if not -1750 < x < -570: roads.append(way([pt(x,-6100),pt(x,6100)],highway='primary' if i%3==0 else 'residential'))
    for j in range(-30,31):
        y=j*198
        if abs(x+99-bank(y))<422 or abs(x+99-bank(y+198))<422: continue
        if rng.random()<.14 or (i,j) in [(0,0),(-2,0)]:
            green.append(way(rect(x+9,y+9,180,180),leisure='park'))
            continue
        for a,b in [(18,19),(108,18),(17,109),(108,107)]:
            u,v=x+a,y+b
            if min(math.hypot(u+30-xx,v+32-yy) for xx,yy in [(-432,243),(140,-460),(153,-272),(309,-346)])<147:continue
            width,depth=rng.uniform(26,69),rng.uniform(25,68)
            h=10+rng.random()**2*(63+210*math.exp(-math.hypot(u,v)/930))
            prop={'height':round(h,1)} if rng.random()<.75 else {}
            features.append(dict(type='Feature',properties=prop,geometry=dict(type='Polygon',coordinates=[rect(u,v,width,depth)])))
for j in range(-30,31):
    y=j*198
    for a,b in [(-6100,bank(y)-335),(bank(y)+335,6100)]:
        roads.append(way([pt(a,y),pt(b,y)],highway='primary' if j%4==0 else 'residential'))
ys=list(range(-7100,7101,100))
ring=[pt(bank(y)-315,y) for y in ys]+[pt(bank(y)+315,y) for y in ys[::-1]]
dump(raw/'osm_water.json',dict(elements=[way(ring+[ring[0]],natural='water')]))
dump(raw/'osm_green.json',dict(elements=green))
dump(raw/'osm_roads.json',dict(elements=roads))
dump(raw/'overture_buildings.geojson',dict(type='FeatureCollection',features=features))
np.save(proc/'ghsl_height.npy',np.array([[32]],dtype='f'))
dump(proc/'ghsl_height.json',{'transform':[100,0,0,0,-100,0]})

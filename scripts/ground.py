"""Paint a schematic local texture from polygons and align it in Web Mercator."""
import json, math
from pathlib import Path
from PIL import Image, ImageDraw
import numpy as np
root=Path(__file__).resolve().parents[1]
out=root/'data/processed'
b=json.loads((root/'config.json').read_text(encoding="utf-8"))['anchor']
def xy(lon,lat,z):
    n=2**z
    return (lon+180)/360*n,(1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*n
def items(layer):
    return json.loads((root/f'data/raw/osm_{layer}.json').read_text(encoding="utf-8"))['elements']
greens=items('green')
roads=items('roads')
rng=np.random.default_rng(213)
for name,z,size in [('horizon',10,4),('city',14,10),('center',16,10)]:
    u,v=xy(b['lon'],b['lat'],z)
    x0,y0=int(u)-size//2,int(v)-size//2
    w=size*256
    im=Image.new('RGB',(w,w),(156,149,139))
    draw=ImageDraw.Draw(im)
    def coords(e):
        for pt in e.get('geometry',[]):
            x,y=xy(pt['lon'],pt['lat'],z)
            yield (round((x-x0)*256),round((y-y0)*256))
    for e in greens:
        pts=list(coords(e))
        if len(pts)>=4 and pts[0]==pts[-1]: draw.polygon(pts,(83,129,66))
    for e in roads:
        pts=list(coords(e))
        if len(pts)<2 or e.get('tags',{}).get('tunnel')=='yes': continue
        wide=e.get('tags',{}).get('highway') in ('primary','trunk','motorway')
        k=max(1,round((19 if wide else 7)/(40075000*.855/2**z*256**-1)))
        draw.line(pts,(107,111,115),width=k)
    pix=np.asarray(im).astype('int16')+rng.integers(-10,11,(w,w,1),dtype='int16')
    Image.fromarray(pix.astype('uint8')).save(out/f'sat_{name}.jpg',quality=91)
    (out/f'sat_{name}.json').write_text(json.dumps(dict(z=z,w=w,h=w,x0=x0,y0=y0)))

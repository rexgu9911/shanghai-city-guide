"""Run the Shanghai lab from a terminal. All generated files stay under work/."""
from pathlib import Path
import argparse,json,shutil,subprocess,sys,os
src=Path(__file__).resolve().parent
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('mode',choices=['demo','shanghai'])
parser.add_argument('task',choices=['fetch','prepare','render','web','serve','towers','detail','check','dem','all'],nargs='?',default='all')
parser.add_argument('--blender',default=os.environ.get('BLENDER'))
parser.add_argument('--port',type=int,default=8791)
parser.add_argument('--stage',choices=['outline','flat','gray','sat','day','dusk','night'],default='day')
parser.add_argument('--cam',choices=['top','hero','wide','core','bund','street'],default='bund')
parser.add_argument('--width',type=int,default=960)
parser.add_argument('--samples',type=int,default=8)
parser.add_argument('--cpu',action='store_true')
parser.add_argument('--save-only',action='store_true')
a=parser.parse_args()
root=src/'work'/a.mode
for folder in ['data/raw','data/processed','web/data','assets3d','renders']:
    (root/folder).mkdir(parents=True,exist_ok=True)
for name in ('scripts','shots','web'):
    shutil.copytree(src/name,root/name,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__','data'))
cfg=root/'config.json'
if cfg.exists() and cfg.read_bytes()!=(src/'config.json').read_bytes():
    sys.exit('Configuration changed. Rename this work folder before rebuilding.')
shutil.copyfile(src/'config.json',cfg)
html=root/'web/index.html'
credit='教学模拟街区 · 非实测地图' if a.mode=='demo' else '<a style="color:inherit" href="https://www.openstreetmap.org/copyright">© OpenStreetMap 贡献者</a> · <a style="color:inherit" href="https://docs.overturemaps.org/attribution/">Overture Maps Foundation</a> · ODbL · EC JRC GHSL'
html.write_text(html.read_text(encoding='utf8').replace('__CREDIT__',credit),encoding='utf8')
env=dict(os.environ,PYTHONUTF8='1',PYTHONIOENCODING='utf-8')
def run(*args):
    subprocess.run(list(map(str,args)),cwd=root,check=True,env=env)
def py(name,*args):
    run(sys.executable,'scripts/'+name+'.py',*args)
def blender(script,*args):
    exe=a.blender or shutil.which('blender')
    if not exe and sys.platform=='darwin': exe='/Applications/Blender.app/Contents/MacOS/Blender'
    if not exe and os.name=='nt':
        matches=sorted(Path(os.environ['ProgramFiles']).glob('Blender Foundation/Blender 5*/blender.exe'))
        if matches: exe=str(matches[-1])
    if not exe or not shutil.which(exe): sys.exit('Set BLENDER or pass --blender with the full path to Blender 5.x')
    run(exe,'--background','--factory-startup','--python-exit-code','1','--python','scripts/'+script+'.py','--',*args)
def fetch():
    if a.mode=='demo': return py('example')
    py('fetch_osm','water','roads','green')
    py('fetch_height')
    p=root/'data/raw/overture_buildings.geojson'
    if not p.exists():
        cli=Path(sys.executable).parent/('overturemaps.exe' if os.name=='nt' else 'overturemaps')
        b=json.loads(cfg.read_text(encoding='utf8'))['bbox']
        bbox=','.join(str(b[k]) for k in ('west','south','east','north'))
        part=p.with_name('pending.geojson')
        run(cli,'download','--bbox='+bbox,'-f','geojson','--type=building','-o',part)
        if not json.loads(part.read_text(encoding='utf8')).get('features'):sys.exit('Empty Overture extract')
        part.replace(p)
def prepare():
    if (root/'assets3d/core_buildings.npz').exists():sys.exit('Archive this work folder before regenerating footprints with existing detail assets.')
    py('ground')
    py('process')
def render():
    blender('build_scene','--stage',a.stage,'--cam',a.cam,'--samples',a.samples,'--res',a.width,round(a.width*9/16),'--save-as',f'renders/{a.stage}_{a.cam}.blend',*(['--cpu'] if a.cpu else []),*(['--save-only'] if a.save_only else []))
def web():
    py('export_web')
    blender('build_scene','--stage','day','--export-landmarks')
def check():
    py('check')
def serve():
    check()
    print(f'http://127.0.0.1:{a.port}/',flush=True)
    run(sys.executable,'-m','http.server',a.port,'--bind','127.0.0.1','--directory','web')
def towers():
    blender('build_assets','--only','pearl,shtower,swfc,jinmao')
def detail():
    if a.mode!='shanghai':sys.exit('Detailed street rules require Shanghai map inputs.')
    towers()
    py('gen_core')
    py('gen_streets')
    blender('build_assets','--only','core,streets')
def all_steps():
    fetch()
    prepare()
    render()
    web()
    check()
actions=dict(fetch=fetch,prepare=prepare,render=render,web=web,check=check,serve=serve,towers=towers,detail=detail,dem=lambda:py('fetch_dem'),all=all_steps)
actions[a.task]()
print('Output:',root)

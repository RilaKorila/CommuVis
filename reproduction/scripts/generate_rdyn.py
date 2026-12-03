import argparse,ast,hashlib,importlib.metadata,inspect,json,os,random,sys,time
from pathlib import Path
import numpy as np
import networkx as nx
from rdyn import RDyn
p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--avg-deg',type=int,required=True);p.add_argument('--quality',type=float,required=True);p.add_argument('--seed',type=int,required=True);p.add_argument('--sigma',type=float,default=.7);p.add_argument('--renewal',type=float,default=.8);a=p.parse_args()
assert os.environ.get('PYTHONHASHSEED')=='42'
a.output.mkdir(parents=True,exist_ok=False);os.chdir(a.output)
config={'size':107,'iterations':3000,'avg_deg':a.avg_deg,'sigma':a.sigma,'lambdad':1,'alpha':3,'paction':1,'prenewal':a.renewal,'quality_threshold':a.quality,'new_node':0,'del_node':0,'max_evts':1}
meta={'status':'running','seed':a.seed,'PYTHONHASHSEED':42,'settings':config,'simplified':False,'python':sys.version,'packages':{k:importlib.metadata.version(k) for k in ['rdyn','networkx','numpy','six','future','tqdm']},'generator_source_sha256':hashlib.sha256(Path(inspect.getfile(RDyn)).read_bytes()).hexdigest(),'runtime_monkeypatches':False,'sampling':'first 15 stable snapshots; final iteration excluded because unconditional final output can be unstable'}
Path('metadata.json').write_text(json.dumps(meta,indent=2));random.seed(a.seed);np.random.seed(a.seed)
generator=RDyn(**config);stable=generator.execute(simplified=False)
raw=Path(generator.output_dir);timestamps=sorted(int(f.stem[6:]) for f in raw.glob('graph-*.txt') if int(f.stem[6:])<config['iterations'])
# Never replace or repair generator edges. Keep all raw output and choose a predetermined prefix.
selected=timestamps[:15];prefix=Path('prefix-input');prefix.mkdir();hashes={};cross_counts=[]
for t in selected:
 for kind in ['graph','communities']:
  name=f'{kind}-{t}.txt';data=(raw/name).read_bytes();(prefix/name).write_bytes(data);hashes[name]=hashlib.sha256(data).hexdigest()
 groups=[ast.literal_eval(l.split('\t',1)[1]) for l in (raw/f'communities-{t}.txt').read_text().splitlines()];membership={n:i for i,g in enumerate(groups) for n in g};g=nx.Graph();g.add_nodes_from(membership)
 for l in (raw/f'graph-{t}.txt').read_text().splitlines():
  u,v=map(int,l.split());assert u in membership and v in membership;g.add_edge(u,v)
 assert len(g)==107 and len(membership)==sum(map(len,groups))
 cross_counts.append(sum(membership[u]!=membership[v] for u,v in g.edges()))
meta.update(status='completed',raw_directory=str(raw),stable_count=stable,available_stable_timestamps=timestamps,selected_timestamps=selected,prefix_sha256=hashes,planted_cross_edge_counts=cross_counts)
Path('metadata.json').write_text(json.dumps(meta,indent=2)+'\n');print(json.dumps({'seed':a.seed,'avg_deg':a.avg_deg,'quality':a.quality,'stable':len(timestamps),'selected':len(selected),'cross_edge_range':[min(cross_counts),max(cross_counts)] if cross_counts else []}),flush=True)

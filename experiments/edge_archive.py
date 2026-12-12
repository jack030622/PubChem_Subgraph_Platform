"""Hash input and output artifacts, keep data, source dependencies, weights and raw predictions server-side."""
from edge_common import *
import subprocess,zipfile
assert (R/'Compare.html').exists()
assert 'PASS' in (R/'final.log').read_text()
repo=pathlib.Path.cwd()
version=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
paths=[p for pattern in ['pubchem*.json','encoder/*','ssm_ref/*.py','graph*.npz','*.npy','*.csv','*.log','truth.npz','*frozen.json','split.json','weights.json','vocab.json','schedule.json','environment.txt','directed_reference.py','Report.md','Compare.html','pred/*.npz','frozen/*.npz'] for p in R.glob(pattern) if p.is_file()]
files={str(p.relative_to(R)):sha(p) for p in sorted(paths)}
code={str(p):sha(p) for p in pathlib.Path('experiments').glob('edge_*') if p.is_file()}
manifest=dict(commit=version,pcba='b429a13ff6310aabb2d5ae1f41ea9d9c025e2c73fbf733cea33a62b4f163db19',code=code,files=files)
tmp=R/'manifest.tmp';tmp.write_text(json.dumps(manifest,indent=2));tmp.replace(R/'manifest.json')
with zipfile.ZipFile(R/'T015.tmp','w',compression=zipfile.ZIP_DEFLATED) as out:
 for p in sorted(paths)+[R/'manifest.json']:
  key=p.relative_to(R)
  if len(key.parts)>1 or p.name in ['identity.csv','panel.csv','vocab.json'] or p.name.startswith('pubchem') or p.suffix in ['.npz','.npy']:continue
  dest='logs/' if p.suffix=='.log' else '' if p.suffix in ['.html','.md'] else 'tables/' if p.suffix=='.csv' else 'metadata/'
  out.write(p,dest+p.name)
 for p in list(code)+['docs/specifications/T015.md','docs/decisions/T015.md','tasks/T015-edge.md']:
  out.write(p,'source/'+p)
with zipfile.ZipFile(R/'T015.tmp') as z:assert z.testzip() is None
(R/'T015.tmp').replace(R/'T015.zip')
print(len(files),sha(R/'T015.zip'))


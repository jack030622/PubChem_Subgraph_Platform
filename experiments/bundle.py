"""Package read-only summaries and pinned input pages without environment or key material."""
import os,zipfile,json,hashlib,csv,sys
from pathlib import Path
R=Path(os.environ['R']);docs=Path('reports/T014')
def digest(f):return hashlib.sha256(f.read_bytes()).hexdigest()
out=R/'T014-data.zip'
with zipfile.ZipFile(out.with_suffix('.part'),'w',compression=zipfile.ZIP_DEFLATED,compresslevel=4) as pack:
 for p in ['340','203']:
  d=R/p
  manifest=json.loads((d/'manifest.json').read_text())
  assert manifest['status']=='complete'
  for s in manifest['shards']:
   f=d/s['path']
   assert digest(f)==s['sha256']
   if f.parent==d or f.parent.name=='predictions' or (f.name in ('utility.npy','triplets.npy','similarity.npy') and f.parent.name.endswith('-10')):
    pack.write(f,str(f.relative_to(R)))
  pack.write(d/'manifest.json',p+'/manifest.json')
 for f in [*Path('experiments').glob('*.py'),Path('experiments/reproduce.md'),Path('experiments/run_T014.sh'),Path('docs/specifications/T014.md'),Path('docs/decisions/T014.md'),Path('docs/specifications/T014-egfr.md'),Path('experiments/test_T014.js'),Path('experiments/methods.md'),Path('schemas/artifact_manifest.schema.json'),*docs.glob('*')]:
  if f.is_file():pack.write(f,str(f))
 for f in R.glob('*.log'):
  if f.name.startswith(('trak','eval','check','chem','alllr','am','fetch','prep','smoke','split','lr','pilottrak','batch')):
   pack.write(f,'logs/'+f.name)
out.with_suffix('.part').replace(out)
with zipfile.ZipFile(out) as f:assert f.testzip()==None
print(out.name,out.stat().st_size,digest(out))

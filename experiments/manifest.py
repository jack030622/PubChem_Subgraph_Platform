import hashlib,sys,json,subprocess,os,shutil,csv
from pathlib import Path
import numpy as np,jsonschema
R=Path(os.environ['R']);d=R/sys.argv[1]
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def count(f):
 if f.suffix=='.csv':
  with f.open(newline='') as inp:return sum(1 for _ in csv.reader(inp))-1
 if f.name.startswith('page'):return len(json.loads(f.read_text())['activities'])
 if f.suffix=='.npy':return len(np.load(f,mmap_mode='r'))
 if f.parent.name=='predictions':return len(json.loads(f.read_text())['pred'])
 if f.name=='morgan.npz':return len(np.load(f)['fps'])
 return 1
assert len(list((d/'predictions').glob('*.json')))==207
assert 'PASS:' in (R/f'check{d.name}.log').read_text()
assert count(d/'results.csv')==207
shutil.copyfile(R/'freeze.txt',d/'freeze.txt')
shards=[]
for f in sorted(d.rglob('*')):
 if not f.is_file() or f.name=='manifest.json':continue
 assert not f.name.endswith(('.tmp','.part'))
 shards.append(dict(path=str(f.relative_to(d)),sha256=sha(f),row_count=count(f)))
h=sha(d/'split.json')
manifest=dict(manifest_version='0.1',status='complete',artifact_id='T014-'+h,kind='evaluation',source_commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),environment_id=sha(d/'freeze.txt'),config_sha256=sha(Path('docs/specifications/T014.md')),fit_scope='support_only',seed=None,split_id=h,standardization_version='rdkit-2023.09.6-fragment-uncharger-isomeric-v1',vocabulary_id=sha(d/'vocab.json'),input_artifact_ids=[sha(d/'raw.sha256')],shards=shards)
jsonschema.validate(manifest,json.load(open('schemas/artifact_manifest.schema.json')))
for s in shards:assert sha(d/s['path'])==s['sha256']
t=d/'manifest.part';t.write_text(json.dumps(manifest,indent=2));t.replace(d/'manifest.json')
print(d.name,len(shards),sha(d/'manifest.json'))

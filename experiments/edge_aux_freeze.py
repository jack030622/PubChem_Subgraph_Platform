from edge_common import *
auxmethods=['fusion','text','pooled','random','shuffle','all']
lock=json.loads((R/'frozen.json').read_text())
checks={};sets={}
for k in (4096,32768):
 seeds=[]
 for s in lock['seeds'][str(k)][:3]:
  paths=[path(a,s,k,m,'aux') for a in dev+test for m in auxmethods]
  if not all(f.exists() for f in paths):continue
  seeds.append(s)
  for a in dev+test:
   tr,q,y=fold(a,s,k)
   for m in auxmethods+['target']:
    p=path(a,s,k,m,'mpnn' if m=='target' else 'aux')
    with np.load(p) as u:
     assert np.array_equal(u['query'],q) and np.isfinite(u['pred']).all() and np.isfinite(u['loss']).all()
     if m!='target':
      assert u['counts'].sum()==(4*k if m!='all' else (Y[tr,:14]>=0).sum())
     checks[p.name]=sha(p)
 sets[str(k)]=seeds
p=R/'aux_frozen.part';p.write_text(json.dumps(dict(methods=auxmethods,seeds=sets,predictions=checks),indent=2));p.replace(R/'aux_frozen.json')
print(sets,len(checks))

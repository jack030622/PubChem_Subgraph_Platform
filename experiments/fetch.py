import pathlib,sys,urllib.request as u,json,hashlib,time,os
d=pathlib.Path(os.environ['R'])/sys.argv[1]
d.mkdir(exist_ok=True)
base='https://www.ebi.ac.uk/chembl/api/data/'
def get(name,url):
 p=d/name
 if not p.exists():
  for i in range(6):
   try:
    b=u.urlopen(base+url,timeout=60).read()
    json.loads(b)
    t=p.with_suffix('.part'); t.write_bytes(b); t.replace(p); break
   except Exception as e: print(e,flush=True); time.sleep(2**i)
 return json.loads(p.read_bytes())
print(get('status.json','status.json'))
ids=[]
for off in range(0,100000,1000):
 r=get('page%05d.json'%off,'activity.json?target_chembl_id=CHEMBL%s&standard_type=IC50&limit=1000&order_by=activity_id&offset=%d'%(sys.argv[1],off))
 ids.extend(x['activity_id'] for x in r['activities'])
 print(len(ids),r['page_meta']['total_count'],flush=True)
 if not r['page_meta']['next']:break
assert len(ids)==len(set(ids))==r['page_meta']['total_count']
t=d/'raw.part'; t.write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+'\n' for p in sorted(d.glob('*.json')) if p.name.startswith(('page','status')))); t.replace(d/'raw.sha256')
